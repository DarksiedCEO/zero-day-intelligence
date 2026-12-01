"""Check the repaired verifier on intact and incomplete retained artifacts."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

here = Path(__file__).resolve().parent
root = here.parents[1]
real = root / "assurance/mission-budget-403a149"
missing = root / "artifacts/budget-packet-checkpoint-fix/missing-checkpoint-packet"
paths = [real / "checks.py", missing / "checks.py", real / "checkpoint.json", real / "inventory.json"]

def measurements():
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}

first = measurements()
if not first[str(paths[0].relative_to(root))] == first[str(paths[1].relative_to(root))]:
    raise SystemExit("Checker source differs across controls")
if (missing / "checkpoint.json").exists():
    raise SystemExit("Missing-checkpoint control requires a missing file")
runs = []
for candidate in [missing, real]:
    args = [sys.executable, "-I", "-B", str(candidate / "checks.py")]
    run = subprocess.run(args, cwd=root, text=True, capture_output=True, timeout=45)
    runs.append({"argv": args, "status": run.returncode, "stdout": run.stdout, "stderr": run.stderr})
last = measurements()
failed, passed = runs
observed = (failed["status"] == 1 and not failed["stdout"] and "FileNotFoundError" in failed["stderr"]
            and "checkpoint.json" in failed["stderr"].splitlines()[-1] and
            passed["status"] == 0 and passed["stdout"].startswith("Verified ") and first == last)
result = {"checks": runs, "matched_expectation": observed, "before": first, "after": last}
(here/("checkpoint-" + sys.implementation.cache_tag + ".json")).write_text(json.dumps(result, indent=2)+"\n")
print(sys.implementation.cache_tag, observed, [r["status"] for r in runs], next(iter(first.values())))
if not observed:
    raise SystemExit("Unexpected check result")
