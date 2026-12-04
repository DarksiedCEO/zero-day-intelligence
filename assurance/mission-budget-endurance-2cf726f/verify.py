"""Verify the complete closed capture and recompute each mission through the auditor."""

import hashlib
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MAX_FILES = 1800
MAX_FILE = 1_000_000
MAX_ARCHIVE = 12_000_000


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def parse(data: bytes) -> Any:
    return json.loads(data)


def verify() -> dict[str, object]:
    manifest = parse((HERE / "manifest.json").read_bytes())
    source = (ROOT / "tools" / "audit_mission_budget_lab.py").read_bytes()
    require(sha(source) == manifest["auditor_source_sha256"], "auditor source differs")
    commit = manifest["producer_commit"]
    require(isinstance(commit, str) and len(commit) == 40 and
            all(character in "0123456789abcdef" for character in commit),
            "producer revision is not a SHA-1 commit identity")
    git = subprocess.run(  # noqa: S603 -- fixed git executable and validated object ID
        ["/usr/bin/git", "cat-file", "-e", f"{commit}^{{commit}}"],
        cwd=ROOT, capture_output=True, check=False)
    require(git.returncode == 0, "producer commit unavailable")
    archive_path = HERE / "raw.zip"
    require(archive_path.stat().st_size == manifest["archive_bytes"] <= MAX_ARCHIVE,
            "archive byte count")
    require(sha(archive_path.read_bytes()) == manifest["archive_sha256"],
            "archive digest")
    files = manifest["files"]
    require(isinstance(files, dict) and 1 <= len(files) <= MAX_FILES, "file count")
    with zipfile.ZipFile(archive_path) as archive:
        entries = archive.infolist()
        names = [entry.filename for entry in entries]
        require(len(names) == len(set(names)) and set(names) == set(files),
                "archive path inventory differs")
        require(all(not Path(name).is_absolute() and ".." not in Path(name).parts
                    and not name.endswith("/") for name in names), "unsafe archive path")
        for entry in entries:
            expected = files[entry.filename]
            require(entry.file_size == expected["bytes"] <= MAX_FILE,
                    "entry byte count differs")
            require(sha(archive.read(entry)) == expected["sha256"],
                    "entry digest differs")

        def item(name: str) -> Any:
            return parse(archive.read(name))

        scripts = item("harness-sha256.json")
        for name, expected in scripts.items():
            require(sha(archive.read(name)) == expected, "harness source differs")
        for mode, count in (("control", 1), ("smoke", 2), ("long", 117)):
            outer = f"outer-{mode}/"
            direct = item(outer + "original-session.json")
            waited = item(outer + "wait.json")
            command = item(outer + "command.json")
            mode_summary = item(mode + "/summary.json")
            require(direct["exit_code"] == waited["actual_exit"] == 0 and
                    direct["direct_wait_sha256"] == sha(archive.read(outer + "wait.json")) and
                    waited["pid"] == command["pid"] and command["source"] == scripts and
                    waited["stdout_sha256"] == sha(archive.read(outer + "stdout.log")) and
                    waited["stderr_sha256"] == sha(archive.read(outer + "stderr.log")),
                    "original outer wait differs")
            require(mode_summary["state"] == "COMPLETED" and
                    mode_summary["source_unchanged"] is True and
                    mode_summary["harness_sha256"] == scripts["endurance.py"] and
                    mode_summary["actual_spend"] == 0 and
                    mode_summary["provider_invocations"] == 0 and
                    len(mode_summary["batches"]) == count,
                    "original mode summary differs")
            for index in range(count):
                child = item(f"{mode}/child-{index:03d}.json")
                producer = item(f"{mode}/batch-{index:03d}/producer.json")
                require(child["exit_code"] == 0 and child["reaped"] is True and
                        child["timed_out"] is False and
                        child["argv"][0] == producer["executable"] and
                        producer["producer"]["commit"] == commit and
                        producer["producer"]["sha256"] ==
                        "ac066528b07552bda88f391fef65f331a8601bb72cef3e291941e6860a2dee25",
                        "original batch execution identity differs")
        wait = item("outer-long/wait.json")
        terminal_bytes = archive.read("long/summary.json")
        terminal = parse(terminal_bytes)
        require(wait["actual_exit"] == 0 and wait["reaped"] is True and
                wait["elapsed_through_child_wait_seconds"] >= 14_400 and
                wait["terminal_summary_sha256"] == sha(terminal_bytes),
                "four-hour actual wait and terminal receipt")
        require(terminal["state"] == "COMPLETED" and
                terminal["source_unchanged"] is True and
                len(terminal["batches"]) == 117, "completed batch record")
        verified = item("verified.json")
        require(verified["profile_results"]["long"]["batches"] == 117 and
                verified["profile_results"]["long"]["ops"] == 14_976 and
                verified["profile_results"]["long"]["rows"] == 30_888,
                "builder totals")
        observer = item("auditor-closed-results.json")
        require(observer["state"] == "CHECKED_CLOSED_SAME_TEAM" and
                observer["auditor_source_sha256"] == sha(source) and
                observer["batches"] == 117 and observer["missions"] == 936 and
                len(observer["results"]) == 117, "auditor observation shape")

        sys.path.insert(0, str(ROOT / "tools"))
        from audit_mission_budget_lab import (  # type: ignore[import-not-found]
            audit_snapshot,
            verify_export,
        )

        missions = 0
        with tempfile.TemporaryDirectory(prefix="genesis-closed-budget-") as temp:
            for index, reference in enumerate(terminal["batches"]):
                prefix = f"long/batch-{index:03d}/"
                image = archive.read(prefix + "budget.sqlite")
                batch_bytes = archive.read(prefix + "batch.json")
                batch = parse(batch_bytes)
                require(sha(image) == reference["snapshot_sha256"] and
                        sha(batch_bytes) == reference["result_sha256"],
                        "closed batch differs")
                require(len(batch["missions"]) == 8, "batch mission count")
                observed = observer["results"][index]
                require(observed["batch"] == index and
                        observed["snapshot_sha256"] == sha(image) and
                        len(observed["missions"]) == 8, "auditor batch binding")
                db = Path(temp) / f"batch-{index:03d}.sqlite"
                db.write_bytes(image)
                for mission_index, expected in enumerate(batch["missions"]):
                    raw = archive.read(prefix + f"manifest-{mission_index}.json")
                    require(sha(raw) == batch["manifests"][mission_index]["sha256"],
                            "capture manifest differs")
                    snapshot = audit_snapshot(db, raw)
                    actual = verify_export(snapshot.export_wire, raw)
                    balance = expected["expected_balance"]
                    summary = actual.summary
                    require((summary.cap, summary.spent, summary.held,
                             summary.available) == tuple(balance[key] for key in
                                                          ("cap", "spent", "held", "available")),
                            "independent balance differs")
                    require([(op.request.operation_key, op.phase,
                              op.cost.actual_micro_usd if op.cost else 0)
                             for op in summary.operations] ==
                            [(fact["key"], fact["phase"], fact["cost"])
                             for fact in expected["facts"]],
                            "independent phase differs")
                    prior = observed["missions"][mission_index]
                    require(prior["mission"] == mission_index and
                            prior["history_sha256"] == actual.history_sha256 and
                            prior["export_sha256"] == sha(snapshot.export_wire) and
                            prior["spent"] == summary.spent and prior["held"] == summary.held,
                            "original auditor observation differs")
                    require(snapshot.store_events == 264 and snapshot.store_missions == 8 and
                            snapshot.producer_execution_evidence == "UNVERIFIED" and
                            actual.producer_execution_evidence == "UNVERIFIED",
                            "whole-snapshot scope or evidence label differs")
                    missions += 1
                db.unlink()
    return {"state": "REPRODUCED_SAME_TEAM", "files": len(files),
            "batches": 117, "missions": missions,
            "producer_execution_evidence": "UNVERIFIED", "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
