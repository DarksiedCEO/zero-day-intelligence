"""Demonstrate that the packet verifier rejects changed manifest and raw bytes."""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def rejected(directory: Path) -> subprocess.CompletedProcess[str]:
    process = subprocess.run(  # noqa: S603 -- fixed local verifier
        [sys.executable, str(directory / "verify.py")],
        cwd=HERE.parents[1],
        capture_output=True,
        text=True,
        check=False,
    )
    return process


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def semantic_tamper(directory: Path, *, kind: str) -> None:
    """Recompute all byte bindings after forging one failed control."""
    archive_path = directory / "raw.zip"
    with zipfile.ZipFile(archive_path) as archive:
        records = {name: archive.read(name) for name in archive.namelist()}
    receipt_name = "312-a/receipt.json"
    operator_name = "312-a/operator.json"
    receipt = json.loads(records[receipt_name])
    if kind == "cleanup":
        receipt["staging_cleanup_confirmed"] = False
    elif kind == "scope":
        receipt["scope_control"]["checks"]["deny-aegis-source-write-open"] = False
    elif kind == "path":
        receipt["scope_command"]["argv"][7] += ".wrong"
    elif kind == "symlink":
        receipt["scope_control"]["checks"]["deny-aegis-symlink-read"] = False
    elif kind == "identity":
        receipt["scope_control"]["identity"]["euid"] = 0
    elif kind == "extra":
        receipt["certification"] = "CERTIFIED"
    records[receipt_name] = canonical(receipt)
    operator = json.loads(records[operator_name])
    operator["receipt_sha256"] = digest(records[receipt_name])
    if kind == "reservation":
        operator["reservation_sha256"] = "0" * 64
    records[operator_name] = canonical(operator)
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, body in records.items():
            archive.writestr(name, body)
    manifest_path = directory / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    for name, body in records.items():
        manifest["files"][name] = {"bytes": len(body), "sha256": digest(body)}
    raw = archive_path.read_bytes()
    manifest["archive_bytes"] = len(raw)
    manifest["archive_sha256"] = digest(raw)
    manifest_path.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="reviewer-identity-negative-", dir=HERE.parent) as temp:
        destination = Path(temp)
        shutil.copytree(HERE, destination, dirs_exist_ok=True)
        if rejected(destination).returncode != 0:
            raise AssertionError("untampered packet was rejected")
        manifest = destination / "manifest.json"
        original = manifest.read_bytes()
        edited = json.loads(original)
        edited["archive_sha256"] = "0" * 64
        manifest.write_text(json.dumps(edited))
        if rejected(destination).returncode == 0:
            raise AssertionError("changed archive identity was accepted")
        manifest.write_bytes(original)
        archive = destination / "raw.zip"
        data = bytearray(archive.read_bytes())
        data[-1] ^= 1
        archive.write_bytes(data)
        if rejected(destination).returncode == 0:
            raise AssertionError("changed raw archive was accepted")
        shutil.copy2(HERE / "raw.zip", archive)
        semantic_tamper(destination, kind="scope")
        result = rejected(destination)
        if result.returncode == 0 or "worker scope proof differs" not in result.stderr:
            raise AssertionError("rebound failed scope control was not rejected semantically")
        shutil.copy2(HERE / "raw.zip", archive)
        manifest.write_bytes(original)
        semantic_tamper(destination, kind="cleanup")
        result = rejected(destination)
        if result.returncode == 0 or "source-bound transport receipt differs" not in result.stderr:
            raise AssertionError("rebound failed cleanup control was not rejected semantically")
        shutil.copy2(HERE / "raw.zip", archive)
        manifest.write_bytes(original)
        semantic_tamper(destination, kind="reservation")
        result = rejected(destination)
        if result.returncode == 0 or "source-bound transport receipt differs" not in result.stderr:
            raise AssertionError("rebound reservation mismatch was not rejected semantically")
        shutil.copy2(HERE / "raw.zip", archive)
        manifest.write_bytes(original)
        semantic_tamper(destination, kind="extra")
        result = rejected(destination)
        if result.returncode == 0 or "source-bound transport receipt differs" not in result.stderr:
            raise AssertionError("rebound extra authority claim was not rejected semantically")
        shutil.copy2(HERE / "raw.zip", archive)
        manifest.write_bytes(original)
        semantic_tamper(destination, kind="symlink")
        result = rejected(destination)
        if result.returncode == 0 or "worker scope proof differs" not in result.stderr:
            raise AssertionError("rebound symlink escape claim was not rejected semantically")
        shutil.copy2(HERE / "raw.zip", archive)
        manifest.write_bytes(original)
        semantic_tamper(destination, kind="identity")
        result = rejected(destination)
        if result.returncode == 0 or "scope process identity differs" not in result.stderr:
            raise AssertionError("rebound process identity mismatch was not rejected")
        shutil.copy2(HERE / "raw.zip", archive)
        manifest.write_bytes(original)
        semantic_tamper(destination, kind="path")
        result = rejected(destination)
        if result.returncode == 0 or "worker scope proof differs" not in result.stderr:
            raise AssertionError("rebound producer command path was not rejected semantically")
    print("untampered copy accepted; 9/9 negative controls rejected")


if __name__ == "__main__":
    main()
