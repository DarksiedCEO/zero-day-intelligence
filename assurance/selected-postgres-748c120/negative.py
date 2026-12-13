"""Require the retained PostgreSQL packet to reject byte and semantic tampering."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def accepted(packet: Path) -> bool:
    return subprocess.run(  # noqa: S603 -- fixed local packet verifier
        [sys.executable, str(packet / "verify.py")],
        cwd=HERE.parents[1], capture_output=True, check=False,
    ).returncode == 0


def rebind(packet: Path, original_manifest: bytes, bodies: dict[str, bytes]) -> None:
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


def main() -> None:
    with tempfile.TemporaryDirectory(
        prefix="identity-unit-negative-", dir=HERE.parent
    ) as name:
        packet = Path(name)
        for file in ("verify.py", "manifest.json", "raw.zip"):
            shutil.copy2(HERE / file, packet / file)
        if not accepted(packet):
            raise AssertionError("untampered packet rejected")
        original_manifest = (packet / "manifest.json").read_bytes()
        original_archive = (packet / "raw.zip").read_bytes()

        manifest = json.loads(original_manifest)
        manifest["archive_sha256"] = "0" * 64
        (packet / "manifest.json").write_text(json.dumps(manifest))
        if accepted(packet):
            raise AssertionError("changed manifest accepted")

        (packet / "manifest.json").write_bytes(original_manifest)
        changed = bytearray(original_archive)
        changed[-1] ^= 1
        (packet / "raw.zip").write_bytes(changed)
        if accepted(packet):
            raise AssertionError("changed archive accepted")

        with zipfile.ZipFile(HERE / "raw.zip") as archive:
            bodies = {member: archive.read(member) for member in archive.namelist()}
        summary = json.loads(bodies["312/summary.json"])
        summary["state"] = "PASS"
        summary["junit"]["failures"] = 1
        bodies["312/summary.json"] = (json.dumps(
            summary, sort_keys=True, separators=(",", ":")
        ) + "\n").encode()
        rebind(packet, original_manifest, bodies)
        if accepted(packet):
            raise AssertionError("rebound failed test count accepted")

        with zipfile.ZipFile(HERE / "raw.zip") as archive:
            bodies = {member: archive.read(member) for member in archive.namelist()}
        junit = ET.fromstring(bodies["312/junit.xml"])  # noqa: S314 -- fixed bounded receipt
        ET.SubElement(next(junit.iter("testcase")), "failure", message="planted failure")
        bodies["312/junit.xml"] = ET.tostring(junit, encoding="utf-8", xml_declaration=True)
        summary = json.loads(bodies["312/summary.json"])
        summary["artifact_hashes"]["junit.xml"] = hashlib.sha256(
            bodies["312/junit.xml"]
        ).hexdigest()
        bodies["312/summary.json"] = (json.dumps(
            summary, sort_keys=True, separators=(",", ":")
        ) + "\n").encode()
        rebind(packet, original_manifest, bodies)
        if accepted(packet):
            raise AssertionError("rebound contradictory JUnit case accepted")
    print("untampered packet accepted; 4/4 altered packets rejected")


if __name__ == "__main__":
    main()
