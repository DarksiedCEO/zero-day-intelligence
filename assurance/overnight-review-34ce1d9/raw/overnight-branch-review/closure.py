"""Record the bounded review after remediation; execute no native capsule or provider."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import subprocess
import sys

here = Path(__file__).resolve().parent
root = here.parents[1]
sources = ["tools/mission_budget_lab.py", "tests/test_mission_budget_lab.py",
           "docs/REVIEWER_CAPSULE.md", "tools/reviewer_capsule.py",
           "assurance/reviewer-transport-fede3ad/checks.py",
           "assurance/reviewer-capsule-08b64bb/verify.py",
           "assurance/dependency-candidates-2026-11-30/verify_inventory.py"]

def hashes():
    return {p: hashlib.sha256((root/p).read_bytes()).hexdigest() for p in sources}

def main():
    before = hashes()
    commands = []
    def run(argv, expected):
        r = subprocess.run(argv, cwd=root, capture_output=True, text=True, timeout=30)
        commands.append({"argv": [str(a) for a in argv], "expected": expected,
                         "status": r.returncode, "stdout": r.stdout, "stderr": r.stderr})
        return r
    lane = sys.argv[1]
    exe = root/lane/"bin/python"
    tag = "312" if lane == ".venv" else "314"
    r = run([exe, "-I", "-B", here/"local_clock_observer.py"], 0)
    original = json.loads(r.stdout)
    r = run([exe, "-I", "-B", here/"reservation_io.py"], 0)
    reservation = json.loads(r.stdout)
    base = str(here / ("closure-pytest-" + tag))
    run([exe, "-I", "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-W", "error",
         "--basetemp="+base,
         "tests/test_mission_budget_lab.py::test_clock_can_observe_public_counter_without_deadlocking_claim",
         "tests/test_mission_budget_lab.py::test_confirmation_accepts_newer_decisions_without_dispatching_a_closed_claim",
         "tests/test_mission_budget_lab.py::test_claim_commit_confirmed_after_grant_expiry_cannot_simulate"], 0)
    for script in sources[-3:]:
        for flags in ([], ["-O"], ["-OO"]):
            run([exe, "-I", "-B", *flags, root/script], int(bool(flags)))
    after = hashes()
    expected = (before == after and original["claim_returned_within_one_second"]
                and not original["suspended_call_chain"] and reservation["failed_stage"]=="reservation"
                and not reservation["receipt_present"] and reservation["reservation_final_bytes"] == "{"
                and all(x["expected"]==x["status"] for x in commands)
                and all("Optimized Python removes required checks" in x["stderr"] and not x["stdout"]
                        for x in commands if x["expected"] == 1))
    result = {"finished_utc": datetime.now(timezone.utc).isoformat(), "lane": tag,
              "before": before, "after": after, "expected_observed": expected, "commands": commands}
    (here/("closure-" + tag + ".json")).write_text(json.dumps(result, indent=2)+"\n")
    print(tag, expected, [x["status"] for x in commands])
    if not expected:
        raise SystemExit(1)

if __name__ == "__main__":
    main()
