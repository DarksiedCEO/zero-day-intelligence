"""Verify retained, unsigned queued synthetic laboratory receipts locally."""

import hashlib
import json
import os
import stat
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXPECTED = {f"{abi}/{name}" for abi in ("312", "314") for name in (
    "summary.json", "cycles.jsonl", "heartbeat.json", "server/lifecycle.json"
)}


def verify() -> dict[str, object]:
    manifest = json.loads((HERE / "manifest.json").read_text())
    commit, tree = manifest["commit"], manifest["tree"]
    if not all(len(v) == 40 and all(c in "0123456789abcdef" for c in v)
               for v in (commit, tree)):
        raise ValueError("invalid source pin")
    actual_tree = subprocess.run(  # noqa: S603 -- fixed Git with validated pin
        ["/usr/bin/git", "rev-parse", f"{commit}^{{tree}}"], cwd=ROOT,
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    if actual_tree != tree or set(manifest["files"]) != EXPECTED:
        raise ValueError("pin or inventory differs")
    for name, expected in manifest["files"].items():
        path = HERE / "raw" / name
        mode = os.lstat(path).st_mode
        if not stat.S_ISREG(mode):
            raise ValueError("nonregular receipt")
        data = path.read_bytes()
        if len(data) != expected["bytes"] or hashlib.sha256(data).hexdigest() != expected["sha256"]:
            raise ValueError("raw receipt changed")
    checks = 0
    for interpreter in (".venv", ".venv314"):
        for producer in ("312", "314"):
            result = subprocess.run(  # noqa: S603 -- fixed local tools and validated pin
                [str(ROOT / interpreter / "bin/python"),
                 str(ROOT / "tools/audit_source_laboratory.py"),
                 "--bundle", str(HERE / "raw" / producer),
                 "--expected-commit", commit, "--expected-tree", tree],
                cwd=ROOT, capture_output=True, text=True, timeout=45, check=True,
            )
            report = json.loads(result.stdout)
            if (report["state"] != "CONSISTENT" or report["commit"] != commit
                    or report["tree"] != tree or report["cycles"] != 2
                    or report["resolved_cases"] != 48):
                raise ValueError("queued audit differed")
            checks += 1
    return {"state": "VERIFIED_SAME_TEAM", "commit": commit,
            "cross_interpreter_audits": checks, "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
