"""Reject modified retained soak bytes after accepting an untouched packet."""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def rejected(directory: Path) -> bool:
    result = subprocess.run(  # noqa: S603 -- fixed local verifier
        [sys.executable, str(directory / "verify.py")],
        cwd=HERE.parents[1], capture_output=True, text=True, check=False,
    )
    return result.returncode != 0


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="reviewer-soak-negative-", dir=HERE.parent) as temp:
        destination = Path(temp)
        shutil.copytree(HERE, destination, dirs_exist_ok=True)
        if rejected(destination):
            raise AssertionError("untampered packet was rejected")
        manifest = destination / "manifest.json"
        original = manifest.read_bytes()
        changed = json.loads(original)
        changed["archive_sha256"] = "0" * 64
        manifest.write_text(json.dumps(changed))
        if not rejected(destination):
            raise AssertionError("changed archive identity was accepted")
        manifest.write_bytes(original)
        archive = destination / "raw.zip"
        body = bytearray(archive.read_bytes())
        body[-1] ^= 1
        archive.write_bytes(body)
        if not rejected(destination):
            raise AssertionError("changed raw archive was accepted")
    print("untampered copy accepted; 2/2 negative controls rejected")


if __name__ == "__main__":
    main()
