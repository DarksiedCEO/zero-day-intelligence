"""Verify preserved property execution and both original and corrected fuzz receipts."""

import hashlib
import json
import subprocess
import zipfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ORIGINAL = "8fec84979d7d32780b8d570fcae0cead0a61c083"
FIXED = "620dcd604e68660bc3c0128afd10805e51fd0d6c"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def parse(data: bytes) -> Any:
    return json.loads(data)


def git_object(commit: str, name: str) -> bytes:
    require(commit in (ORIGINAL, FIXED) and not Path(name).is_absolute() and
            ".." not in Path(name).parts, "unexpected Git object")
    return subprocess.run(  # noqa: S603 -- fixed git and allowlisted commit/path
        ["/usr/bin/git", "show", f"{commit}:{name}"], cwd=ROOT,
        capture_output=True, check=True).stdout


def verify() -> dict[str, object]:
    outer = parse((HERE / "manifest.json").read_bytes())
    archive_path = HERE / "raw.zip"
    require(archive_path.stat().st_size == outer["archive_bytes"] <= 2_000_000 and
            sha(archive_path.read_bytes()) == outer["archive_sha256"], "archive identity")
    files = outer["files"]
    require(isinstance(files, dict) and len(files) == 92 and
            all("checkout" not in Path(name).parts for name in files),
            "unbounded execution clone in archive")
    with zipfile.ZipFile(archive_path) as archive:
        names = [entry.filename for entry in archive.infolist()]
        require(len(names) == len(set(names)) and set(names) == set(files) and
                all(not Path(name).is_absolute() and ".." not in Path(name).parts
                    and not name.endswith("/") for name in names), "archive path set")
        for entry in archive.infolist():
            expected = files[entry.filename]
            require(entry.file_size == expected["bytes"] <= 500_000 and
                    sha(archive.read(entry)) == expected["sha256"],
                    "archive member differs")

        def item(name: str) -> Any:
            return parse(archive.read(name))

        original_source = item("source-before.json")
        require(original_source == item("source-after.json") ==
                item("source-after-native.json") and len(original_source) >= 100,
                "original execution source changed")
        for name, digest in original_source.items():
            require(sha(git_object(ORIGINAL, name)) == digest,
                    "original source differs from Git pin")
        receipts = item("property-receipts.json")
        require(len(receipts) == 4 and [(row["lane"], row["kind"],
                row["returncode"]) for row in receipts] ==
                [("312", "smoke", 0), ("312", "property", 0),
                 ("314", "smoke", 0), ("314", "property", 0)],
                "property process returns")
        plans = []
        for lane in ("312", "314"):
            summary = item(f"property-{lane}/summary.json")
            require(summary["state"] == "COMPLETED" and
                    summary["actual_execution_commit"] == ORIGINAL and
                    summary["configured_max_examples"] ==
                    summary["actual_entered_examples"] ==
                    summary["actual_completed_examples"] == 100 and
                    summary["producer_execution_evidence"] == "UNVERIFIED" and
                    summary["model_invocations"] == summary["real_spend"] == 0,
                    "property lane completion")
            rows = [parse(line) for line in archive.read(
                f"property-{lane}/examples.jsonl").splitlines()]
            require(len(rows) == 100 and [row["example"] for row in rows] ==
                    list(range(1, 101)), "property examples missing")
            for row in rows:
                require(len(row["plan"]) == len(row["independent_facts"]) ==
                        len(row["auditor_summaries"]) == 3,
                        "cross-scope property shape")
                for fact, audited in zip(row["independent_facts"],
                                         row["auditor_summaries"], strict=True):
                    require(all(fact[key] == audited[key] for key in (
                        "cap", "spent", "held", "available", "reserves", "claims",
                        "releases", "settlements", "unresolved_claims")),
                        "property fact/audit balance differs")
            plans.append([row["plan"] for row in rows])
        require(plans[0] == plans[1] and len({sha(json.dumps(plan,
                sort_keys=True).encode()) for plan in plans[0]}) == 100,
                "both lanes did not execute the same 100 distinct plans")

        native = item("native-receipts.json")
        require([(row["lane"], row["kind"], row["state"], row.get("returncode"))
                 for row in native] ==
                [("312", "smoke", "COMPLETED", 0),
                 ("312", "fuzz", "BLOCKED_OR_FAILED", 1),
                 ("314", "smoke", "BLOCKED_OR_FAILED", 1)],
                "original partial/blocked outcomes erased")
        partial = [parse(line) for line in archive.read(
            "native-fuzz-312/cases.jsonl").splitlines()]
        require(len(partial) == 52 and [row["case"] for row in partial] ==
                list(range(52)) and
                sha(archive.read("native-fuzz-312/case.sqlite")) ==
                "5387277dea4c0f0643437279950a4ae0aad169f4636cf524f44eb6f8e273a55f" and
                sha(archive.read("native-fuzz-312/failing-manifest.json")) ==
                "c18844e3137d9f0c709ebef55f13688666e2b5099540d6c09ad472984da91f46",
                "historical defect input or partial prefix differs")

        replay = "replay-620dcd6/"
        context = item(replay + "context.json")
        proof = item(replay + "verification.json")
        require(context["commit"] == proof["actual_execution_commit"] == FIXED and
                context["source_unchanged"] is True and
                context["input_unchanged"] is True and
                context["policy_version"] == proof["policy_version"] == 2 and
                context["314_fuzz"] == "BLOCKED_NOT_RETRIED" and
                proof["actual_cases_completed"] == 500 and
                proof["parent_observed_exit"] == 0,
                "corrected replay context changed")
        before = item(replay + "source-before.json")
        require(before == item(replay + "source-after.json") and len(before) >= 100,
                "corrected replay source changed")
        for name, digest in before.items():
            require(sha(git_object(FIXED, name)) == digest,
                    "corrected source differs from Git pin")
        for name in ("seed.sqlite", "manifest.json", "export.json",
                     "native_fuzz_worker.py"):
            require(archive.read(replay + "inputs/" + name) ==
                    archive.read("fuzz-inputs/" + name),
                    "historical fuzz input changed")
        start = item(replay + "startup.json")
        require(start["backend"] == "macos-seatbelt" and len(start["checks"]) == 8 and
                all(check["passed"] is True for check in start["checks"]),
                "corrected replay startup")
        runs = item(replay + "receipts.json")
        require(len(runs) == 2 and [row["kind"] for row in runs] ==
                ["original-case-52", "same-500-cases"] and
                all(row["returncode"] == 0 and row["stderr"] == "" and
                    row["argv"][1:4] == ["-I", "-S", "-B"] for row in runs),
                "corrected sandbox children")
        fixed = parse(runs[0]["stdout"].encode())
        require(fixed["state"] == "CONTROLLED_REJECTION" and
                fixed["exception"] == "AuditRejected" and
                fixed["message"] == "SQLite text is not valid UTF-8",
                "old defect was not controlled")
        final = item(replay + "same-500-cases/summary.json")
        rows = [parse(line) for line in archive.read(
            replay + "same-500-cases/cases.jsonl").splitlines()]
        require(len(rows) == 500 and [row["case"] for row in rows] ==
                list(range(500)) and rows[:52] == partial and
                final["actual_completed_cases"] == 500 and
                final["accepted_api_calls"] == 160 and
                final["controlled_rejections"] ==
                {"AuditRejected": 437, "OutsideAuditProfile": 3} and
                final["fd_initial"] == final["fd_final"] ==
                final["fd_max_after_case"] == 3 and
                final["producer_execution_evidence"] == "UNVERIFIED" and
                final["model_invocations"] == final["real_spend"] == 0,
                "corrected 500-case result differs")
    return {"state": "VERIFIED_SAME_TEAM", "property_examples_per_lane": 100,
            "original_native_cases_completed": 52,
            "corrected_native_cases_completed": 500,
            "original_python314": "BLOCKED", "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
