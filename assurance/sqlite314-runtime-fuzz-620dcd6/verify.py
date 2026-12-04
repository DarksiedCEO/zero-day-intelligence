"""Statically verify the bounded native profile without opening malformed SQLite."""

import hashlib
import json
import subprocess
import zipfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LIB = "/opt/homebrew/Cellar/sqlite/3.53.0/lib/libsqlite3.3.53.0.dylib"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def parse(data: bytes) -> Any:
    return json.loads(data)


def git_object(commit: str, path: str) -> bytes:
    require(len(commit) == 40 and all(c in "0123456789abcdef" for c in commit) and
            not Path(path).is_absolute() and ".." not in Path(path).parts,
            "invalid Git object reference")
    return subprocess.run(  # noqa: S603 -- fixed git and validated object reference
        ["/usr/bin/git", "show", f"{commit}:{path}"], cwd=ROOT,
        check=True, capture_output=True).stdout


def verify() -> dict[str, object]:
    manifest = parse((HERE / "manifest.json").read_bytes())
    archive_path = HERE / "raw.zip"
    require(archive_path.stat().st_size == manifest["archive_bytes"] <= 4_000_000 and
            sha(archive_path.read_bytes()) == manifest["archive_sha256"], "archive identity")
    files = manifest["files"]
    require(isinstance(files, dict) and 100 <= len(files) <= 150, "file inventory size")
    with zipfile.ZipFile(archive_path) as archive:
        names = [entry.filename for entry in archive.infolist()]
        require(len(names) == len(set(names)) and set(names) == set(files) and
                all(not Path(name).is_absolute() and ".." not in Path(name).parts
                    and not name.endswith("/") for name in names), "archive path inventory")
        for entry in archive.infolist():
            expected = files[entry.filename]
            require(entry.file_size == expected["bytes"] <= 1_500_000 and
                    sha(archive.read(entry)) == expected["sha256"],
                    "archive member identity")

        def item(name: str) -> Any:
            return parse(archive.read(name))

        pin = manifest["canonical_auditor_commit"]
        design = item("design/profile.json")
        original = item("design/inspection-before.json")["files"]
        prior = item("healthy/status.json")
        failed = item("first-attempt/status.json")
        require(prior["state"] == "HEALTHY_SMOKE_COMPLETED" and
                prior["malformed_inputs"] == 0 and prior["original_314"] == "BLOCKED" and
                failed["state"] == "NOT_SUITABLE_HELD" and
                failed["bracketed_launches"] == 0 and
                failed["reason"] == "approved regular runtime identities differ",
                "prior healthy or device-drift attempt changed")
        rebound = item("fuzz/mount-rebind.json")
        baseline = item("fuzz/baseline.json")
        require(rebound["old"] == original and rebound["current"] == baseline["runtime"]
                and set(rebound["differences"]) == set(original) and
                all(set(fields) == {"dev"} and fields["dev"]["old"] !=
                    fields["dev"]["current"] for fields in rebound["differences"].values()),
                "runtime change exceeded the recorded device remap")
        for role, identity in original.items():
            require(all(value == baseline["runtime"][role][key]
                        for key, value in identity.items() if key != "dev"),
                    "runtime bytes or metadata changed")
        require(baseline["runtime"]["library"]["path"] == LIB and
                baseline["runtime"]["library"]["sha256"] ==
                "b4e993433371d8375b3db569a08789cbf2ea9ccc8c5e513d0e01b994fde73a78",
                "single runtime library differs")
        launch = item("fuzz/launch-profile.json")
        require(launch["commit"] == pin and
                launch["source_tree"] ==
                "cc09f71cb9920acdc181f8142e4de968c8d962eb" and
                launch["policy"] == 2 and launch["single_added_runtime_file"] == LIB and
                launch["read_roots"] == [launch["read_roots"][0],
                                          *design["old_native_receipt"]["read_roots"][1:],
                                          LIB] and
                launch["read_roots"][0].endswith(
                    "/artifacts/sqlite314-runtime-closure-fuzz-rebound/inputs"),
                "native scope widened or source pin changed")
        for filename, source in (
            ("audit_mission_budget_lab.py", "tools/audit_mission_budget_lab.py"),
            ("reviewer_transport_scope_probe.py", "tools/reviewer_transport_scope_probe.py"),
        ):
            require(archive.read("fuzz/inputs/" + filename) == git_object(pin, source),
                    "input source differs from pin")
        require(archive.read("fuzz/owner-src/zero_day/isolation.py") ==
                git_object(pin, "src/zero_day/isolation.py"), "canonical runner differs")
        require(baseline["harness_sha256"] == sha(archive.read("fuzz/run_fuzz.py")) and
                baseline["runner_sha256"] ==
                sha(archive.read("fuzz/owner-src/zero_day/isolation.py")) and
                baseline["worker_sha256"] == sha(archive.read("fuzz/inputs/healthy.py")) and
                baseline["scope_driver_sha256"] ==
                sha(archive.read("fuzz/inputs/controls.py")), "execution script binding")
        for name, role in baseline["scopes"].items():
            inventory = item("fuzz/baseline-" + name + ".json")
            raw = json.dumps(inventory, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=True).encode("ascii")
            require(len(inventory) == role["entries"] and sha(raw) == role["sha256"],
                    "runtime scope inventory differs")
        startup = item("fuzz/startup.json")
        require(startup["backend"] == "macos-seatbelt" and len(startup["checks"]) == 8 and
                all(check["passed"] is True for check in startup["checks"]),
                "canonical startup controls")
        startup_names = {check["name"] for check in startup["checks"]}
        require(len(startup_names) == 8 and {"authorized-execution",
                "deny-parent-process-environment", "deny-loopback-network",
                "deny-outside-write"} <= startup_names and
                sum(name.startswith("deny-read:") for name in startup_names) == 4,
                "startup control coverage")
        receipts = [item(f"fuzz/checks/{index:02d}.json") for index in range(1, 13)]
        require(len([name for name in startup_names if name.startswith("deny-read:")]) == 4,
                "protected read checks")
        for index, receipt in enumerate(receipts, 1):
            require(receipt["ordinal"] == index and
                    receipt["before"] == receipt["after"] == baseline and
                    receipt["identity_equal"] is True,
                    "launch bracket differs")
            actual = receipt["actual"]
            if index in (1, 9, 10, 11, 12):
                require(actual["returncode"] == 0 and actual["stderr"] == "",
                        "positive child failed")
            elif index == 2:
                require(actual["name"] == "deny-parent-process-environment" and
                        actual["passed"] is True, "parent environment denial")
            else:
                require(actual["returncode"] != 0 and
                        "PermissionError" in actual["stderr"], "startup denial failed")
        for name, index in (("actual-scope", 8), ("healthy", 9),
                            ("historical-case-52", 10), ("malformed-500", 11)):
            launched = item("fuzz/" + name + "-launch.json")
            require(launched["read_roots"] == launch["read_roots"] and
                    launched["argv"][:4] == [launch["actual_scope_interpreter"],
                                             "-I", "-S", "-B"] and
                    launched["write_root"].endswith("scratch-" +
                                                    ("controls" if name == "actual-scope" else
                                                     "healthy" if name == "healthy" else
                                                     "fixed" if name == "historical-case-52" else
                                                     "fuzz")), "child scope differs")
            require(receipts[index]["name"] == name, "child receipt order differs")
        scope = item("fuzz/actual-scope.json")
        required = {"authorized-public-read", "deny-answer-read", "deny-credential-read",
                    "deny-input-chmod", "deny-input-write", "deny-input-hardlink",
                    "deny-outside-write", "deny-loopback-network",
                    "deny-unlisted-library-sibling-read"}
        require(scope["checks"] == dict.fromkeys(required, True) and
                launch["sibling_parent_readable"] is True,
                "actual scope denials or positive read differ")
        healthy = item("fuzz/healthy.json")
        require(healthy["runtime"] == [3, 14, 4] and healthy["value"] == 42 and
                healthy["sqlite_version"] == "3.53.0" and
                healthy["library_sha256"] == baseline["runtime"]["library"]["sha256"] and
                healthy["auditor_sha256"] == sha(archive.read(
                    "fuzz/inputs/audit_mission_budget_lab.py")) and
                healthy["sqlite_source_id"] == design["source_id_ascii_observed_in_library"],
                "healthy import differs")
        case = item("fuzz/historical-case-52.json")
        require(sha(archive.read("fuzz/inputs/original-case-52.sqlite")) ==
                "5387277dea4c0f0643437279950a4ae0aad169f4636cf524f44eb6f8e273a55f"
                and sha(archive.read("fuzz/inputs/original-case-52.manifest.json")) ==
                "c18844e3137d9f0c709ebef55f13688666e2b5099540d6c09ad472984da91f46"
                and case == {"state": "CONTROLLED_REJECTION", "exception": "AuditRejected",
                             "message": "SQLite text is not valid UTF-8",
                             "qualification": "HELD"} and
                parse(receipts[10]["actual"]["stdout"].encode()) == case,
                "historical malformed input outcome differs")
        fuzz = item("fuzz/malformed-500.json")
        lines = receipts[11]["actual"]["stdout"].splitlines()
        require(len(lines) == 4 and
                [parse(line.encode()).get("stage") for line in lines[:3]] ==
                ["before_auditor_import", "auditor_imported", "healthy_baseline_completed"]
                and parse(lines[3].encode()) == fuzz and
                item("fuzz/scratch-fuzz/summary.json") == fuzz, "fuzz stdout differs")
        cases = archive.read("fuzz/scratch-fuzz/cases.jsonl").splitlines()
        accepted = 0
        rejected: dict[str, int] = {}
        observations = 0
        require(len(cases) == 500, "fuzz case count")
        for index, raw in enumerate(cases):
            row = parse(raw)
            require(row["case"] == index and row["mode"] == index % 5 and
                    row["open_fds_after"] == 3, "fuzz order or file descriptor drift")
            for observation in row["observations"]:
                observations += 1
                if observation["result"] == "ACCEPTED":
                    accepted += 1
                elif observation["result"] == "REJECTED":
                    kind = observation["exception"]
                    rejected[kind] = rejected.get(kind, 0) + 1
                else:
                    raise ValueError("unexpected fuzz observation")
        require(observations == 600 and accepted == fuzz["accepted_api_calls"] == 160 and
                rejected == fuzz["controlled_rejections"] ==
                {"AuditRejected": 437, "OutsideAuditProfile": 3} and
                fuzz["requested_cases"] == fuzz["actual_completed_cases"] == 500 and
                fuzz["fd_initial"] == fuzz["fd_final"] == fuzz["fd_max_after_case"] == 3
                and fuzz["model_invocations"] == fuzz["real_spend"] == 0 and
                fuzz["producer_execution_evidence"] == "UNVERIFIED",
                "fuzz case accounting differs")
        status = item("fuzz/status.json")
        require(status["state"] == "MALFORMED_FUZZ_COMPLETED" and
                status["startup_controls"] == status["actual_scope_denials"] == 8 and
                status["malformed_inputs"] == 500 and status["bracketed_launches"] == 12 and
                status["policy"] == 2 and status["original_314"] == "BLOCKED",
                "terminal profile differs")
    return {"state": "VERIFIED_SAME_TEAM", "policy": 2, "launches": 12,
            "startup_controls": 8, "actual_scope_denials": 8,
            "malformed_cases": 500, "observations": 600,
            "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
