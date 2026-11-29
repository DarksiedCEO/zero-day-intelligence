"""Curate one completed historical component run; no database or native actions."""
import hashlib
import json
import shutil
import subprocess
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

BUNDLE = Path(__file__).resolve().parent
REPO = BUNDLE.parents[1]
CLONE = REPO / "artifacts/week-one-58b972a-execution"
RUN = CLONE / "artifacts/soak-extended"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    assert sha(source) == sha(target)


def write(name, value):
    path = BUNDLE / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


summary = json.loads((RUN / "summary.json").read_text())
assert sha(RUN / "summary.json") == "51e1ec77cf69ee3f5eadaeaacb44dd6453883f6bea411b0c6969efe5dfb66924"
source = summary["source"]
assert source["commit"] == "58b972aaed24347be37d6c13b2a81ef717e4d705"
assert source["tree"] == "32db00c940cfba32b00eeb54c00c7170eb0dde82"
postrun = json.loads((BUNDLE / "raw/postrun/fingerprint.json").read_text())
assert postrun == source
installed = json.loads((BUNDLE / "raw/postrun/installed-sources.json").read_text())
assert installed["exact_source_equality"] and len(installed["installed_files"]) == 21
for name, digest in source["files"].items():
    original = CLONE / name
    assert sha(original) == digest
    copy(original, BUNDLE / "source" / name)
for name in ("summary.json", "heartbeat.json", "cycles.jsonl"):
    copy(RUN / name, BUNDLE / "raw/run" / name)
server = Path(summary["server_run"])
assert server == RUN / "server/run-ojt49y5c"
for path in server.iterdir():
    if path.is_file() and not path.is_symlink() and path.suffix in {".json", ".log"}:
        copy(path, BUNDLE / "raw/run/server" / server.name / path.name)
for name in ("extended.stdout.log", "extended.stderr.log"):
    copy(CLONE / "artifacts/pinned-verification" / name, BUNDLE / "raw/driver" / name)
copy(CLONE / "artifacts/postgres-lab/manifest.json", BUNDLE / "raw/postgres-build-manifest.json")
for arguments, filename in ((["rev-parse", "HEAD", "HEAD^{tree}"], "git-identity.txt"),
                            (["status", "--porcelain"], "git-status.txt")):
    result = subprocess.run(["/usr/bin/git", *arguments], cwd=CLONE, capture_output=True, check=True)
    (BUNDLE / "raw/postrun" / filename).write_bytes(result.stdout)
    assert not result.stderr
assert not (BUNDLE / "raw/postrun/git-status.txt").read_bytes()
records = [json.loads(line) for line in (RUN / "cycles.jsonl").read_text().splitlines()]
assert len(records) == summary["cycles"] == 711
assert [r["index"] for r in records] == list(range(711))
assert all(r["cases"] == 24 and r["certification"] == "HELD" for r in records)
assert records[-1] == summary["last"]
heartbeat = json.loads((RUN / "heartbeat.json").read_text())
assert heartbeat["summary_sha256"] == sha(RUN / "summary.json")
assert heartbeat["heartbeat"] == summary["heartbeat_before_final"]
lifecycle = json.loads((server / "lifecycle.json").read_text())
assert lifecycle["stopped"] and lifecycle["server_started"] and not lifecycle["faults"]
processes = [p for p in lifecycle["processes"] if p.get("pid") == 61505]
assert len(processes) == 1
owned = processes[0]
assert owned["parent_owned"] and owned["started"] and owned["reaped"]
assert owned["returncode"] == 0 and owned["shutdown"]["forced"] is False
stats = {
    "records": len(records), "case_total": sum(r["cases"] for r in records),
    "cases_per_record": 24, "fixtures": dict(Counter(r["fixture"] for r in records)),
    "outcomes": dict(Counter(r["outcome"] for r in records)),
    "crash_control_true_count": sum(r["crash_control"] is True for r in records),
    "crash_control_indices": [r["index"] for r in records if r["crash_control"]],
    "database_sample_count": sum(r["database_bytes"] is not None for r in records),
    "max_sampled_database_bytes": max(r["database_bytes"] or 0 for r in records),
}
write("derived-counts.json", stats)
write("source-file-hashes.json", source["files"])
write("manifest.json", {
    "bundle_kind": "BUILDER_SIDE_HISTORICAL_COMPONENT_SOAK",
    "producer": "/root/offline_source_importer",
    "curated_at": datetime.now(UTC).isoformat(),
    "commit": source["commit"], "tree": source["tree"],
    "runtime_source_count": sum(name.startswith("src/") for name in source["files"]),
    "tool_source_count": sum(name.startswith("tools/") for name in source["files"]),
    "source_hash_count": len(source["files"]),
    "postrun_fingerprint_equal_to_recorded_source": True,
    "installed_runtime_sources_equal_to_checkout": True,
    "summary_sha256": sha(RUN / "summary.json"),
    "heartbeat_sha256": sha(RUN / "heartbeat.json"),
    "cycles_sha256": sha(RUN / "cycles.jsonl"),
    "lifecycle_sha256_observed_during_curation": sha(server / "lifecycle.json"),
    "raw_summary_state": summary["state"], "raw_stop_reason": summary["reason"],
    "timing": {"requested_duration_seconds": summary["requested_duration_seconds"],
               "raw_actual_elapsed_seconds": summary["actual_elapsed_seconds"],
               "raw_ended_at": summary["ended_at"],
               "measurement_boundary": "Sampled after loop/owned shutdown, before lifecycle validation and evidence publication; not parent-through-exit duration",
               "exact_parent_through_exit_duration": None},
    "parent_exit_observation": {"attribution": "Root task assignment; not independently reproduced by curator",
                                "session_id": 40654, "exit_code": 0,
                                "observed_at": "2026-11-29T18:11:39Z"},
    "owned_postgres": {"pid": 61505, "parent_owned": True, "reaped": True,
                       "returncode": 0, "forced": False, "faults": []},
    "raw_summary_fields_absent": ["source_unchanged", "lifecycle_sha256"],
    "qualification": "UNQUALIFIED_LABORATORY", "certification": "HELD",
    "counts": stats,
    "limitations": ["Component composition, not actual PhasedController execution",
                    "No full FrozenForecastBundle or independent score recomputation from this bundle",
                    "Known public synthetic fixtures; no predictive-skill, live provider or independent assurance proof",
                    "No exact two-hour through-exit or continuous execution claim",
                    "Fresh curation metadata does not rewrite or retroactively add raw summary fields",
                    "Separate actual phased abb four-hour run is outside this bundle"],
})
print(json.dumps({"curation": "verified", "counts": stats}, sort_keys=True))
