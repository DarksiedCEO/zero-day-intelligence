"""Reject changed manifest, successful raw bytes and failed-attempt evidence."""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def rejected(directory: Path) -> bool:
    process = subprocess.run(  # noqa: S603 -- fixed local verifier
        [sys.executable, str(directory / "verify.py")],
        cwd=HERE.parents[1],
        capture_output=True,
        text=True,
        check=False,
    )
    return process.returncode != 0


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="core-mutation-negative-", dir=HERE.parent) as temp:
        destination = Path(temp)
        shutil.copytree(HERE, destination, dirs_exist_ok=True)
        if rejected(destination):
            raise AssertionError("untampered packet was rejected")
        manifest = destination / "manifest.json"
        original = manifest.read_bytes()
        edited = json.loads(original)
        edited["archive_sha256"] = "0" * 64
        manifest.write_text(json.dumps(edited))
        if not rejected(destination):
            raise AssertionError("changed archive identity was accepted")
        manifest.write_bytes(original)
        archive = destination / "raw.zip"
        original_archive = archive.read_bytes()
        data = bytearray(original_archive)
        data[-1] ^= 1
        archive.write_bytes(data)
        if not rejected(destination):
            raise AssertionError("changed raw archive was accepted")
        archive.write_bytes(original_archive)
        failed = destination / "failed-report.json"
        changed = bytearray(failed.read_bytes())
        changed[-1] ^= 1
        failed.write_bytes(changed)
        if not rejected(destination):
            raise AssertionError("changed failed-attempt record was accepted")
    print("untampered copy accepted; 3/3 negative controls rejected")


if __name__ == "__main__":
    main()
