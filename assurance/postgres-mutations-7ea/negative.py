"""Check that the retained PostgreSQL mutation packet rejects forged success."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def accepted(packet: Path) -> bool:
    return subprocess.run(  # noqa: S603 -- fixed local packet verifier
        [sys.executable, str(packet / "verify.py")],
        cwd=HERE.parents[1], capture_output=True, check=False,
    ).returncode == 0


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="postgres-mutation-negative-", dir=HERE.parent) as name:
        packet = Path(name)
        for filename in ("verify.py", "manifest.json", "raw.zip"):
            shutil.copy2(HERE / filename, packet / filename)
        if not accepted(packet):
            raise AssertionError("untampered packet rejected")

        original_manifest = (packet / "manifest.json").read_bytes()
        original_archive = (packet / "raw.zip").read_bytes()

        manifest = json.loads(original_manifest)
        manifest["archive_sha256"] = "0" * 64
        (packet / "manifest.json").write_text(json.dumps(manifest))
        if accepted(packet):
            raise AssertionError("changed archive hash accepted")

        (packet / "manifest.json").write_bytes(original_manifest)
        changed = bytearray(original_archive)
        changed[-1] ^= 1
        (packet / "raw.zip").write_bytes(changed)
        if accepted(packet):
            raise AssertionError("changed archive bytes accepted")

        with zipfile.ZipFile(HERE / "raw.zip") as archive:
            bodies = {member: archive.read(member) for member in archive.namelist()}
        report = json.loads(bodies["mutation/report.json"])
        report["killed"] = 52
        bodies["mutation/report.json"] = (
            json.dumps(report, sort_keys=True, separators=(",", ":")) + "\n"
        ).encode()
        with zipfile.ZipFile(packet / "raw.zip", "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for member, body in bodies.items():
                archive.writestr(member, body)
        manifest = json.loads(original_manifest)
        for member, body in bodies.items():
            manifest["files"][member] = {
                "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
            }
        raw = (packet / "raw.zip").read_bytes()
        manifest["archive_bytes"] = len(raw)
        manifest["archive_sha256"] = hashlib.sha256(raw).hexdigest()
        (packet / "manifest.json").write_text(json.dumps(manifest))
        if accepted(packet):
            raise AssertionError("rebound failed mutation count accepted")
    print("untampered packet accepted; 3/3 altered packets rejected")


if __name__ == "__main__":
    main()
