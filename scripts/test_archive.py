import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

from backfill import append, render
from recover import has_evidence, recover


class ArchiveTest(unittest.TestCase):
    filename = "pj_0.1.6_all.deb"
    digest = hashlib.sha256(b"deb").hexdigest()
    index = (f"Package: pj\nVersion: 0.1.6\nArchitecture: all\nFilename: pool/main/p/{filename}\n"
             f"Size: 3\nSHA256: {digest}\n")

    def releases(self, repo):
        if repo != "MiguelRodo/pj":
            return []
        return [{"tag_name": "v0.1.6", "source_commit": "a"*40, "assets": [{
            "name": self.filename, "size": 3, "state": "uploaded", "digest": "sha256:" + self.digest,
            "browser_download_url": f"https://github.com/{repo}/releases/download/v0.1.6/{self.filename}",
        }]}]

    def test_regression(self):
        records = json.loads(Path("archive.json").read_text())["records"]
        self.assertEqual(Path("ARCHIVE.md").read_text(), render(records))
        for row in records:
            if row["status"] == "verified":
                self.assertTrue(has_evidence(row), row["filename"])
        for arch, digest in [
            ("amd64", "707ce196d4c6313ff4766ac8c0a81ef4699bf22cf71004322dd27ff69ea11cdd"),
            ("arm64", "9fc0ba531c4239e0a5f92db58cdadfdcd4507be5c95af88b124c1510289c9e93"),
        ]:
            row = next(r for r in records if r["filename"] == f"setupmjr_0.17.0_{arch}.deb")
            self.assertEqual(row["sha256"], digest)
            self.assertEqual(row["status"], "verified")
            self.assertEqual(row["apt_evidence"],
                             f"796a6d8a10b84d1836cfd243cfb885ef04967db6:dists/stable/main/binary-{arch}/Packages")

    def test_append_only(self):
        rows = []
        snapshot = [("commit:Packages", self.index)]
        append(rows, [], self.releases)
        append(rows, snapshot, lambda repo: [])
        append(rows, snapshot, self.releases)
        append(rows, snapshot, self.releases)
        append(rows, [("new:Packages", self.index.replace(self.digest, "0"*64))], self.releases)
        self.assertEqual([r["status"] for r in rows], ["release-only", "missing", "verified", "conflict"])
        self.assertIsNone(rows[0]["apt_evidence"])
        self.assertIsNone(rows[-1]["asset_url"])

    def test_recheck_without_surviving_index(self):
        rows = []
        append(rows, [("commit:Packages", self.index)], self.releases)
        initial = rows[0].copy()
        append(rows, [], lambda repo: [])
        append(rows, [], lambda repo: [])
        self.assertEqual(rows[0], initial)
        self.assertEqual(rows[-1]["status"], "missing")
        self.assertEqual(rows[-1]["apt_evidence"], "commit:Packages")

        def replaced(repo):
            result = self.releases(repo)
            if result:
                result[0]["assets"][0]["digest"] = "sha256:" + "0"*64
            return result

        append(rows, [], replaced)
        append(rows, [], replaced)
        self.assertEqual([r["status"] for r in rows],
                         ["verified", "missing", "conflict", "release-only"])
        with self.assertRaises(ValueError):
            recover(rows, self.filename, self.fail)
        append(rows, [], self.releases)
        append(rows, [], self.releases)
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[-1], initial)
        self.assert_retrievable(rows)
        # A second APT digest is ambiguous even if the latest row is verified.
        rows.insert(0, dict(initial, sha256="0"*64))
        with self.assertRaises(ValueError):
            recover(rows, self.filename, self.fail)

    def assert_retrievable(self, rows):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path.cwd()
            try:
                os.chdir(tmp)
                recover(rows, self.filename, lambda url, p: p.write_bytes(b"deb"))
                self.assertEqual(Path(self.filename).read_bytes(), b"deb")
            finally:
                os.chdir(cwd)

    def test_evidence_and_escaped_release_url(self):
        rows = []
        append(rows, [], self.releases)
        row = rows[0]
        row["status"] = "verified"
        for evidence in (None, "", "  "):
            row["apt_evidence"] = evidence
            with self.assertRaises(ValueError):
                recover(rows, self.filename, self.fail)
        self.filename = "pj_0.1.6+1A~2_all.deb"
        row.update(filename=self.filename, apt_evidence="pool/main/p/" + self.filename,
                   asset_url="https://github.com/MiguelRodo/pj/releases/download/v0.1.6/pj_0.1.6%2B1A~2_all.deb")
        self.assert_retrievable(rows)

    def test_recover_after_cleanup(self):
        rows = []
        append(rows, [("commit:Packages", self.index)], self.releases)
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path.cwd()
            try:
                os.chdir(tmp)
                pool = Path("pool")
                pool.mkdir()
                path = pool / self.filename
                path.write_bytes(b"deb")
                upstream = {rows[0]["asset_url"]: path.read_bytes()}
                path.unlink()
                with self.assertRaises(ValueError):
                    recover(rows, self.filename, lambda url, p: p.write_bytes(b"bad"))
                self.assertFalse(Path(self.filename).exists())
                recover(rows, self.filename, lambda url, p: p.write_bytes(upstream[url]))
                self.assertEqual(Path(self.filename).read_bytes(), b"deb")
                with self.assertRaises(FileExistsError):
                    recover(rows, self.filename, lambda url, p: p.write_bytes(upstream[url]))
            finally:
                os.chdir(cwd)
