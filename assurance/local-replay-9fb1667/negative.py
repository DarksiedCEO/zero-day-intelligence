"""Prove the local replay packet refuses rebound false success."""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def accepted(packet: Path) -> bool:
    return subprocess.run(  # noqa: S603 -- fixed local verifier
        [sys.executable, str(packet / "verify.py")], cwd=HERE.parents[1],
        capture_output=True, check=False,
    ).returncode == 0


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="local-replay-negative-", dir=HERE.parent) as name:
        packet = Path(name)
        for file in ("verify.py", "manifest.json", "raw.zip"):
            shutil.copy2(HERE / file, packet / file)
        if not accepted(packet):
            raise AssertionError("untampered packet rejected")
        original_manifest = (packet / "manifest.json").read_bytes()
        original_archive = (packet / "raw.zip").read_bytes()
        changed = bytearray(original_archive)
        changed[-1] ^= 1
        (packet / "raw.zip").write_bytes(changed)
        if accepted(packet):
            raise AssertionError("changed archive accepted")

        with zipfile.ZipFile(HERE / "raw.zip") as archive:
            bodies = {member: archive.read(member) for member in archive.namelist()}
        summary = json.loads(bodies["312/summary.json"])
        summary["checks"][0]["returncode"] = 1
        bodies["312/summary.json"] = (json.dumps(
            summary, sort_keys=True, separators=(",", ":")
        ) + "\n").encode()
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
            raise AssertionError("rebound failed verifier accepted")

        with zipfile.ZipFile(HERE / "raw.zip") as archive:
            bodies = {member: archive.read(member) for member in archive.namelist()}
        summary = json.loads(bodies["312/summary.json"])
        name = next(iter(summary["installed"]["files"]))
        summary["installed"]["files"][name] = "0" * 64
        bodies["312/summary.json"] = (json.dumps(
            summary, sort_keys=True, separators=(",", ":")
        ) + "\n").encode()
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
            raise AssertionError("rebound stale installed wheel accepted")

        with zipfile.ZipFile(HERE / "raw.zip") as archive:
            bodies = {member: archive.read(member) for member in archive.namelist()}
        with sqlite3.connect(":memory:") as db:
            db.deserialize(bodies["312/negative.sqlite"])
            db.execute("UPDATE events SET stage='HELD' WHERE seq=7")
            db.commit()
            bodies["312/negative.sqlite"] = db.serialize()
        summary = json.loads(bodies["312/summary.json"])
        summary["negative_ledger"]["sha256"] = hashlib.sha256(
            bodies["312/negative.sqlite"]
        ).hexdigest()
        bodies["312/summary.json"] = (json.dumps(
            summary, sort_keys=True, separators=(",", ":")
        ) + "\n").encode()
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
            raise AssertionError("rebound changed persisted terminal stage accepted")

        with zipfile.ZipFile(HERE / "raw.zip") as archive:
            bodies = {member: archive.read(member) for member in archive.namelist()}
        negative = json.loads(bodies["312/negative.json"])
        negative["reason"] = "forged different reason"
        bodies["312/negative.json"] = (json.dumps(
            negative, sort_keys=True, separators=(",", ":")
        ) + "\n").encode()
        summary = json.loads(bodies["312/summary.json"])
        summary["negative_packet_sha256"] = hashlib.sha256(
            bodies["312/negative.json"]
        ).hexdigest()
        bodies["312/summary.json"] = (json.dumps(
            summary, sort_keys=True, separators=(",", ":")
        ) + "\n").encode()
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
            raise AssertionError("rebound changed negative reason accepted")
    print("untampered packet accepted; 5/5 altered packets rejected")


if __name__ == "__main__":
    main()
