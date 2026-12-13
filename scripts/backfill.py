"""Append historical APT and GitHub release observations to the Debian ledger."""

import json
import re
import subprocess
from pathlib import Path

from render_archive import render
from recover import has_evidence

REPOS = {
    "pj": "MiguelRodo/pj",
    "projects": "MiguelRodo/github-projects-skill",
    "repos": "MiguelRodo/repos",
    "setupmjr": "MiguelRodo/setupmjr",
}


def output(*args):
    return subprocess.check_output(args, text=True)


def indexes():
    # The pool can be rewritten while old indexes survive. Read their blobs
    # directly, including the original flat layout and all architecture indexes.
    history = output("git", "log", "--reverse", "--format=%H", "--no-renames",
                     "--raw", "--no-abbrev", "--", "Packages", "dists/**/Packages")
    for line in history.splitlines():
        if not line:
            continue
        if not line.startswith(":"):
            commit = line
            continue
        _, _, _, blob, change, path = line.split()
        if change != "D":
            yield f"{commit}:{path}", output("git", "cat-file", "blob", blob)


def releases(repository):
    pages = json.loads(output("gh", "api", "--paginate", "--slurp",
                              f"repos/{repository}/releases"))
    for page in pages:
        for release in page:
            tag = release["tag_name"]
            if release["draft"] or not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
                continue
            if any(a["name"].endswith(".deb") for a in release["assets"]):
                release["source_commit"] = output(
                    "gh", "api", f"repos/{repository}/commits/{tag}", "--jq", ".sha"
                ).strip()
                yield release


def publications(snapshots):
    for evidence, content in snapshots:
        for stanza in content.strip().split("\n\n"):
            if not stanza:
                continue
            fields = dict(line.split(": ", 1) for line in stanza.splitlines()
                          if not line.startswith((" ", "\t")) and ": " in line)
            filename = Path(fields["Filename"]).name
            digest = fields["SHA256"]
            if not re.fullmatch("[a-f0-9]{64}", digest):
                raise ValueError(f"Invalid digest for {filename} in {evidence}")
            version = fields["Version"]
            yield dict(package=fields["Package"], architecture=fields["Architecture"],
                       version=version, filename=filename, size=int(fields["Size"]),
                       sha256=digest, apt_evidence=evidence,
                       repository=REPOS[fields["Package"]],
                       tag="v" + version.split(":")[-1].split("-")[0])


def append(records, snapshots, fetch=releases):
    assets = {}
    for package, repo in REPOS.items():
        for release in fetch(repo):
            for asset in release["assets"]:
                name = asset["name"]
                if not name.endswith(".deb") or asset["state"] != "uploaded":
                    continue
                version = release["tag_name"][1:]
                match = re.fullmatch(re.escape(f"{package}_{version}") +
                                     r"((?:[+-][a-zA-Z0-9.+~-]+)?)_([a-z0-9-]+)\.deb", name)
                digest = asset.get("digest") or ""
                if not match or name in assets or not re.fullmatch("sha256:[a-f0-9]{64}", digest):
                    raise ValueError(f"Check asset name, uniqueness and SHA-256 for {repo}/{name}")
                assets[name] = dict(
                    package=package, version=version + match[1], architecture=match[2], filename=name,
                    size=asset["size"], sha256=digest[7:], repository=repo,
                    tag=release["tag_name"], asset_url=asset["browser_download_url"],
                    source_commit=release["source_commit"], apt_evidence=None,
                    status="release-only",
                )

    seen = {(r["filename"], r["sha256"]): r for r in records}
    # Recheck recorded publications even when cleanup has removed the index.
    known = {(r["filename"], r["sha256"]): r for r in records if has_evidence(r)}
    for row in publications(snapshots):
        known.setdefault((row["filename"], row["sha256"]), row)
    matched = set()
    for key, prior in known.items():
        record = prior.copy()
        name = record["filename"]
        asset = assets.get(name)
        if not asset:
            record.update(status="missing", source_commit=None, asset_url=None)
        elif all(record[k] == asset[k] for k in (
            "sha256", "size", "repository", "tag", "architecture"
        )):
            record.update(status="verified", source_commit=asset["source_commit"],
                          asset_url=asset["asset_url"])
            matched.add(name)
        else:
            record.update(status="conflict", source_commit=None, asset_url=None)
        if key in seen and seen[key]["status"] == record["status"] and has_evidence(seen[key]):
            continue
        seen[key] = record
        records.append(record)
    for name, asset in assets.items():
        if name not in matched and (name, asset["sha256"]) not in seen:
            records.append(asset)


def save(ledger):
    Path("archive.json").write_text(json.dumps(ledger, sort_keys=True, indent=2) + "\n")
    Path("ARCHIVE.md").write_text(render(ledger["records"]))


if __name__ == "__main__":
    ledger = json.loads(Path("archive.json").read_text())
    if ledger["schema"] != 1:
        raise ValueError("Unsupported archive schema")
    append(ledger["records"], indexes())
    save(ledger)
