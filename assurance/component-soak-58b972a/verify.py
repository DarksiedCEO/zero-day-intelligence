"""Verify this evidence packet without opening a database or importing its runtime."""
if not __debug__:
    raise SystemExit("verification requires enabled assertions")

import hashlib
import json
from collections import Counter
from pathlib import Path

root = Path(__file__).resolve().parent
inventory = json.loads((root / "inventory.json").read_text())
actual = {}
for path in root.rglob("*"):
    assert not path.is_symlink(), path
    if not path.is_file() or path == root / "inventory.json":
        continue
    relative = path.relative_to(root)
    assert not set(relative.parts).intersection({".git", ".venv", ".venv314", "__pycache__", "data", "bin", "socket"})
    assert path.suffix != ".pyc"
    actual[str(relative)] = hashlib.sha256(path.read_bytes()).hexdigest()
assert actual == inventory
summary = json.loads((root / "raw/run/summary.json").read_text())
manifest = json.loads((root / "manifest.json").read_text())
heartbeat = json.loads((root / "raw/run/heartbeat.json").read_text())
records = [json.loads(line) for line in (root / "raw/run/cycles.jsonl").read_text().splitlines()]
counts = json.loads((root / "derived-counts.json").read_text())
assert summary["source"] == json.loads((root / "raw/postrun/fingerprint.json").read_text())
assert manifest["summary_sha256"] == heartbeat["summary_sha256"] == actual["raw/run/summary.json"]
assert manifest["cycles_sha256"] == actual["raw/run/cycles.jsonl"]
installed = json.loads((root / "raw/postrun/installed-sources.json").read_text())
assert installed["exact_source_equality"]
assert installed["installed_files"] == installed["checkout_runtime_files"]
assert len(installed["installed_files"]) == 21
for name, digest in installed["installed_files"].items():
    assert actual["source/src/zero_day/" + name] == digest
assert manifest["counts"] == counts
assert manifest["runtime_source_count"] == 21
assert manifest["tool_source_count"] == 7
assert manifest["source_hash_count"] == 30
assert summary["state"] == "COMPLETED" and summary["reason"] == "insufficient_cycle_window"
assert len(records) == summary["cycles"] == counts["records"] == 711
assert [r["index"] for r in records] == list(range(711))
assert sum(r["cases"] for r in records) == counts["case_total"] == 17064
assert dict(Counter(r["fixture"] for r in records)) == counts["fixtures"]
assert dict(Counter(r["outcome"] for r in records)) == counts["outcomes"]
assert sum(r["crash_control"] is True for r in records) == counts["crash_control_true_count"] == 29
assert [r["index"] for r in records if r["crash_control"]] == counts["crash_control_indices"]
assert sum(r["database_bytes"] is not None for r in records) == counts["database_sample_count"] == 72
for name, digest in summary["source"]["files"].items():
    assert actual["source/" + name] == digest
lifecycle_name = "raw/run/server/run-ojt49y5c/lifecycle.json"
assert actual[lifecycle_name] == manifest["lifecycle_sha256_observed_during_curation"]
lifecycle = json.loads((root / lifecycle_name).read_text())
assert lifecycle["stopped"] and not lifecycle["faults"]
owned = next(p for p in lifecycle["processes"] if p.get("pid") == 61505)
assert owned["parent_owned"] and owned["reaped"] and owned["returncode"] == 0
assert owned["shutdown"]["forced"] is False
assert "source_unchanged" not in summary and "lifecycle_sha256" not in summary
print(json.dumps({"packet_integrity": "verified", "files": len(actual), "cycles": len(records),
                  "case_instances": counts["case_total"], "qualification": "UNQUALIFIED_LABORATORY",
                  "certification": "HELD"}, sort_keys=True))
