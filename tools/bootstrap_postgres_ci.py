"""Build a disposable, hash-pinned PostgreSQL server for hosted lab tests.

This is a builder-owned test dependency, not a production PostgreSQL install.
Only the fixed public release source is accepted. Nothing is installed globally.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import tarfile
import urllib.request
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "artifacts/postgres-lab"
VERSION = "18.7"
ARCHIVE_NAME = f"postgresql-{VERSION}.tar.bz2"
URL = f"https://ftp.postgresql.org/pub/source/v{VERSION}/{ARCHIVE_NAME}"
SHA256 = "441dfae4280cae3e0425e5f876f80559fb0731c140f1aae22b3e5a54d0411bfd"
MAX_DOWNLOAD = 30 * 1024 * 1024
MAX_EXPANDED = 500 * 1024 * 1024
BINARIES = ("postgres", "initdb", "pg_ctl", "psql", "pg_dump", "pg_restore")


def lab_root() -> Path:
    """Reject planted links before writing build inputs under this checkout."""
    artifacts = ROOT / "artifacts"
    for path in (artifacts, LAB):
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            raise RuntimeError("PostgreSQL laboratory path is not an owned directory")
    LAB.mkdir(parents=True, exist_ok=True)
    if LAB.resolve() != ROOT.resolve() / "artifacts/postgres-lab":
        raise RuntimeError("PostgreSQL laboratory path escaped the worktree")
    return LAB


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def download() -> Path:
    lab_root()
    archive = LAB / ARCHIVE_NAME
    if archive.exists():
        return archive
    temporary = LAB / f"{ARCHIVE_NAME}.part"
    if temporary.exists():
        raise RuntimeError("stale partial source download")
    try:
        with urllib.request.urlopen(URL, timeout=30) as source, temporary.open("xb") as sink:
            amount = 0
            while chunk := source.read(1024 * 1024):
                amount += len(chunk)
                if amount > MAX_DOWNLOAD:
                    raise RuntimeError("PostgreSQL source exceeds download bound")
                sink.write(chunk)
        if digest(temporary) != SHA256:
            raise RuntimeError("PostgreSQL source digest mismatch")
        temporary.rename(archive)
    finally:
        temporary.unlink(missing_ok=True)
    return archive


def inspect_archive(archive: Path) -> list[tarfile.TarInfo]:
    if archive.stat().st_size > MAX_DOWNLOAD or digest(archive) != SHA256:
        raise RuntimeError("PostgreSQL source digest or size mismatch")
    members: list[tarfile.TarInfo] = []
    expanded = 0
    with tarfile.open(archive, "r:bz2") as source:
        for member in source:
            name = PurePosixPath(member.name)
            if (
                name.is_absolute()
                or ".." in name.parts
                or not name.parts
                or name.parts[0] != f"postgresql-{VERSION}"
                or not (member.isdir() or member.isfile())
            ):
                raise RuntimeError("unsafe PostgreSQL source member")
            expanded += member.size
            if expanded > MAX_EXPANDED:
                raise RuntimeError("PostgreSQL source exceeds expanded bound")
            members.append(member)
    if not members:
        raise RuntimeError("empty PostgreSQL source archive")
    return members


def extract(archive: Path, members: list[tarfile.TarInfo]) -> Path:
    lab_root()
    source_dir = LAB / f"postgresql-{VERSION}"
    if source_dir.exists():
        raise RuntimeError("source directory already exists")
    with tarfile.open(archive, "r:bz2") as source:
        source.extractall(LAB, members=members, filter="data")
    if not (source_dir / "configure").is_file():
        raise RuntimeError("source configure script missing")
    return source_dir


def build(archive: Path) -> Path:
    lab_root()
    members = inspect_archive(archive)
    prefix = LAB / "install"
    manifest_path = LAB / "manifest.json"
    if prefix.exists() or manifest_path.exists():
        raise RuntimeError("refusing to replace an existing laboratory install")
    source_dir = extract(archive, members)
    sdk = subprocess.run(
        ["/usr/bin/xcrun", "--sdk", "macosx", "--show-sdk-path"],
        check=True,
        text=True,
        capture_output=True,
        timeout=30,
    ).stdout.strip()
    # A newer CLT SDK on the developer host links arm64e.x1, which the local
    # linker cannot consume. macos-15 runners use the selected 15.x SDK.
    compatible_local_sdk = Path("/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk")
    if compatible_local_sdk.is_dir():
        sdk = str(compatible_local_sdk)
    if not sdk or not Path(sdk).is_dir():
        raise RuntimeError("macOS SDK unavailable")
    temp = LAB / "tmp"
    temp.mkdir(exist_ok=True)
    env = {
        "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
        "SDKROOT": sdk,
        "CC": "/usr/bin/clang",
        "LANG": "C",
        "LC_ALL": "C",
        "TMPDIR": str(temp),
    }
    commands = [
        [
            "./configure",
            f"--prefix={prefix}",
            "--without-icu",
            "--without-readline",
            "--without-zlib",
            "--without-ldap",
        ],
        ["/usr/bin/make", "-j4"],
        ["/usr/bin/make", "install"],
    ]
    log_path = LAB / "build.log"
    for command in commands:
        with log_path.open("a") as log:
            log.write(f"COMMAND {command!r}\n")
            log.flush()
            subprocess.run(  # noqa: S603 - source digest is pinned before configure
                command,
                cwd=source_dir,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
                timeout=1200,
            )
    binaries = {name: digest(prefix / "bin" / name) for name in BINARIES}
    toolchain = {}
    for name, command in {
        "clang": ["/usr/bin/clang", "--version"],
        "make": ["/usr/bin/make", "--version"],
        "xcrun_default_sdk": ["/usr/bin/xcrun", "--sdk", "macosx", "--show-sdk-version"],
    }.items():
        toolchain[name] = subprocess.run(  # noqa: S603 - fixed local tool paths
            command, env=env, check=True, capture_output=True, text=True, timeout=30
        ).stdout.splitlines()[0]
    manifest = {
        "version": VERSION,
        "source_url": URL,
        "sha256": SHA256,
        "server_binary": str(prefix / "bin/postgres"),
        "server_binary_sha256": binaries["postgres"],
        "binaries_sha256": binaries,
        "commands": commands,
        "environment": env,
        "platform": platform.platform(),
        "toolchain": toolchain,
        "production_certified": False,
        "status": "built",
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return prefix / "bin"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, help="use an existing archive for offline tests")
    parser.add_argument("--check-archive", action="store_true")
    args = parser.parse_args()
    archive = args.archive if args.archive is not None else download()
    members = inspect_archive(archive)
    if args.check_archive:
        print(json.dumps({"sha256": SHA256, "members": len(members)}))
        return
    binary_dir = build(archive)
    print(json.dumps({"binary_dir": str(binary_dir), "sha256": digest(binary_dir / "postgres")}))


if __name__ == "__main__":
    main()
