"""Reject changed manifest and either raw unit report after a clean baseline."""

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
    with tempfile.TemporaryDirectory(prefix="reviewer-unit-71a-negative-", dir=HERE.parent) as temp:
        destination = Path(temp)
        shutil.copytree(HERE, destination, dirs_exist_ok=True)
        if rejected(destination):
            raise AssertionError("untampered packet was rejected")
        manifest = destination / "manifest.json"
        original = manifest.read_bytes()
        edited = json.loads(original)
        edited["files"]["unit312.xml"]["sha256"] = "0" * 64
        manifest.write_text(json.dumps(edited))
        if not rejected(destination):
            raise AssertionError("changed manifest was accepted")
        manifest.write_bytes(original)
        for name in ("unit312.xml", "unit314.xml"):
            report = destination / name
            body = bytearray(report.read_bytes())
            body[-1] ^= 1
            report.write_bytes(body)
            if not rejected(destination):
                raise AssertionError(f"changed {name} was accepted")
            report.write_bytes(bytes(body[:-1]) + bytes([body[-1] ^ 1]))
    print("untampered copy accepted; 3/3 negative controls rejected")


if __name__ == "__main__":
    main()
