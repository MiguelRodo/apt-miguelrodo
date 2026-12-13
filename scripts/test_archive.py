import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

from backfill import append, render
from recover import recover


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
