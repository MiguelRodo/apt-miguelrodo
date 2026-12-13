"""Recover an exact .deb from a trusted archive.json without installing it."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


def download(url, path):
    subprocess.run(["curl", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                    "-o", str(path), url], check=True)


def recover(records, filename, fetch=download):
    if not re.fullmatch(r"[a-z0-9+._-]+\.deb", filename):
        raise ValueError("Specify a package filename without a path")
    matches = [r for r in records if r["filename"] == filename]
    if not matches or matches[-1]["status"] != "verified" or len({r["sha256"] for r in matches}) > 1:
        raise ValueError("No unambiguous, verified publication")
    record = matches[-1]
    url = record["asset_url"]
    if url != f"https://github.com/{record['repository']}/releases/download/{record['tag']}/{filename}":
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
