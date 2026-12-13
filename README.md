# apt-miguelrodo

Personal APT repository hosted on GitHub Pages, providing signed Debian packages for MiguelRodo utilities.

The repository uses a Debian-style multi-architecture layout (`pool/` + `dists/`) so `Architecture: all` packages and architecture-specific packages such as `amd64` and `arm64` can coexist in one source.

[Add the repository](#add-the-repository) · [Upgrade installed tools](#upgrade-installed-tools) · [Recover a package](#recover-a-historical-package) · [Switch installation methods](#moving-a-machine-between-channels)

## Upgrade installed tools

Keep using APT for system-wide installations of `setupmjr`, `repos`, `pj` and
`projects`. For example, to update an existing installation of `repos`, run
the following as an administrator.

```bash
sudo apt-get update
sudo apt-get install --only-upgrade repos
```

Use the package name you installed. A specific older package may have left
the live index. Consult the [historical package ledger](https://github.com/MiguelRodo/apt-miguelrodo/blob/main/ARCHIVE.md)
before attempting a downgrade. No migration is required to stay on APT.

On an HPC account or another machine without administrator access, see the
[standalone release guides](#available-packages) in the upstream repositories.
Use `TOOL self-update --check` for a read-only preview only on releases
that include that command. A standalone update keeps one previous binary for
`TOOL self-update --rollback`. Keep an independent backup before switching
to an older release without that command. The new installers refuse to hide
another copy on PATH. Check ownership before [changing channels](#moving-a-machine-between-channels).

## Hosting and retention

GitHub Pages serves the root of `main`. The weekly cleanup keeps the newest patch of each minor version for each package and architecture. For example, 0.12.6 and 0.13.0 can coexist. When 0.13.1 arrives, it replaces 0.13.0 at the next cleanup.

Cleanup removes superseded packages from Git history, regenerates signed indexes and force-pushes `main`. Fetch a fresh copy before publishing. Avoid running releases during cleanup, scheduled for Sunday at 03:00 UTC. The hourly pj import skips packages already present with identical bytes and an index entry.

## Recover a historical package

Use [ARCHIVE.md](https://github.com/MiguelRodo/apt-miguelrodo/blob/main/ARCHIVE.md) to find the original filename. You need Python 3, curl and dpkg-deb. From a trusted
checkout of this repository, run the following in an empty directory.
Replace the script path and architecture as needed.

```bash
python3 /path/to/apt-miguelrodo/scripts/recover.py setupmjr_0.17.0_amd64.deb
dpkg-deb -f setupmjr_0.17.0_amd64.deb Package Version Architecture
```

This downloads a verified publication into the current directory, checks its
size and SHA-256 against the committed ledger, and refuses to replace existing
files. It does not change the system. If you decide to install that older
version, review the proposed dependency changes before accepting
`sudo apt install ./setupmjr_0.17.0_amd64.deb`. To return to the normal APT
upgrade path, run `sudo apt update` and `sudo apt install --only-upgrade setupmjr`.

### What the archive proves

[archive.json](archive.json) is an append-only ledger of observations.
Historical evidence records the Git commit and Packages index where a package
appeared. Cleanup can rewrite those commits, so keep the ledger through cleanup.
The initial backfill examined the flat and per-architecture indexes through
`d108ea664af51a2bf41db76de95c29a5fb62eeb9`. It matched 190 publications by
filename, architecture, size and SHA-256 against GitHub Release asset metadata.
Another 19 release assets lacked surviving APT evidence. Absence of evidence
cannot establish whether a package ever appeared in APT.

The ledger trusts the reviewed Git history and GitHub's release metadata at
observation time. The source commit identifies the version tag's target at that
time. It does not attest to a build. Older releases can be mutable and the
archive does not store a second copy of the bytes. A changed or missing asset
can prevent recovery. A release-only observation is insufficient for recovery.

### Refreshing the ledger

Run `python3 scripts/backfill.py` in a full checkout with authenticated GitHub
CLI access to the four upstream repositories. Review both generated files and
run `python3 -B -m unittest discover -s scripts`. The script appends observations
for new releases, missing assets, digest conflicts or newly established APT
evidence. Review any gap before cleanup. Repeated scans preserve existing
records, including evidence from earlier Git history. Refresh also checks
publications whose indexes no longer survive. An upstream deletion or digest
change blocks recovery until the original bytes are verified again. A
release-only checksum cannot establish APT publication. Competing published
checksums for the same filename block automatic recovery even after refresh.

The publisher records the exact package and signed index entry as `unverified`
until an archive check matches it to a release. Refresh the ledger after a
release batch to make newly published packages available to `recover.py`.
Review and commit both generated files together.

The pj importer checks the released asset digest, package name, version and
architecture before signing. It sets `APT_SOURCE_REPOSITORY` to `MiguelRodo/pj`.
Keep the shared publisher checkout and prune action on the same reviewed
commit. Keep signing enabled for both jobs. Set `APT_SIGNING_KEY_PASSPHRASE`
for a protected signing key.

Weekly cleanup checks the full history of each selected path and downloads
the corresponding release asset before rewriting history. A missing asset,
different bytes or a lookup failure stops cleanup. A concurrent push
invalidates the lease. In that case, rerun from the updated branch.
Protect deliberate APT pins with the action's `keep` input using
`package=version`. The prune workflow uses these `archive_repositories` mappings.

```text
pj=MiguelRodo/pj
projects=MiguelRodo/github-projects-skill
repos=MiguelRodo/repos
setupmjr=MiguelRodo/setupmjr
```

## Choosing an installation method

Keep the signed repository for shared Linux machines and existing installations.
It handles dependencies and system-wide upgrades. Standalone releases serve
non-root accounts and HPC users. For research containers use a reviewed
feature version with committed per-architecture hashes. Never update tools
as a startup side effect.

The repository still has users of the legacy Dev Container feature. Continuing
here means maintaining signing, cleanup and the ledger. Reconsider hosting
after the new installers have shipped and those users have migrated. A hosting
change would not remove the need for trustworthy historical digests.

### Moving a machine between channels

1. Check `type -a setupmjr repos pj projects` and record installed versions
   with `dpkg-query -W setupmjr repos pj projects`. Keep configuration and
   a verified copy of each package needed for rollback.
2. To stay on APT, use the normal system upgrade process. No migration is required.
   To switch, have the administrator simulate removal with `apt-get -s remove PACKAGE`.
   Check dependants first, especially setupmjr's dependency on repos. If another
   user needs the package or removal is unsafe, keep APT.
3. Remove only the selected package through APT without purging configuration.
   Confirm no other copy is on PATH. Follow the tool's release installer instructions
   as your ordinary user. Verify the version and location before resuming work.
4. To revert, remove the standalone copy with its installer or remove only its
   verified user-local files. Have the administrator install the original version
   through APT or use `apt-get install ./FILE.deb` with a verified recovered file.
   Restore dependencies first. Confirm the command resolves to the managed copy.

## Add the repository

```bash
# 1. Install prerequisites
sudo apt-get install -y curl gpg

# 2. Add the GPG signing key
curl -fsSL https://miguelrodo.github.io/apt-miguelrodo/KEY.gpg \
  | sudo gpg --dearmor -o /usr/share/keyrings/apt-miguelrodo.gpg

# 3. Add the repository source
echo "deb [signed-by=/usr/share/keyrings/apt-miguelrodo.gpg] https://miguelrodo.github.io/apt-miguelrodo stable main" \
  | sudo tee /etc/apt/sources.list.d/apt-miguelrodo.list

# 4. Update package lists
sudo apt-get update
```

After that, install packages normally with `apt-get install <package>`.

## Repository layout

- Package files are stored under `pool/main/<bucket>/`, where the bucket is derived from the package name, for example `pool/main/p/` for `pj` and `pool/main/s/` for `setupmjr`.
- Package indexes are published per architecture under:
  - `dists/stable/main/binary-amd64/Packages.gz`
  - `dists/stable/main/binary-arm64/Packages.gz`
  - `dists/stable/main/binary-all/Packages.gz`
- Signed distribution metadata is published at:
  - `dists/stable/InRelease` (preferred)
  - `dists/stable/Release` + `dists/stable/Release.gpg`

APT should be treated as the installation interface. Consumers should not depend on a package's exact `pool/` path unless they genuinely need a direct `.deb` URL.

## Release-backed publishing

Packages are published from versioned upstream releases rather than by treating this repository as their source tree.

For `pj`, `.github/workflows/import-pj-release.yml` checks the latest `MiguelRodo/pj` GitHub Release, downloads that release's `pj_<version>_all.deb`, then imports the exact artifact into this repository and regenerates the signed APT metadata. This means the APT package follows released `pj` versions, not unreleased commits on `pj/main`.

Other release workflows may publish their generated Debian artifacts directly into this repository using the shared release tooling in `MiguelRodo/actions`.

## Available packages

The current repository indexes include these primary packages:

### `pj` — Local operator launcher

Source: [MiguelRodo/pj](https://github.com/MiguelRodo/pj)

```bash
sudo apt-get install -y pj
```

The package is architecture-independent and is imported from the versioned `pj` GitHub Release artifact.

### `setupmjr` — Cross-platform setup utility

Source: [MiguelRodo/setupmjr](https://github.com/MiguelRodo/setupmjr)

```bash
sudo apt-get install -y setupmjr
```

If APT manages `pj`, use `sudo apt-get install --only-upgrade pj` after refreshing package lists.

### `projects` — Deterministic GitHub Project administration CLI

Source: [MiguelRodo/github-projects-skill](https://github.com/MiguelRodo/github-projects-skill)

```bash
sudo apt-get install -y projects
```

### `repos` — Multi-repository management tool

Source: [MiguelRodo/repos](https://github.com/MiguelRodo/repos)

```bash
sudo apt-get install -y repos
```

Manage multiple Git repositories as a unified workspace from a `repos.list` file.

## Migration notes

### Old flat source entry

If you previously used:

```bash
deb [signed-by=/usr/share/keyrings/apt-miguelrodo.gpg] https://miguelrodo.github.io/apt-miguelrodo ./
```

replace it with:

```bash
deb [signed-by=/usr/share/keyrings/apt-miguelrodo.gpg] https://miguelrodo.github.io/apt-miguelrodo stable main
```

### Architecture usage

- Shell and other architecture-independent packages may use `Architecture: all`.
- Compiled CLI packages may be published as `amd64`, `arm64`, or other architectures.
- A normal source entry is preferred. APT automatically considers the native architecture plus `all` packages.

To restrict an installation explicitly:

```bash
deb [arch=amd64 signed-by=/usr/share/keyrings/apt-miguelrodo.gpg] https://miguelrodo.github.io/apt-miguelrodo stable main
```

### Direct `.deb` URLs

Old root URLs such as:

```text
https://miguelrodo.github.io/apt-miguelrodo/<package>_<version>_<arch>.deb
```

are not stable. Prefer APT. If a direct download is unavoidable, use the package's current path under:

```text
https://miguelrodo.github.io/apt-miguelrodo/pool/main/<bucket>/<package>_<version>_<arch>.deb
```
