"""Validate retained bytes, local Git identities and observed review outcomes."""
import hashlib
import json
import os
import stat
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
BRANCH = RAW / "overnight-branch-review"
OPT = RAW / "proof-optimization-fix"
CHECKPOINT = RAW / "budget-packet-checkpoint-fix"
ORIGINAL = "34ce1d96016ce73f33783cefedbaf7a28ebf5144"
FIXED = "2cf726f16d3fdfd261cf382f48f720b6496fb1a2"
LATER = "7624c06915ab72bf7e0cfc8e0245a75d749dfff2"
TREES = {
    ORIGINAL: "3660734dafca7b3d873bdacedee78c7390164cc3",
    FIXED: "23e149c6854f37ab9f0bb75ee88e0ed0fb2cca6f",
    LATER: "564678190824904cc4a0ef9f1cf8ec2b0b9e177c",
}
BUDGET = "tools/mission_budget_lab.py"
BUDGET_TEST = "tests/test_mission_budget_lab.py"
CHECKERS = (
    "assurance/reviewer-transport-fede3ad/checks.py",
    "assurance/reviewer-capsule-08b64bb/verify.py",
    "assurance/dependency-candidates-2026-11-30/verify_inventory.py",
)
BUDGET_CHECK = "assurance/mission-budget-403a149/checks.py"
ORIGINS_SHA = "e7a90a7d6b81d3675584b62e894c97bf22d424b637daf2f28b2d777892f374cd"
ORIGINAL_INVENTORY_SHA = "5b069b047e780feab3a06c6f3f913e30a5e955d8d7b604945cbdd78bbe8b1665"


def require(condition, description):
    if not condition:
        raise ValueError(description)


def read(path):
    return json.loads(path.read_bytes())


def metadata(body):
    return {"bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}


def inventory():
    result = {}
    root_inventory = HERE / "inventory.json"
    for path in sorted(HERE.rglob("*")):
        mode = path.lstat().st_mode
        if stat.S_ISDIR(mode):
            continue
        require(stat.S_ISREG(mode) and path.stat().st_nlink == 1, f"unexpected file type: {path}")
        if path != root_inventory:
            result[path.relative_to(HERE).as_posix()] = metadata(path.read_bytes())
    declared = read(root_inventory)
    require(declared == {"files": result, "count": len(result),
                         "bytes": sum(row["bytes"] for row in result.values())},
            "packet inventory disagreement")
    return result


def origins_and_omissions(files):
    origin_path = HERE / "raw-origins.json"
    require(metadata(origin_path.read_bytes())["sha256"] == ORIGINS_SHA,
            "mandatory origin index differs")
    origins = read(origin_path)
    require(set(origins) == {name for name in files if name.startswith("raw/")}, "raw inventory")
    for name, row in origins.items():
        require(row == {"origin": "artifacts/" + name.removeprefix("raw/"), **files[name]},
                "retained source measurement: " + name)
    initial_path = BRANCH / "inventory.json"
    require(metadata(initial_path.read_bytes())["sha256"] == ORIGINAL_INVENTORY_SHA,
            "original review inventory")
    original = read(initial_path)
    omissions = read(HERE / "omissions.json")
    retained = {n: m for n, m in original["files"].items() if Path(n).suffix not in (".db", ".sqlite")}
    excluded = {n: m for n, m in original["files"].items() if n not in retained}
    require(omissions["regular_files"] == excluded and omissions["symlinks"] == original["links"],
            "database and literal symlink omissions")
    require(len(excluded) == 18 and len(original["links"]) == 12, "original omission totals")
    for path, item in original["links"].items():
        require(metadata(os.fsencode(item["target"])) == {k: item[k] for k in ("bytes", "sha256")},
                "literal target: " + path)
    for path, item in retained.items():
        require(files["raw/overnight-branch-review/" + path] == item, "original bytes: " + path)


def git(*args):
    return subprocess.check_output(["/usr/bin/git", "--no-replace-objects", *args], cwd=HERE)


def bindings():
    records = read(HERE / "source-bindings.json")
    require(set(records) == set(TREES), "required Git checkpoints")
    sample_names = {BUDGET, BUDGET_TEST, "docs/REVIEWER_CAPSULE.md", "tools/reviewer_capsule.py"}
    required_paths = {
        ORIGINAL: sample_names | {CHECKERS[0]},
        FIXED: {BUDGET, BUDGET_TEST},
        LATER: sample_names | set(CHECKERS) | {BUDGET_CHECK, "assurance/mission-budget-403a149/checkpoint.json",
                                               "assurance/mission-budget-403a149/inventory.json"},
    }
    for commit, tree in TREES.items():
        row = records[commit]
        require(set(row["files"]) == required_paths[commit], "mandatory Git paths")
        require(git("rev-parse", commit+"^{tree}").decode().strip() == row["tree"] == tree,
                "commit tree: " + commit)
        for name, rec in row["files"].items():
            oid = git("rev-parse", commit+":"+name).decode().strip()
            require(rec == {"git_blob": oid, **metadata(git("cat-file", "blob", oid))},
                    "pinned source measurement: " + name)
    return {commit: {n: m["sha256"] for n, m in rec["files"].items()}
            for commit, rec in records.items()}


def optimization():
    commands = read(OPT / "commands.json")
    require(len(commands) == 9, "operator optimization matrix")
    for i, cmd in enumerate(commands):
        checker = CHECKERS[i // 3]
        mode = ("normal", "O", "OO")[i % 3]
        flag = [] if mode == "normal" else ["-" + mode]
        folder = Path(checker).parent.name
        require(cmd["argv"][:-1] == ["python3", "-I", "-B", *flag]
                and cmd["argv"][-1].endswith("/"+checker), "operator command identity")
        require(cmd["exit_code"] == cmd["expected_exit_code"] == int(bool(flag)), "operator exit")
        stdout = (OPT / (folder+"-"+mode+".stdout")).read_bytes()
        stderr = (OPT / (folder+"-"+mode+".stderr")).read_bytes()
        require((not stdout and b"Optimized Python removes required checks" in stderr)
                if flag else (stdout and not stderr), "operator streams")


def check_lane(lane, sources):
    initial = read(BRANCH / ("local_clock_observer-"+lane+".json"))
    reservation = read(BRANCH / ("reservation_io-"+lane+".json"))
    require(initial["claim_returned_within_one_second"] is False
            and initial["observer_calls_completed"] == 26
            and initial["suspended_call_chain"][-1][1] == "synthetic_dispatches",
            "original claim observation")
    require(reservation["reservation_final_bytes"] == "{" and reservation["receipt_present"] is False
            and reservation["failed_stage"] == "reservation", "original reservation failure")
    rec = read(BRANCH / ("closure-"+lane+".json"))
    sample = rec["before"]
    required = {BUDGET,BUDGET_TEST,"docs/REVIEWER_CAPSULE.md","tools/reviewer_capsule.py",*CHECKERS}
    require(set(sample) == required and sample == rec["after"] and rec["expected_observed"] is True,
            "complete stable closure samples")
    require(all(sources[LATER][n] == s for n,s in sample.items()), "later exact Git comparison")
    require(all(sources[FIXED][n] == sample[n] for n in (BUDGET, BUDGET_TEST)), "clock fix comparison")
    cmds = rec["commands"]
    require(len(cmds) == 12 and [c["status"] for c in cmds] == [0,0,0]+[0,1,1]*3,
            "reviewer command exits: "+lane)
    require(all(c["status"] == c["expected"] for c in cmds), "recorded expectations")
    observed = json.loads(cmds[0]["stdout"])
    require(observed["claim_returned_within_one_second"] is True and observed["observer_calls_completed"] == 27
            and observed["suspended_call_chain"] == [], "repaired clock observer")
    require(json.loads(cmds[1]["stdout"]) == reservation, "reservation repeat result")
    require("4 passed" in cmds[2]["stdout"], "focused regression count")
    for i, cmd in enumerate(cmds[3:]):
        checker = CHECKERS[i//3]
        flag = ([], ["-O"], ["-OO"])[i%3]
        require(cmd["argv"][1:-1] == ["-I", "-B", *flag] and cmd["argv"][-1].endswith("/"+checker),
                "reviewer verifier command")
        require((not cmd["stdout"] and "Optimized Python removes required checks" in cmd["stderr"])
                if flag else (cmd["stdout"] and not cmd["stderr"]), "reviewer verifier streams")
    checkpoint = read(BRANCH / ("checkpoint-cpython-"+lane+".json"))
    require(checkpoint["matched_expectation"] is True and checkpoint["before"] == checkpoint["after"],
            "checkpoint stable observations")
    for name,digest in checkpoint["before"].items():
        expected = sources[LATER][name if name.startswith("assurance/") else BUDGET_CHECK]
        require(digest == expected, "checkpoint source comparison")
    denied, accepted = checkpoint["checks"]
    require(denied["status"] == 1 and not denied["stdout"] and "FileNotFoundError" in denied["stderr"]
            and "checkpoint.json" in denied["stderr"].splitlines()[-1], "checkpoint refusal")
    require(accepted["status"] == 0 and accepted["stdout"].startswith("Verified ")
            and not accepted["stderr"], "intact checkpoint")


def junit():
    for name, counts in (("red", (1,1)), ("fixed-venv", (58,0)), ("fixed-venv314", (58,0))):
        path = RAW / "reviewer-transport-work" / ("budget-clock-"+name+".xml")
        suite, = ElementTree.parse(path).iter("testsuite")
        cases = list(suite.iter("testcase"))
        failures = [case for case in cases if case.find("failure") is not None]
        require(tuple(int(suite.attrib[k]) for k in ("tests","failures","errors","skipped")) ==
                (*counts,0,0) and (len(cases),len(failures)) == counts, "JUnit counts: " + name)
        require(any(case.get("name") == "test_clock_can_observe_public_counter_without_deadlocking_claim"
                    for case in cases), "clock regression missing from JUnit")


def verify():
    files = inventory()
    origins_and_omissions(files)
    sources = bindings()
    check_path = OPT / "original" / Path(CHECKERS[0]).parent.name / "checks.py"
    shape = read(BRANCH / "packet_checker_shape-312.json")
    require(sources[ORIGINAL][CHECKERS[0]] == metadata(check_path.read_bytes())["sha256"]
            == shape["source_sha256"], "initial compiled evidence identity")
    require(shape["assert_statement_count"] == 28 and
            [x["assertion_loads"] for x in shape["compiled_checks"]] == [29,0] and
            all(x["summary_present"] for x in shape["compiled_checks"]), "compiler observations")
    require([r["committed_history_after_process_exit"]
             for r in read(BRANCH/"clock-observer-committed-history.json")] ==
            [["configure","reserve","claim"]]*2, "observed committed history on reopen")
    before, after = (read(CHECKPOINT/(phase+".json")) for phase in ("before","after"))
    require(before["exit_code"] == 0 and before["defect_reproduced"] is True
            and before["checkpoint_present"] is False and
            before["checker_sha256"] == metadata((CHECKPOINT/"original-checks.py").read_bytes())["sha256"],
            "initial missing checkpoint observation")
    require(after["exit_code"] == 1 and after["refused_missing_checkpoint"] is True
            and after["checker_sha256"] == sources[LATER][BUDGET_CHECK], "repaired checkpoint identity")
    optimization()
    for lane in ("312","314"):
        check_lane(lane, sources)
    junit()
    return len(files)


if __name__ == "__main__":
    try:
        count = verify()
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError, ElementTree.ParseError) as exc:
        print(f"Verification failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
    print(f"Verified {count} packet payloads, four review closures and three pinned source comparisons.")
