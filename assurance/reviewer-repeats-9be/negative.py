"""Prove an intact copied packet verifies and both byte tamper controls fail."""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def check(directory: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 -- fixed local verifier and owned copy
        [sys.executable, str(directory / "verify.py")],
        cwd=HERE.parents[1], capture_output=True, text=True, check=False,
    )


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="reviewer-packet-negative-", dir=HERE.parent) as root:
        packet = Path(root) / "packet"
        shutil.copytree(HERE, packet)
        if check(packet).returncode != 0:
            raise AssertionError("untampered copied packet did not verify")
        manifest = packet / "manifest.json"
        original = manifest.read_bytes()
        edited = json.loads(original)
        edited["archive_sha256"] = "0" * 64
        manifest.write_text(json.dumps(edited))
        result = check(packet)
        if result.returncode == 0 or "archive bytes differ" not in result.stderr:
            raise AssertionError("changed manifest identity was not rejected")
        manifest.write_bytes(original)
        if check(packet).returncode != 0:
            raise AssertionError("restored packet did not verify")
        archive = packet / "raw.zip"
        data = bytearray(archive.read_bytes())
        data[-1] ^= 1
        archive.write_bytes(data)
        result = check(packet)
        if result.returncode == 0 or "archive bytes differ" not in result.stderr:
            raise AssertionError("changed raw archive was not rejected")
    print("2/2 tamper controls rejected after clean-copy acceptance")


if __name__ == "__main__":
    main()
