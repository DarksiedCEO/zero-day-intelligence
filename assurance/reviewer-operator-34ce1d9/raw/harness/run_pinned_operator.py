"""Fresh local branch clone, regular wheels and four native operator invocations."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

root = Path.cwd()
out = root / "artifacts/reviewer-operator-native-34ce1d9"
out.mkdir(exist_ok=False)
clone = out / "checkout"
pin = "34ce1d96016ce73f33783cefedbaf7a28ebf5144"
records = []


def command(name, argv, cwd, extra_env=None, timeout=180):
    env = dict(os.environ)
    if extra_env:
        env.update(extra_env)
    start = datetime.datetime.now(datetime.timezone.utc).isoformat()
    result = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, timeout=timeout)
    (out / (name + ".stdout")).write_bytes(result.stdout)
    (out / (name + ".stderr")).write_bytes(result.stderr)
    record = {"name": name, "argv": argv, "cwd": str(cwd), "started_utc": start,
              "finished_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "exit_code": result.returncode, "extra_environment": extra_env or {}}
    records.append(record)
    (out / "commands.json").write_text(json.dumps(records, indent=2) + "\n")
    print(name, result.returncode, flush=True)
    if result.returncode:
        raise RuntimeError("actual command failed: " + name)
    return result.stdout


command("clone", ["/usr/bin/git", "clone", "--local", "--no-hardlinks", "--branch",
                  "codex/genesis-implementation", "--single-branch", str(root), str(clone)], root)
identity = command("identity-before", ["/usr/bin/git", "rev-parse", "HEAD", "HEAD^{tree}"], clone)
if identity.decode().splitlines() != [pin, "3660734dafca7b3d873bdacedee78c7390164cc3"]:
    raise ValueError("execution clone pin differs")
(clone / "artifacts").mkdir(exist_ok=True)
for lane in (".venv", ".venv314"):
    command("install-" + lane[1:], ["/opt/homebrew/bin/uv", "sync", "--offline", "--frozen",
                                   "--no-editable", "--python", str(root / lane / "bin/python")],
            clone, {"UV_PROJECT_ENVIRONMENT": lane}, timeout=300)
    for fixture in ("public-a", "public-b"):
        target = clone / "artifacts" / (lane[1:] + "-" + fixture)
        command(lane[1:] + "-" + fixture,
                [str(clone / lane / "bin/python"), "-I", "-B",
                 "tools/run_reviewer_capsule.py", "--aegis-source",
                 str(root.parent / "aegis-assurance-source"), "--fixture", fixture,
                 "--output", str(target)], clone, timeout=180)
        terminal = json.loads((target / "operator.json").read_bytes())
        inner = json.loads((target / "receipt.json").read_bytes())
        if not (terminal["source_binding"]["source"]["commit"] == pin
                and terminal["receipt_sha256"] == hashlib.sha256(
                    (target / "receipt.json").read_bytes()).hexdigest()
                and terminal["operator_completed"] is True
                and terminal["model_invocations"] == 0
                and terminal["qualification"] == "HELD"
                and inner["task_run_calls"] == 1
                and len(inner["startup"]["checks"]) == 8
                and all(v is True for v in inner["scope_control"]["checks"].values())):
            raise ValueError("operator observation does not match expected transport")
if command("identity-after", ["/usr/bin/git", "rev-parse", "HEAD", "HEAD^{tree}"], clone) != identity:
    raise ValueError("clone identity changed")
if command("clean-after", ["/usr/bin/git", "status", "--porcelain"], clone).strip():
    raise ValueError("execution clone dirty")
(out / "summary.json").write_text(json.dumps({
    "commit": pin, "tree": "3660734dafca7b3d873bdacedee78c7390164cc3",
    "four_native_operator_invocations_completed": True,
    "actual_model_invocations": 0, "qualification": "HELD",
    "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
}, indent=2) + "\n")
