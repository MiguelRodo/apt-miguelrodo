"""Recover an exact .deb from a trusted archive.json without installing it."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import quote


def download(url, path):
    subprocess.run(["curl", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                    "-o", str(path), url], check=True)


def has_evidence(row):
    evidence = row.get("apt_evidence")
    return isinstance(evidence, str) and bool(evidence.strip())


def recover(records, filename, fetch=download):
    if not re.fullmatch(r"[a-zA-Z0-9+._:%~-]+\.deb", filename):
        raise ValueError("Specify a package filename without a path")
    matches = [r for r in records if r["filename"] == filename]
    published = {r["sha256"] for r in matches if has_evidence(r)}
    if (not matches or matches[-1]["status"] != "verified"
            or not has_evidence(matches[-1]) or len(published) != 1):
        raise ValueError("No unambiguous, verified publication")
    record = matches[-1]
    url = record["asset_url"]
    tag = quote(record["tag"], safe="")
    if url != f"https://github.com/{record['repository']}/releases/download/{tag}/{quote(filename)}":
        raise ValueError("Unexpected release URL")
    with tempfile.TemporaryDirectory() as temp:
        package = Path(temp) / filename
        fetch(url, package)
        if (package.stat().st_size != record["size"]
                or hashlib.sha256(package.read_bytes()).hexdigest() != record["sha256"]):
            raise ValueError("Release asset size or SHA-256 mismatch")
        with open(filename, "xb") as output, package.open("rb") as source:
            shutil.copyfileobj(source, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("filename")
    args = parser.parse_args()
    ledger = Path(__file__).resolve().parents[1] / "archive.json"
    recover(json.loads(ledger.read_text())["records"], args.filename)
