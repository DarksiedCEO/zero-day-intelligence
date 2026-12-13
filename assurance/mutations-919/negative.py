"""Reject changed manifest and altered raw process evidence."""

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


def rejected(directory: Path) -> bool:
    process = subprocess.run(  # noqa: S603 -- fixed local verifier
        [sys.executable, str(directory / "verify.py")],
        cwd=HERE.parents[1],
        capture_output=True,
        text=True,
        check=False,
    )
    return process.returncode != 0


def rebound(directory: Path, bodies: dict[str, bytes], original_manifest: bytes) -> None:
    archive_path = directory / "raw.zip"
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, body in bodies.items():
            archive.writestr(name, body)
    manifest = json.loads(original_manifest)
    for name, body in bodies.items():
        manifest["files"][name] = {
            "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
        }
    raw = archive_path.read_bytes()
    manifest["archive_bytes"] = len(raw)
    manifest["archive_sha256"] = hashlib.sha256(raw).hexdigest()
    (directory / "manifest.json").write_text(json.dumps(manifest))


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
        edited = json.loads(original)
        edited["tree"] = "0" * 40
        manifest.write_text(json.dumps(edited))
        if not rejected(destination):
            raise AssertionError("changed producer tree was accepted")

        with zipfile.ZipFile(HERE / "raw.zip") as archive_reader:
            bodies = {name: archive_reader.read(name) for name in archive_reader.namelist()}
        report = json.loads(bodies["report.json"])
        first = report["results"][0]
        junit = f'{first["mutation"]["name"]}/baseline/junit.xml'
        if (
            len(bodies[junit]) > 100_000
            or b"<!DOCTYPE" in bodies[junit]
            or b"<!ENTITY" in bodies[junit]
        ):
            raise AssertionError("unsafe retained JUnit")
        xml = ET.fromstring(bodies[junit])  # noqa: S314 -- bounded retained fixture
        xml[0].set("tests", str(int(xml[0].get("tests", "0")) + 1))
        bodies[junit] = ET.tostring(xml, encoding="utf-8")
        first["baseline"]["junit_sha256"] = hashlib.sha256(bodies[junit]).hexdigest()
        bodies["report.json"] = (
            json.dumps(report, sort_keys=True, separators=(",", ":")) + "\n"
        ).encode()
        rebound(destination, bodies, original)
        if not rejected(destination):
            raise AssertionError("rebound contradictory JUnit count was accepted")
    print("untampered copy accepted; 4/4 negative controls rejected")


if __name__ == "__main__":
    main()
