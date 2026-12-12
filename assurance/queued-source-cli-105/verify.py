"""Verify retained, unsigned queued synthetic laboratory receipts locally."""

import hashlib
import json
import os
import stat
import subprocess
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMMIT = "105f29a7d6dbce29517a82cc35056afb75e84229"
EXPECTED = {f"{abi}/{name}" for abi in ("312", "314") for name in (
    "summary.json", "cycles.jsonl", "heartbeat.json", "server/lifecycle.json"
)}


@lru_cache(maxsize=1)
def source_paths() -> tuple[str, ...]:
    result = subprocess.run(  # noqa: S603 -- fixed local Git with pinned commit
        ["/usr/bin/git", "ls-tree", "-r", "--name-only", COMMIT,
         "tools", "src/zero_day"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    paths = [line for line in result.stdout.splitlines() if line.endswith(".py")]
    if (len(paths) != 53 or len(paths) != len(set(paths))
            or any(not path.startswith(("tools/", "src/zero_day/"))
                   or ".." in Path(path).parts for path in paths)):
        raise ValueError("pinned Python source inventory differs")
    return tuple(paths)


def verify_source_file(path: str, candidate: Path | None = None) -> None:
    if path not in source_paths():
        raise ValueError("source path outside pinned inventory")
    expected = subprocess.run(  # noqa: S603 -- fixed local Git with inventory path
        ["/usr/bin/git", "show", f"{COMMIT}:{path}"], cwd=ROOT,
        capture_output=True, check=True,
    ).stdout
    actual = (candidate if candidate is not None else ROOT / path).read_bytes()
    if hashlib.sha256(actual).digest() != hashlib.sha256(expected).digest():
        raise ValueError("local auditor or dependency differs from producer pin")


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
    if commit != COMMIT or actual_tree != tree or set(manifest["files"]) != EXPECTED:
        raise ValueError("pin or inventory differs")
    for path in source_paths():
        verify_source_file(path)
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
