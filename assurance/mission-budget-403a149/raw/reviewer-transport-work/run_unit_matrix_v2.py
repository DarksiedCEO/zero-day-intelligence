"""Observed working-tree matrix; recompute the path set and bind this harness."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys

root = Path.cwd()
out = root / "artifacts/reviewer-transport-work" / sys.argv[1]
out.mkdir(exist_ok=False)
self_path = Path(__file__).resolve()


def hashes():
    paths = {p for folder in ("src", "tools", "tests", "integration")
             for p in (root / folder).rglob("*")
             if p.is_file() and p.suffix in (".py", ".c", ".h")}
    paths |= {root / "pyproject.toml", root / "uv.lock", self_path}
    paths |= set((root / "assurance/reviewer-reference-7085b69").glob("*"))
    if any(p.is_symlink() or not p.is_file() for p in paths):
        raise ValueError("source inventory must contain regular files")
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(paths)}


def commit():
    return subprocess.check_output(
        ["/usr/bin/git", "rev-parse", "HEAD"], cwd=root, text=True, timeout=10,
    ).strip()


before_commit = commit()
before = hashes()
(out / "source-before.json").write_text(json.dumps(before, indent=2) + "\n")
env = {"PATH": os.defpath, "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1",
       "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
       "GENESIS_TEST_SDK": "/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk"}
jobs = []
for lane in (".venv", ".venv314"):
    loc = out / lane.lstrip(".")
    loc.mkdir()
    command = [str(root / lane / "bin/python"), "-I", "-m", "pytest", "-q",
               "-p", "no:cacheprovider", "-W", "error", "--junitxml=" + str(loc / "junit.xml")]
    stdout = (loc / "stdout.log").open("wb")
    stderr = (loc / "stderr.log").open("wb")
    started = datetime.datetime.now(datetime.timezone.utc).isoformat()
    process = subprocess.Popen(command, cwd=root, env=env, stdout=stdout, stderr=stderr,
                               start_new_session=True)
    jobs.append((process, stdout, stderr,
                 {"lane": lane, "command": command, "environment": env, "cwd": str(root),
                  "started_utc": started, "pid": process.pid}))
records = []
for process, stdout, stderr, record in jobs:
    record["timed_out"] = False
    try:
        process.wait(timeout=1800)
    except subprocess.TimeoutExpired:
        record["timed_out"] = True
        os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=10)
    record["exit_code"] = process.returncode
    record["finished_wait_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    stdout.close()
    stderr.close()
    records.append(record)
    print({"lane": record["lane"], "exit_code": record["exit_code"]}, flush=True)
after = hashes()
after_commit = commit()
(out / "source-after.json").write_text(json.dumps(after, indent=2) + "\n")
(out / "commands.json").write_text(json.dumps({
    "source_binding": "UNCHANGED_WORKING_TREE_NOT_PINNED",
    "base_commit_before": before_commit, "base_commit_after": after_commit,
    "commands": records, "source_unchanged": before == after,
    "path_set_recomputed": True, "harness_sha256": before[str(self_path.relative_to(root))],
}, indent=2) + "\n")
raise SystemExit(0 if before == after and before_commit == after_commit
                 and all(r["exit_code"] == 0 and not r["timed_out"] for r in records) else 1)
