"""Show that changed local-workflow records cannot pass the packet verifier."""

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
    with tempfile.TemporaryDirectory(prefix="local-workflow-negative-", dir=HERE.parent) as temp:
        destination = Path(temp)
        shutil.copytree(HERE, destination, dirs_exist_ok=True)
        if rejected(destination):
            raise AssertionError("untampered packet was rejected")
        manifest = destination / "manifest.json"
        original = manifest.read_bytes()
        edited = json.loads(original)
        edited["files"]["verifiers.json"]["sha256"] = "0" * 64
        manifest.write_text(json.dumps(edited))
        if not rejected(destination):
            raise AssertionError("changed manifest was accepted")
        manifest.write_bytes(original)
        record = destination / "verifiers.json"
        data = bytearray(record.read_bytes())
        data[-2] ^= 1
        record.write_bytes(data)
        if not rejected(destination):
            raise AssertionError("changed run record was accepted")
    print("untampered copy accepted; 2/2 negative controls rejected")


if __name__ == "__main__":
    main()
