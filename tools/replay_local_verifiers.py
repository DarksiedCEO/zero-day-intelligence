"""Replay retained workflow verifiers and one fresh synthetic negative mission.

This is a same-team local check while hosted CI is unavailable. It never
dispatches an AEGIS reviewer or issues a certification verdict.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from verify_laboratory import check_installed  # noqa: E402 -- shared wheel identity gate

from zero_day.ledger import Ledger, Stage  # noqa: E402 -- checked installed/source identity

WORKFLOW = ".github/workflows/laboratory.yml"
VERIFIER = re.compile(
    r"^\s*- run: uv run --frozen --no-editable python "
    r"(assurance/[A-Za-z0-9_-]+/(?:verify|negative)\.py)$", re.M,
)
MAX_VERIFIERS = 128
MAX_OUTPUT_BYTES = 1_048_576


class ReplayDenied(ValueError):
    """Source, path, subprocess or result does not support local replay success."""


def _git(*args: str) -> bytes:
    return subprocess.run(  # noqa: S603 -- fixed local Git arguments
        ["/usr/bin/git", "--no-optional-locks", *args], cwd=ROOT,
        capture_output=True, check=True, timeout=10,
    ).stdout


def _source() -> tuple[str, str, list[str]]:
    if Path.cwd().resolve() != ROOT:
        raise ReplayDenied("run from the checkout root")
    if _git("status", "--porcelain", "--untracked-files=no").strip():
        raise ReplayDenied("clean tracked checkout required")
    commit, tree = _git("rev-parse", "HEAD", "HEAD^{tree}").decode().splitlines()
    pinned = _git("show", f"{commit}:{WORKFLOW}")
    if (ROOT / WORKFLOW).read_bytes() != pinned:
        raise ReplayDenied("working workflow differs from pinned Git")
    paths = VERIFIER.findall(pinned.decode("utf-8"))
    if not 1 <= len(paths) <= MAX_VERIFIERS or len(paths) != len(set(paths)):
        raise ReplayDenied("invalid retained verifier inventory")
    for name in paths:
        path = ROOT / name
        if path.resolve() != path or not path.is_file() or path.stat().st_size > MAX_OUTPUT_BYTES:
            raise ReplayDenied("unsafe or oversized verifier path")
        if path.read_bytes() != _git("show", f"{commit}:{name}"):
            raise ReplayDenied("verifier differs from pinned Git")
    return commit, tree, paths


def _output(path: Path) -> Path:
    if not path.is_absolute() or not path.is_relative_to(ROOT / "artifacts"):
        raise ReplayDenied("fresh absolute output under this checkout's artifacts required")
    if path.exists() or path.is_symlink() or path.parent.resolve() != path.parent:
        raise ReplayDenied("fresh canonical output directory required")
    path.mkdir(mode=0o700, parents=False, exist_ok=False)
    return path


def _installed(python: Path) -> dict[str, Any]:
    """Require the owned installed wheel to match every current runtime source file."""
    return check_installed(
        python,
        {"PATH": os.defpath, "LANG": "C.UTF-8", "PYTHONNOUSERSITE": "1",
         "PYTHONDONTWRITEBYTECODE": "1"},
        time.monotonic() + 15,
    )


def _negative_history(database: Path) -> dict[str, Any]:
    """Reopen the fresh ledger and validate its complete negative transition chain."""
    if (database.is_symlink() or not database.is_file()
            or database.resolve() != database or database.stat().st_size > 16_000_000):
        raise ReplayDenied("fresh regular negative ledger required")
    events = Ledger(database).history("laboratory", "synthetic-negative")
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
        missions = db.execute("SELECT count(*) FROM missions").fetchone()
        pending = db.execute("SELECT count(*) FROM pending").fetchone()
    if missions != (1,) or pending != (0,):
        raise ReplayDenied("negative ledger has unexpected mission or pending work")
    expected = [Stage.STARTED, Stage.SCOUTED, Stage.SYNTHESIZED,
                Stage.EXPERIMENTED, Stage.CHALLENGED, Stage.ARBITRATED,
                Stage.NO_DISCOVERY]
    arbitrated = json.loads(events[-2].payload_json) if len(events) >= 2 else None
    if ([event.stage for event in events] != expected
            or [event.sequence for event in events] != list(range(1, 8))
            or arbitrated != {"outcome": "NO_DISCOVERY",
                              "reason": "No candidate improves on the named baseline.",
                              "selected": None}
            or json.loads(events[-1].payload_json) != {"certification": "HELD"}):
        raise ReplayDenied("negative ledger history differs from terminal packet")
    raw = database.read_bytes()
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            "events": len(events), "last_sha256": events[-1].sha256,
            "stages": [event.stage.value for event in events],
            "arbitrated": arbitrated}


def _run(argv: list[str], timeout: int) -> dict[str, Any]:
    started = datetime.now(UTC).isoformat()
    begin = time.monotonic()
    try:
        child = subprocess.run(  # noqa: S603 -- fixed pinned scripts, no shell
            argv, cwd=ROOT, capture_output=True, timeout=timeout, check=False,
            env={"PATH": os.defpath, "LANG": "C.UTF-8", "PYTHONNOUSERSITE": "1",
                 "PYTHONDONTWRITEBYTECODE": "1"},
        )
    except subprocess.TimeoutExpired as exc:
        return {"argv": argv, "started_utc": started, "elapsed_seconds": time.monotonic()-begin,
                "returncode": None, "timed_out": True,
                "stdout_sha256": hashlib.sha256(exc.stdout or b"").hexdigest(),
                "stderr_sha256": hashlib.sha256(exc.stderr or b"").hexdigest()}
    return {"argv": argv, "started_utc": started, "elapsed_seconds": time.monotonic()-begin,
            "returncode": child.returncode, "timed_out": False,
            "stdout_bytes": len(child.stdout), "stderr_bytes": len(child.stderr),
            "stdout_sha256": hashlib.sha256(child.stdout).hexdigest(),
            "stderr_sha256": hashlib.sha256(child.stderr).hexdigest(),
            "output_within_limit": max(len(child.stdout), len(child.stderr)) <= MAX_OUTPUT_BYTES,
            "stdout": child.stdout.decode("utf-8", errors="replace")[:2048],
            "stderr": child.stderr.decode("utf-8", errors="replace")[:2048]}


def replay(output: Path, *, python: Path) -> dict[str, Any]:
    commit, tree, paths = _source()
    executable = python.resolve()
    if python not in (ROOT / ".venv/bin/python", ROOT / ".venv314/bin/python"):
        raise ReplayDenied("owned Python 3.12 or 3.14 environment required")
    if not executable.is_file():
        raise ReplayDenied("selected interpreter unavailable")
    selected = str(python)
    output = _output(output)
    record: dict[str, Any] = {
        "format_version": 1, "state": "FAILED", "source_commit": commit,
        "source_tree": tree, "python": selected,
        "python_resolved": str(executable), "expected_verifiers": len(paths),
        "checks": [], "negative": None, "negative_packet_sha256": None,
        "negative_ledger": None, "installed": None,
        "certification": "HELD",
    }
    try:
        record["installed"] = _installed(python)
        for path in paths:
            item = _run([selected, path], 45)
            item["path"] = path
            record["checks"].append(item)
            if item["returncode"] != 0 or item.get("output_within_limit") is not True:
                raise ReplayDenied("retained verifier did not complete cleanly")
        negative = _run([
            selected, "-m", "zero_day", "--fixture", "negative",
            "--database", str(output / "negative.sqlite"),
            "--output", str(output / "negative.json"),
        ], 30)
        record["negative"] = negative
        if negative["returncode"] != 0 or negative.get("output_within_limit") is not True:
            raise ReplayDenied("fresh synthetic negative mission did not complete")
        packet_bytes = (output / "negative.json").read_bytes()
        packet = json.loads(packet_bytes)
        if not (packet.get("mission_id") == "synthetic-negative"
                and packet.get("tenant_id") == "laboratory"
                and packet.get("outcome") == "NO_DISCOVERY"
                and packet.get("reason") == "No candidate improves on the named baseline."
                and packet.get("certification") == "HELD"
                and packet.get("qualification") == "UNQUALIFIED_LABORATORY"
                and packet.get("synthetic") is True
                and packet.get("stage_history") == [
                    "STARTED", "SCOUTED", "SYNTHESIZED", "EXPERIMENTED",
                    "CHALLENGED", "ARBITRATED", "NO_DISCOVERY",
                ]):
            raise ReplayDenied("negative mission disposition differs")
        ledger = _negative_history(output / "negative.sqlite")
        if (ledger["stages"] != packet["stage_history"]
                or ledger["arbitrated"]["reason"] != packet["reason"]):
            raise ReplayDenied("negative packet differs from persisted mission decision")
        record["negative_packet_sha256"] = hashlib.sha256(packet_bytes).hexdigest()
        record["negative_ledger"] = ledger
        if _source() != (commit, tree, paths):
            raise ReplayDenied("source changed during local replay")
        record["state"] = "PASS_BUILDER_ONLY"
    except BaseException as exc:
        record["error_type"] = type(exc).__name__
        record["error"] = str(exc)[:1024]
        raise
    finally:
        (output / "summary.json").write_text(json.dumps(record, sort_keys=True, indent=2) + "\n")
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--interpreter", choices=(".venv", ".venv314"), default=".venv")
    args = parser.parse_args(argv)
    try:
        result = replay(args.output, python=ROOT / args.interpreter / "bin/python")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(json.dumps({"state": "FAILED", "error_type": type(exc).__name__}), file=sys.stderr)
        return 1
    print(json.dumps({"state": result["state"], "verifiers": len(result["checks"]),
                      "source_commit": result["source_commit"], "certification": "HELD"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
