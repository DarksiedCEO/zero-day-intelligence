"""Operator-owned negative control; restore the sole test wheel file on every exit."""
import hashlib
import json
import os
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SUBJECT = ROOT / "artifacts/verification-ea7afb7-execution"
OUTPUT = ROOT / "artifacts/stale-wheel-supervisor-probe"
OUTPUT.mkdir(mode=0o700, exist_ok=False)
python = SUBJECT / ".venv314/bin/python"
package = Path(subprocess.check_output(
    [str(python), "-I", "-c", "import zero_day; from pathlib import Path; print(Path(zero_day.__file__).resolve().parent)"],
    cwd=SUBJECT, text=True,
).strip())
target = package / "source_controller.py"
if not package.is_relative_to(SUBJECT / ".venv314") or target.stat().st_nlink != 1:
    raise SystemExit("test wheel route or ownership mismatch")
def hashes():
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(package.glob("*.py"))}
before = hashes()
original = target.read_bytes()
old_revision = "1849bb9c24e085515f751890e99f9bb49d244dfb"
old = subprocess.check_output(["/usr/bin/git", "show", old_revision + ":src/zero_day/source_controller.py"], cwd=SUBJECT)
if original == old:
    raise SystemExit("negative control requires distinct known historical bytes")
report = {
    "subject_commit": subprocess.check_output(["/usr/bin/git", "rev-parse", "HEAD"], cwd=SUBJECT, text=True).strip(),
    "subject_tree": subprocess.check_output(["/usr/bin/git", "rev-parse", "HEAD^{tree}"], cwd=SUBJECT, text=True).strip(),
    "old_module_revision": old_revision,
    "original_sha256": hashlib.sha256(original).hexdigest(),
    "planted_sha256": hashlib.sha256(old).hexdigest(),
    "installed_before": before,
    "control_state": "FAILED",
}
argv = [str(python), "-I", "tools/verify_laboratory.py", "--profile", "unit", "--interpreter", ".venv314", "--timeout-seconds", "5", "--output", str(SUBJECT / "artifacts/stale-wheel-78004-negative")]
report["argv"] = argv
report["started_at"] = datetime.now(UTC).isoformat()
start = time.monotonic()
try:
    target.write_bytes(old)
    with (OUTPUT / "stdout.log").open("xb") as out, (OUTPUT / "stderr.log").open("xb") as err:
        result = subprocess.run(argv, cwd=SUBJECT, env={"PATH": os.defpath}, stdout=out, stderr=err, timeout=90)
    report["actual_returncode"] = result.returncode
    summary_path = SUBJECT / "artifacts/stale-wheel-78004-negative/summary.json"
    raw = summary_path.read_bytes()
    (OUTPUT / "supervisor-summary.json").write_bytes(raw)
    summary = json.loads(raw)
    if not (result.returncode == 1 and summary["state"] == "FAILED"
            and "installed runtime does not match pinned source" in summary.get("error", "")
            and "argv" not in summary and "child" not in summary):
        raise RuntimeError("stale wheel was not refused before pytest admission")
    report["control_state"] = "STALENESS_DETECTED_BEFORE_PYTEST"
finally:
    target.write_bytes(original)
    report["installed_after"] = hashes()
    report["restored_all_runtime_bytes"] = report["installed_after"] == before
    report["finished_at"] = datetime.now(UTC).isoformat()
    report["elapsed_through_wait_seconds"] = time.monotonic() - start
    report["limitations"] = "Builder negative control only; no test child or database expected. No independent attestation."
    (OUTPUT / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    if not report["restored_all_runtime_bytes"]:
        raise RuntimeError("test environment restoration failed")
print(report["control_state"])
