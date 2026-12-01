"""Resume the preserved pinned clone after its recorded offline-cache refusal."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess

root = Path.cwd()
outer = root / "artifacts/reviewer-operator-native-34ce1d9"
out = outer / "locked-dependency-retry"
out.mkdir(exist_ok=False)
clone = outer / "checkout"
pin = "34ce1d96016ce73f33783cefedbaf7a28ebf5144"
tree = "3660734dafca7b3d873bdacedee78c7390164cc3"
records = []


def run(name, argv, extra=None):
    env = dict(os.environ)
    env.update(extra or {})
    start = datetime.datetime.now(datetime.timezone.utc).isoformat()
    p = subprocess.run(argv, cwd=clone, env=env, capture_output=True, timeout=300)
    (out / (name + ".stdout")).write_bytes(p.stdout)
    (out / (name + ".stderr")).write_bytes(p.stderr)
    records.append({"name": name, "argv": argv, "cwd": str(clone), "extra_env": extra or {},
                    "started_utc": start, "exit_code": p.returncode,
                    "finished_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()})
    (out / "commands.json").write_text(json.dumps(records, indent=2) + "\n")
    print(name, p.returncode, flush=True)
    if p.returncode:
        raise RuntimeError("actual command failed: " + name)
    return p.stdout


if run("identity-before", ["/usr/bin/git", "rev-parse", "HEAD", "HEAD^{tree}"]).decode().splitlines() != [pin, tree]:
    raise ValueError("execution source identity differs")
for lane in (".venv", ".venv314"):
    run("install-" + lane[1:], ["/opt/homebrew/bin/uv", "sync", "--frozen", "--no-editable",
                               "--python", str(root / lane / "bin/python")],
        {"UV_PROJECT_ENVIRONMENT": lane})
    for fixture in ("public-a", "public-b"):
        target = clone / "artifacts" / (lane[1:] + "-" + fixture)
        run(lane[1:] + "-" + fixture, [str(clone / lane / "bin/python"), "-I", "-B",
            "tools/run_reviewer_capsule.py", "--aegis-source",
            str(root.parent / "aegis-assurance-source"), "--fixture", fixture,
            "--output", str(target)])
        record = json.loads((target / "operator.json").read_bytes())
        inner = json.loads((target / "receipt.json").read_bytes())
        if not (record["operator_completed"] is True
                and record["source_binding"]["source"]["commit"] == pin
                and record["receipt_sha256"] == hashlib.sha256(
                    (target / "receipt.json").read_bytes()).hexdigest()
                and inner["task_run_calls"] == 1
                and len(inner["startup"]["checks"]) == 8
                and len(inner["scope_control"]["checks"]) == 8
                and all(v is True for v in inner["scope_control"]["checks"].values())
                and record["qualification"] == "HELD"
                and record["model_invocations"] == 0):
            raise ValueError("operator observation failed")
if run("identity-after", ["/usr/bin/git", "rev-parse", "HEAD", "HEAD^{tree}"]).decode().splitlines() != [pin, tree]:
    raise ValueError("execution pin changed")
if run("clean-after", ["/usr/bin/git", "status", "--porcelain"]).strip():
    raise ValueError("execution source changed")
(out / "summary.json").write_text(json.dumps({
    "commit": pin, "tree": tree, "native_invocations": 4,
    "actual_model_calls": 0, "qualification": "HELD",
    "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
}, indent=2) + "\n")
