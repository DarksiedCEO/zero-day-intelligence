"""Prove queued semantic tampering is rejected after rebinding outer hashes."""

import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from verify import HERE, ROOT, verify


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


if __name__ == "__main__":
    verify()
    for name in ("attempt", "payload", "hmac"):
        control(name)
    print("untampered packet accepted; 3/3 rehashed queued faults rejected")
