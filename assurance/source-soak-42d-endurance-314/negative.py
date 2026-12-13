"""Demonstrate rejection of raw, manifest and coherently rehashed semantic changes."""

import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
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
    with tempfile.TemporaryDirectory(prefix="source-soak-negative-", dir=HERE.parent) as temp:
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
        with zipfile.ZipFile(io.BytesIO(original_archive)) as prior:
            members = {name: prior.read(name) for name in prior.namelist()}
        key = "314/cycles.jsonl"
        lines = members[key].splitlines()
        first = json.loads(lines[0])
        first["packet"]["stage_history"][-1] = "NO_DISCOVERY"
        lines[0] = json.dumps(first, sort_keys=True, separators=(",", ":")).encode()
        members[key] = b"\n".join(lines) + b"\n"
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as changed:
            for name, body in sorted(members.items()):
                changed.writestr(name, body)
        changed_archive = buffer.getvalue()
        archive.write_bytes(changed_archive)
        edited = json.loads(original)
        edited["files"][key] = {
            "bytes": len(members[key]),
            "sha256": hashlib.sha256(members[key]).hexdigest(),
        }
        edited["archive_bytes"] = len(changed_archive)
        edited["archive_sha256"] = hashlib.sha256(changed_archive).hexdigest()
        manifest.write_text(json.dumps(edited))
        if not rejected(destination):
            raise AssertionError("rehashed false outcome was accepted")
    print("untampered copy accepted; 3/3 negative controls rejected")


if __name__ == "__main__":
    main()
