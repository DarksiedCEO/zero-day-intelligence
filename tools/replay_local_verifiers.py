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
import selectors
import signal
import sqlite3
import stat
import subprocess
import sys
import tempfile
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
NEGATIVE_MISSION_TIMEOUT_SECONDS = 60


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


def _read_child_file(directory: int, name: str, limit: int, label: str) -> bytes:
    """Read a child file by its anchored directory, with bounded stable identity."""
    try:
        descriptor = os.open(
            name, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK,
            dir_fd=directory,
        )
    except OSError as exc:
        raise ReplayDenied(f"fresh regular {label} required") from exc
    with os.fdopen(descriptor, "rb") as reader:
        before = os.fstat(reader.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            raise ReplayDenied(f"fresh regular {label} required")
        if not 1 <= before.st_size <= limit:
            raise ReplayDenied(f"bounded {label} required")
        body = reader.read(limit + 1)
        after = os.fstat(reader.fileno())
        before_identity = (before.st_dev, before.st_ino, before.st_size,
                           before.st_mtime_ns, before.st_ctime_ns)
        after_identity = (after.st_dev, after.st_ino, after.st_size,
                          after.st_mtime_ns, after.st_ctime_ns)
        if len(body) != before.st_size or after_identity != before_identity:
            raise ReplayDenied(f"{label} changed during read")
        return body


def _negative_history(directory: int) -> dict[str, Any]:
    """Validate one anchored ledger snapshot and its negative transition chain."""
    raw = _read_child_file(directory, "negative.sqlite", 16_000_000, "negative ledger")
    with tempfile.TemporaryDirectory(prefix="replay-ledger-") as temporary:
        database = Path(temporary) / "negative.sqlite"
        database.write_bytes(raw)
        database.chmod(0o600)
        events = Ledger(database).history("laboratory", "synthetic-negative")
    with sqlite3.connect(":memory:") as db:
        db.deserialize(raw)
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
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            "events": len(events), "last_sha256": events[-1].sha256,
            "stages": [event.stage.value for event in events],
            "arbitrated": arbitrated}


def _packet_bytes(directory: int) -> bytes:
    """Read only one bounded, newly created regular child packet."""
    return _read_child_file(directory, "negative.json", MAX_OUTPUT_BYTES, "negative packet")


def _output_unchanged(path: Path, directory: int) -> None:
    try:
        current = path.lstat()
    except OSError as exc:
        raise ReplayDenied("output directory changed during replay") from exc
    original = os.fstat(directory)
    if (not stat.S_ISDIR(current.st_mode)
            or (current.st_dev, current.st_ino) != (original.st_dev, original.st_ino)):
        raise ReplayDenied("output directory changed during replay")


def _write_summary(directory: int, record: dict[str, Any]) -> None:
    payload = (json.dumps(record, sort_keys=True, indent=2) + "\n").encode()
    descriptor = os.open(
        "summary.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC | os.O_NOFOLLOW,
        0o600, dir_fd=directory,
    )
    with os.fdopen(descriptor, "wb") as writer:
        writer.write(payload)
        writer.flush()
        os.fsync(writer.fileno())


def _kill_process_group(child: subprocess.Popen[bytes]) -> None:
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except PermissionError:
        # The session leader may exit between a pipe read and killpg; on
        # macOS its former group ID can then belong to another process.
        # A live child must still make the replay fail closed.
        if child.poll() is None:
            raise


def _run(argv: list[str], timeout: int) -> dict[str, Any]:
    started = datetime.now(UTC).isoformat()
    begin = time.monotonic()
    child = subprocess.Popen(  # noqa: S603 -- fixed pinned scripts, no shell
        argv, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        start_new_session=True,
        env={"PATH": os.defpath, "LANG": "C.UTF-8", "PYTHONNOUSERSITE": "1",
             "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert child.stdout is not None and child.stderr is not None
    captured = {"stdout": bytearray(), "stderr": bytearray()}
    timed_out = False
    exceeded = False
    try:
        with selectors.DefaultSelector() as selected:
            selected.register(child.stdout, selectors.EVENT_READ, "stdout")
            selected.register(child.stderr, selectors.EVENT_READ, "stderr")
            while selected.get_map():
                remaining = begin + timeout - time.monotonic()
                if remaining <= 0:
                    timed_out = True
                    break
                for key, _ in selected.select(remaining):
                    chunk = os.read(key.fd, 65_536)
                    if not chunk:
                        selected.unregister(key.fileobj)
                        continue
                    buffer = captured[key.data]
                    if len(buffer) + len(chunk) > MAX_OUTPUT_BYTES:
                        buffer.extend(chunk[:max(0, MAX_OUTPUT_BYTES - len(buffer))])
                        exceeded = True
                        break
                    buffer.extend(chunk)
                if exceeded:
                    break
        if timed_out or exceeded:
            _kill_process_group(child)
        child.wait(timeout=5)
    finally:
        try:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)
        finally:
            child.stdout.close()
            child.stderr.close()
    stdout = bytes(captured["stdout"])
    stderr = bytes(captured["stderr"])
    return {"argv": argv, "started_utc": started, "elapsed_seconds": time.monotonic()-begin,
            "returncode": child.returncode if not (timed_out or exceeded) else None,
            "timed_out": timed_out,
            "stdout_bytes": len(stdout), "stderr_bytes": len(stderr),
            "stdout_sha256": hashlib.sha256(stdout).hexdigest(),
            "stderr_sha256": hashlib.sha256(stderr).hexdigest(),
            "output_within_limit": not (timed_out or exceeded),
            "output_truncated": exceeded,
            "stdout": stdout.decode("utf-8", errors="replace")[:2048],
            "stderr": stderr.decode("utf-8", errors="replace")[:2048]}


def replay(output: Path, *, python: Path) -> dict[str, Any]:
    commit, tree, paths = _source()
    executable = python.resolve()
    if python not in (ROOT / ".venv/bin/python", ROOT / ".venv314/bin/python"):
        raise ReplayDenied("owned Python 3.12 or 3.14 environment required")
    if not executable.is_file():
        raise ReplayDenied("selected interpreter unavailable")
    selected = str(python)
    output = _output(output)
    directory = os.open(output, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW)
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
        ], NEGATIVE_MISSION_TIMEOUT_SECONDS)
        record["negative"] = negative
        if negative["returncode"] != 0 or negative.get("output_within_limit") is not True:
            raise ReplayDenied("fresh synthetic negative mission did not complete")
        packet_bytes = _packet_bytes(directory)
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
        ledger = _negative_history(directory)
        if (ledger["stages"] != packet["stage_history"]
                or ledger["arbitrated"]["reason"] != packet["reason"]):
            raise ReplayDenied("negative packet differs from persisted mission decision")
        record["negative_packet_sha256"] = hashlib.sha256(packet_bytes).hexdigest()
        record["negative_ledger"] = ledger
        if _source() != (commit, tree, paths):
            raise ReplayDenied("source changed during local replay")
        _output_unchanged(output, directory)
        record["state"] = "PASS_BUILDER_ONLY"
    except BaseException as exc:
        record["error_type"] = type(exc).__name__
        record["error"] = str(exc)[:1024]
        raise
    finally:
        try:
            _write_summary(directory, record)
        finally:
            os.close(directory)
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
