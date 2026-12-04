"""Check retained two-interpreter source-bound laboratory exports."""

import hashlib
import json
import subprocess
import zipfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def git_blob(commit: str, name: str) -> bytes:
    require(len(commit) == 40 and all(c in "0123456789abcdef" for c in commit)
            and not Path(name).is_absolute() and ".." not in Path(name).parts,
            "invalid Git reference")
    return subprocess.run(  # noqa: S603 -- fixed Git and validated reference
        ["/usr/bin/git", "show", f"{commit}:{name}"], cwd=ROOT,
        capture_output=True, check=True).stdout


def verify() -> dict[str, Any]:
    manifest = json.loads((HERE / "manifest.json").read_text())
    commit, tree = manifest["commit"], manifest["tree"]
    actual_tree = subprocess.run(  # noqa: S603 -- fixed Git and validated pin
        ["/usr/bin/git", "rev-parse", f"{commit}^{{tree}}"], cwd=ROOT,
        capture_output=True, text=True, check=True).stdout.strip()
    require(actual_tree == tree, "Git tree differs")
    archive_path = HERE / "raw.zip"
    require(archive_path.stat().st_size == manifest["archive_bytes"] and
            digest(archive_path.read_bytes()) == manifest["archive_sha256"],
            "archive identity differs")
    files = manifest["files"]
    require(len(files) == 20, "raw file inventory differs")
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)) and set(names) == set(files),
                "archive names differ")
        for name in names:
            require(not Path(name).is_absolute() and ".." not in Path(name).parts
                    and not name.endswith("/"), "unsafe archive member")
            data = archive.read(name)
            require(len(data) == files[name]["bytes"] and
                    digest(data) == files[name]["sha256"], "raw file changed")

        for abi in ("312", "314"):
            prefix = abi + "/"
            summary = json.loads(archive.read(prefix + "summary.json"))
            audit = json.loads(archive.read(prefix + "audit.json"))
            lifecycle_bytes = archive.read(prefix + "server/lifecycle.json")
            lifecycle = json.loads(lifecycle_bytes)
            stream = archive.read(prefix + "cycles.jsonl")
            rows = [json.loads(line) for line in stream.splitlines()]
            require(summary["state"] == "COMPLETED" and
                    summary["reason"] == "both_source_bound_public_controls" and
                    summary["cycles"] == 2 and
                    summary["qualification"] == "UNQUALIFIED_LABORATORY" and
                    summary["certification"] == "HELD" and
                    summary["source_unchanged"] is True and
                    summary["source"]["commit"] == commit and
                    summary["source"]["tree"] == tree and
                    summary["server_stopped"] is True and
                    summary["lifecycle_sha256"] == digest(lifecycle_bytes) and
                    lifecycle["server_started"] is True and
                    lifecycle["stopped"] is True and
                    lifecycle["faults"] == [],
                    "source or owned-server completion differs")
            require(summary["cycle_stream"] == {
                "bytes": len(stream), "records": 2, "sha256": digest(stream)},
                "cycle stream differs")
            require(audit["state"] == "CONSISTENT" and
                    audit["profile"] == "finite" and
                    audit["commit"] == commit and audit["tree"] == tree and
                    audit["cycle_stream"] == summary["cycle_stream"] and
                    audit["cycles"] == 2 and audit["resolved_cases"] == 48,
                    "original auditor output differs")
            require(len(rows) == 2 and
                    [(row["fixture"], row["packet"]["stage_history"][-1])
                     for row in rows] == [("positive", "HELD"),
                                         ("negative", "NO_DISCOVERY")] and
                    all(len(row["events"]) == 7 and
                        len(row["outcomes"]["outcomes"]) == 24 and
                        row["canonical_scores_recomputed"] is True and
                        row["packet"] == row["historical_packet"] and
                        row["certification"] == "HELD" and
                        row["qualification"] == "UNQUALIFIED_LABORATORY"
                        for row in rows),
                    "public controls or recovery differ")
            for row in rows:
                capture = row["worker_capture"]
                require(len(capture["startups"]) == len(capture["workers"]) == 1 and
                        capture["startups"][0]["backend"] == "macos-seatbelt" and
                        len(capture["startups"][0]["checks"]) == 7 and
                        all(check["passed"] is True for check in
                            capture["startups"][0]["checks"]) and
                        capture["workers"][0]["result"]["returncode"] == 0 and
                        capture["workers"][0]["read_roots"] == [],
                        "native cognitive worker receipt differs")
            sources = summary["source"]["files"]
            installed = summary["installed"]["files"]
            require(len(sources) >= 50 and len(installed) == 28 and
                    summary["installed"]["editable"] is False and
                    all(installed[name] == sources["src/zero_day/" + name]
                        for name in installed), "installed source differs")
            for name, expected in sources.items():
                require(digest(git_blob(commit, name)) == expected,
                        "pinned source blob differs")

        changed_stream = archive.read("negative/cycles.jsonl")
        changed_summary_bytes = archive.read("negative/summary.json")
        changed_summary = json.loads(changed_summary_bytes)
        changed_heartbeat = json.loads(archive.read("negative/heartbeat.json"))
        original_summary = json.loads(archive.read("312/summary.json"))
        original_heartbeat = json.loads(archive.read("312/heartbeat.json"))
        changed_heartbeat_digest = changed_heartbeat["summary_sha256"]
        original_rows = [json.loads(line) for line in
                         archive.read("312/cycles.jsonl").splitlines()]
        changed_rows = [json.loads(line) for line in changed_stream.splitlines()]
        changed_score = changed_rows[0]["packet"]["evaluation"]["score"]["scores"][0][
            "summary"]["brier_improvement"]
        original_score = original_rows[0]["packet"]["evaluation"]["score"]["scores"][0][
            "summary"]["brier_improvement"]
        require(changed_summary["cycle_stream"] == {
            "bytes": len(changed_stream), "records": 2,
            "sha256": digest(changed_stream)}, "negative stream hash was not rewrapped")
        changed_rows[0]["packet"]["evaluation"]["score"]["scores"][0]["summary"][
            "brier_improvement"] = original_score
        changed_summary["cycle_stream"] = original_summary["cycle_stream"]
        changed_heartbeat["summary_sha256"] = original_heartbeat["summary_sha256"]
        audit_result = json.loads(archive.read("negative/audit-stdout.json"))
        require(changed_score == 0.99 and changed_rows == original_rows and
                changed_summary == original_summary and
                changed_heartbeat_digest == digest(changed_summary_bytes) and
                changed_heartbeat == original_heartbeat and
                manifest["negative_audit_exit_code"] == 1 and
                audit_result == {"state": "INCONSISTENT",
                                 "error": {"cycle_ordinal": 1, "stage": "cycle"}} and
                archive.read("negative/audit-stderr.log") == b"" and
                archive.read("negative/server/lifecycle.json") ==
                archive.read("312/server/lifecycle.json"),
                "rewrapped semantic negative control differs")
    return {"state": "VERIFIED_SAME_TEAM", "python312": "2_controls_48_cases",
            "python314": "2_controls_48_cases", "semantic_negative": "REJECTED",
            "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
