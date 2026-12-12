"""Prove queued semantic tampering is rejected after rebinding outer hashes."""

import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from verify import (
    HERE,
    ROOT,
    read_regular,
    source_paths,
    verify,
    verify_local_inventory,
    verify_source_file,
)


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def control(fault: str) -> None:
    manifest = json.loads((HERE / "manifest.json").read_text())
    with tempfile.TemporaryDirectory(prefix="queued-negative-", dir="/private/tmp") as directory:
        target = Path(directory).resolve() / "bundle"
        shutil.copytree(HERE / "raw/312", target)
        cycles = [json.loads(line) for line in (target / "cycles.jsonl").read_bytes().splitlines()]
        job = cycles[0]["queue_acknowledgements"]["completion"]
        if fault == "attempt":
            job["attempts"] = 2
        elif fault == "payload":
            job["payload_json"] = "{}"
        elif fault == "hmac":
            result = json.loads(job["result_json"])
            result["request_hmac_sha256"] = "0" * 64
            job["result_json"] = canonical(result).decode()
        else:
            raise ValueError("unknown fault")
        stream = b"".join(canonical(cycle) + b"\n" for cycle in cycles)
        (target / "cycles.jsonl").write_bytes(stream)
        summary = json.loads((target / "summary.json").read_bytes())
        summary["cycle_stream"] = {
            "bytes": len(stream), "records": len(cycles),
            "sha256": hashlib.sha256(stream).hexdigest(),
        }
        summary_bytes = canonical(summary)
        (target / "summary.json").write_bytes(summary_bytes)
        heartbeat = json.loads((target / "heartbeat.json").read_bytes())
        heartbeat["summary_sha256"] = hashlib.sha256(summary_bytes).hexdigest()
        (target / "heartbeat.json").write_bytes(canonical(heartbeat))
        result = subprocess.run(  # noqa: S603 -- fixed local auditor and pinned receipt
            [str(ROOT / ".venv/bin/python"),
             str(ROOT / "tools/audit_source_laboratory.py"),
             "--bundle", str(target),
             "--expected-commit", manifest["commit"],
             "--expected-tree", manifest["tree"]],
            cwd=ROOT, capture_output=True, text=True, timeout=45,
        )
        report = json.loads(result.stdout)
        if (result.returncode != 1 or report["state"] != "INCONSISTENT"
                or report["error"] != {"stage": "cycle", "cycle_ordinal": 1}):
            raise ValueError(
                f"{fault} was not rejected at queued cycle: {result.returncode} {report}"
            )


def auditor_source_control() -> None:
    with tempfile.TemporaryDirectory(
        prefix="queued-auditor-negative-", dir="/private/tmp"
    ) as directory:
        path = Path(directory) / "audit_source_laboratory.py"
        path.write_bytes(
            (ROOT / "tools/audit_source_laboratory.py").read_bytes() + b"\n# changed\n"
        )
        try:
            verify_source_file("tools/audit_source_laboratory.py", path)
        except ValueError as exc:
            if "differs from producer pin" not in str(exc):
                raise
        else:
            raise ValueError("modified auditor bytes were accepted")


def oversized_receipt_control() -> None:
    with tempfile.TemporaryDirectory(
        prefix="queued-oversized-negative-", dir="/private/tmp"
    ) as directory:
        path = Path(directory) / "cycles.jsonl"
        with path.open("wb") as stream:
            stream.truncate(1024 * 1024 + 1)
        try:
            read_regular(path, 1024 * 1024)
        except ValueError as exc:
            if "oversized" not in str(exc):
                raise
        else:
            raise ValueError("oversized receipt was accepted")


def shadow_module_control() -> None:
    with tempfile.TemporaryDirectory(
        prefix="queued-shadow-negative-", dir="/private/tmp"
    ) as directory:
        root = Path(directory)
        for name in source_paths():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        (root / "tools/json.py").touch()
        try:
            verify_local_inventory(root)
        except ValueError as exc:
            if "inventory differs" not in str(exc):
                raise
        else:
            raise ValueError("untracked import-shadow module was accepted")


if __name__ == "__main__":
    verify()
    for name in ("attempt", "payload", "hmac"):
        control(name)
    auditor_source_control()
    oversized_receipt_control()
    shadow_module_control()
    print(
        "untampered packet accepted; 3/3 queue faults, auditor mutation, "
        "oversized receipt and import shadow rejected"
    )
