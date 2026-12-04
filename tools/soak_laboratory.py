"""Bounded public-synthetic laboratory soak; no provider calls or certification.

Run only a pinned checkout. The controller is trusted and owns all role objects;
known synthetic outcomes are not hidden holdouts or forecasting-skill evidence.
"""

from __future__ import annotations

import argparse
import ctypes
import errno
import hashlib
import importlib.metadata
import io
import json
import math
import os
import re
import selectors
import signal
import stat
import subprocess
import sys
import time
import traceback
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
# -I runs must use this pinned source tree, never a moving installed wheel.
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from postgres_lab import LIFECYCLE_VERSION, owned_postgres, validate_artifact_root  # noqa: E402

from zero_day.contracts import EvidenceState, Mission, Observation, Outcome  # noqa: E402
from zero_day.controller import laboratory_principals  # noqa: E402
from zero_day.evidence import EvidenceAuthority  # noqa: E402
from zero_day.forecast_book import (  # noqa: E402
    CandidateForecast,
    CaseProbability,
    FrozenForecastBundle,
    OutcomeBundle,
    ResolutionAuthority,
    ResolvedOutcome,
    ScoringAuthority,
    SubmissionAuthority,
    forecast_digest,
)
from zero_day.isolated_synthesis import IsolatedSynthesizer  # noqa: E402
from zero_day.isolation import SandboxRunner  # noqa: E402
from zero_day.job_queue import JobQueue, JobStatus, QueueConflict  # noqa: E402
from zero_day.ledger import BudgetExhausted, Stage, canonical  # noqa: E402
from zero_day.policy import Capability, authorize  # noqa: E402
from zero_day.postgres import PostgresConfig, PostgresLedger  # noqa: E402
from zero_day.postgres_evidence import PostgresEvidenceLedger  # noqa: E402
from zero_day.postgres_forecast_book import PostgresForecastBook  # noqa: E402
from zero_day.primitives import CandidateResult, adversary, arbitrate, scout  # noqa: E402

MAX_OUTPUT_BYTES = 64 * 1024 * 1024
REPORT_RESERVE_BYTES = 2 * 1024 * 1024
MAX_DATABASE_BYTES = 1024 * 1024 * 1024
MAX_HEARTBEAT_BYTES = 4096
HEARTBEAT_METADATA_BYTES = 1024


class SoakFailure(ValueError):
    """An invariant or resource boundary failed; do not retry automatically."""


def require(value: object, message: str) -> None:
    if not value:
        raise SoakFailure(message)


def normalize_deadline(value: datetime) -> datetime:
    try:
        if type(value) is not datetime or value.tzinfo is None or value.utcoffset() is None:
            raise ValueError
        return value.astimezone(UTC)
    except (ValueError, OverflowError, TypeError) as exc:
        raise ValueError("deadline must be a representable timezone-aware datetime") from exc


def parse_deadline_utc(value: str) -> datetime:
    if not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
        r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])",
        value,
    ):
        raise ValueError("deadline requires a full timezone-aware RFC3339 timestamp")
    return normalize_deadline(datetime.fromisoformat(value))


@dataclass(frozen=True)
class Options:
    duration_seconds: float
    max_cycles: int
    seed: int
    window_seconds: int = 10
    crash_every: int = 25
    deadline_utc: datetime | None = None

    def __post_init__(self) -> None:
        if (
            type(self.duration_seconds) not in (int, float)
            or not math.isfinite(self.duration_seconds)
            or not 0 < self.duration_seconds <= 32400
        ):
            raise ValueError("duration must be finite in (0,32400]")
        for value, lower, upper in (
            (self.max_cycles, 1, 10000),
            (self.window_seconds, 2, 30),
            (self.crash_every, 1, 1000),
        ):
            if type(value) is not int or not lower <= value <= upper:
                raise ValueError("integer outside soak boundary")
        if type(self.seed) is not int or not -(2**63) <= self.seed < 2**63:
            raise ValueError("seed must be a signed64 integer")
        if self.deadline_utc is not None:
            object.__setattr__(self, "deadline_utc", normalize_deadline(self.deadline_utc))


class BoundedHeartbeat:
    """Best-effort stdout only; authoritative result files are never dropped.

    One small nonblocking write prevents a paused pipe consumer from holding up
    the work deadline. Original descriptor blocking flags are restored immediately.
    Memory-only capture streams are supported for tests without arbitrary writes.
    """

    def __init__(self, fd: int | None = None):
        self.fd = fd
        self.memory: io.BytesIO | io.StringIO | None = None
        self.attempts = 0
        self.sent = 0
        self.dropped = 0
        self.partial = 0
        self.bytes_written = 0
        if fd is not None and (type(fd) is not int or fd < 0):
            raise ValueError("heartbeat descriptor must be a nonnegative integer")
        if fd is None:
            try:
                self.fd = sys.stdout.fileno()
            except (AttributeError, OSError, ValueError):
                buffer = getattr(sys.stdout, "buffer", None)
                if isinstance(buffer, io.BytesIO):
                    self.memory = buffer
                elif isinstance(sys.stdout, io.StringIO):
                    self.memory = sys.stdout

    def snapshot(self) -> dict[str, int]:
        return {
            "attempts": self.attempts,
            "sent": self.sent,
            "dropped": self.dropped,
            "partial": self.partial,
            "bytes_written": self.bytes_written,
        }

    def emit(self, value: dict[str, Any]) -> None:
        encoded = (canonical(value) + "\n").encode()
        self.attempts += 1
        if len(encoded) > MAX_HEARTBEAT_BYTES:
            self.dropped += 1
            return
        written = 0
        blocking = None
        try:
            if isinstance(self.memory, io.BytesIO):
                written = self.memory.write(encoded)
            elif isinstance(self.memory, io.StringIO):
                self.memory.write(encoded.decode())
                written = len(encoded)
            elif self.fd is not None:
                blocking = os.get_blocking(self.fd)
                os.set_blocking(self.fd, False)
                written = os.write(self.fd, encoded)
        except (OSError, ValueError):
            written = 0
        finally:
            if blocking is not None and self.fd is not None:
                try:
                    os.set_blocking(self.fd, blocking)
                except OSError:
                    pass  # Descriptor closure cannot make an optional heartbeat block.
        self.bytes_written += written
        if written == len(encoded):
            self.sent += 1
        else:
            self.dropped += 1
            if written:
                self.partial += 1


def publish_exclusively(staged: Path, final: Path) -> None:
    """Publish the staged file with the macOS kernel's no-replacement guarantee."""
    if sys.platform != "darwin":
        raise OSError(errno.ENOTSUP, "exclusive publication requires macOS renamex_np")
    try:
        rename = ctypes.CDLL(None, use_errno=True).renamex_np
    except (OSError, AttributeError) as exc:
        raise OSError(errno.ENOTSUP, "exclusive publication requires macOS renamex_np") from exc
    rename.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    source, destination = os.fsencode(staged), os.fsencode(final)
    if b"\0" in source or b"\0" in destination:
        raise ValueError("embedded null in publication path")
    # Darwin <sys/stdio.h>, RENAME_EXCL. The destination must be absent at commit.
    if rename(source, destination, 0x00000004) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), staged, None, final)


class ReportSink:
    def __init__(self, output: Path, heartbeat: BoundedHeartbeat | None = None):
        self.output = output
        self.used = 0
        self.heartbeat = heartbeat if heartbeat is not None else BoundedHeartbeat()
        # Exclusive creation makes a prior run or link a refusal, never a truncation.
        self.events = output / "cycles.jsonl"
        fd = os.open(self.events, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        try:
            info = os.fstat(fd)
            self._events_identity = (info.st_dev, info.st_ino)
        finally:
            os.close(fd)
        self._events_hash = hashlib.sha256()
        self._events_count = 0
        self._heartbeat_expected: tuple[bytes, tuple[int, int]] | None = None
        require(not (output / "summary.json").exists(), "existing summary")

    def _diagnostic_bytes(self) -> int:
        total = 0
        entries = 0
        for directory, names, filenames in os.walk(self.output, followlinks=False):
            relative = Path(directory).relative_to(self.output)
            # The owned database has a separate server-side size limit. Do not
            # enumerate its internal files or the physical Unix socket directory.
            if len(relative.parts) == 2 and relative.parts[0] == "server":
                names[:] = [name for name in names if name not in {"data", "socket"}]
            require(len(relative.parts) <= 8, "diagnostic directory depth exceeded")
            for name in [*names, *filenames]:
                entries += 1
                require(entries <= 4096, "diagnostic entry capacity exceeded")
                path = Path(directory) / name
                info = path.lstat()
                require(not stat.S_ISLNK(info.st_mode), "diagnostic symlink refused")
                if name in filenames:
                    require(
                        stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "unsafe diagnostic file"
                    )
                    total += info.st_size
        return total

    def event(self, value: dict[str, Any]) -> None:
        encoded = (canonical(value) + "\n").encode()
        progress = {
            "event": "cycle_complete",
            "cycle": value.get("index"),
            "fixture": value.get("fixture"),
            "outcome": value.get("outcome"),
            "certification": "HELD",
        }
        progress_size = len((canonical(progress) + "\n").encode())
        require(
            self._diagnostic_bytes()
            + self.heartbeat.bytes_written
            + len(encoded)
            + progress_size
            + REPORT_RESERVE_BYTES
            + HEARTBEAT_METADATA_BYTES
            + MAX_HEARTBEAT_BYTES
            <= MAX_OUTPUT_BYTES,
            "output capacity exceeded",
        )
        fd = os.open(self.events, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            info = os.fstat(fd)
            require(
                stat.S_ISREG(info.st_mode)
                and info.st_nlink == 1
                and (info.st_dev, info.st_ino) == self._events_identity
                and info.st_size == self.used,
                "cycle stream route or size changed",
            )
            with os.fdopen(fd, "ab", closefd=False) as stream:
                require(stream.write(encoded) == len(encoded), "incomplete cycle write")
                stream.flush()
                os.fsync(fd)
        finally:
            os.close(fd)
        self.used += len(encoded)
        self._events_hash.update(encoded)
        self._events_count += 1
        self.heartbeat.emit(progress)

    def _verify_events(self) -> dict[str, Any]:
        """Bounded readback of the exact regular inode created by this sink."""
        fd = os.open(self.events, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            before = os.fstat(fd)
            require(
                stat.S_ISREG(before.st_mode)
                and before.st_nlink == 1
                and (before.st_dev, before.st_ino) == self._events_identity
                and before.st_size == self.used <= MAX_OUTPUT_BYTES,
                "cycle stream route or size differs from accepted events",
            )
            digest, total, records = hashlib.sha256(), 0, 0
            while True:
                block = os.read(fd, min(65536, self.used - total + 1))
                if not block:
                    break
                total += len(block)
                require(total <= self.used, "cycle stream grew during readback")
                digest.update(block)
                records += block.count(b"\n")
            after = os.fstat(fd)
            route = self.events.lstat()
            require(
                stat.S_ISREG(route.st_mode)
                and route.st_nlink == 1
                and (route.st_dev, route.st_ino) == self._events_identity
                and (after.st_dev, after.st_ino, after.st_size)
                == (before.st_dev, before.st_ino, self.used)
                and route.st_size == self.used
                and total == self.used
                and records == self._events_count
                and digest.digest() == self._events_hash.digest(),
                "cycle stream differs from accepted bytes/count",
            )
            return {"sha256": digest.hexdigest(), "bytes": total, "records": records}
        finally:
            os.close(fd)

    def _verify_metadata(self, path: Path, expected: bytes, identity: tuple[int, int]) -> None:
        """Read only bounded bytes from the exact created metadata inode."""
        require(
            len(expected) <= max(REPORT_RESERVE_BYTES, HEARTBEAT_METADATA_BYTES),
            "metadata readback capacity exceeded",
        )
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            before = os.fstat(fd)
            require(
                stat.S_ISREG(before.st_mode)
                and before.st_nlink == 1
                and (before.st_dev, before.st_ino) == identity
                and before.st_size == len(expected),
                "metadata route or length changed",
            )
            offset = 0
            while True:
                block = os.read(fd, min(65536, len(expected) - offset + 1))
                if not block:
                    break
                require(
                    block == expected[offset : offset + len(block)],
                    "metadata bytes differ from intended serialization",
                )
                offset += len(block)
                require(offset <= len(expected), "metadata grew during readback")
            after, route = os.fstat(fd), path.lstat()
            require(
                offset == len(expected)
                and stat.S_ISREG(route.st_mode)
                and route.st_nlink == after.st_nlink == 1
                and (route.st_dev, route.st_ino) == (after.st_dev, after.st_ino) == identity
                and route.st_size == after.st_size == len(expected),
                "metadata changed during readback",
            )
        finally:
            os.close(fd)

    def finish(self, value: dict[str, Any]) -> None:
        final = self.output / "summary.json"
        staged = self.output / ".summary.pending"
        if os.path.lexists(final):
            raise FileExistsError(final)
        # Exclusive staging admits one finisher before it inspects or publishes evidence.
        fd = os.open(staged, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as stream:
            info = os.fstat(stream.fileno())
            staged_identity = (info.st_dev, info.st_ino)
            receipt = self._verify_events()
            if "cycles" in value:
                require(
                    type(value["cycles"]) is int and value["cycles"] == receipt["records"],
                    "reported cycles differ from accepted cycle stream",
                )
            require(
                value.get("state") != "COMPLETED" or receipt["records"] > 0,
                "completed cycle stream is empty",
            )
            value = dict(
                value,
                cycle_stream=receipt,
                heartbeat_before_final=self.heartbeat.snapshot(),
                heartbeat_final_metadata="heartbeat.json",
            )
            encoded = (canonical(value) + "\n").encode()
            require(
                len(encoded) <= REPORT_RESERVE_BYTES
                and self._diagnostic_bytes()
                + self.heartbeat.bytes_written
                + len(encoded)
                + MAX_HEARTBEAT_BYTES
                + HEARTBEAT_METADATA_BYTES
                <= MAX_OUTPUT_BYTES,
                "final output capacity exceeded",
            )
            require(stream.write(encoded) == len(encoded), "incomplete summary write")
            stream.flush()
            os.fsync(stream.fileno())
        self.finish_heartbeat(encoded)
        require(self._verify_events() == receipt, "cycle stream changed before publication")
        self._verify_metadata(staged, encoded, staged_identity)
        if self._heartbeat_expected is None:
            raise SoakFailure("mandatory heartbeat metadata unconfirmed")
        heartbeat_encoded, heartbeat_identity = self._heartbeat_expected
        self._verify_metadata(self.output / "heartbeat.json", heartbeat_encoded, heartbeat_identity)
        publish_exclusively(staged, final)

    def finish_heartbeat(self, summary: bytes) -> None:
        value = {
            "heartbeat": self.heartbeat.snapshot(),
            "summary_sha256": hashlib.sha256(summary).hexdigest(),
            "snapshot_phase": "before_terminal_stdout",
            "authoritative_results": "summary.json and cycles.jsonl; stdout is optional",
        }
        encoded = (canonical(value) + "\n").encode()
        require(
            len(encoded) <= HEARTBEAT_METADATA_BYTES
            and self._diagnostic_bytes() + self.heartbeat.bytes_written + len(encoded)
            <= MAX_OUTPUT_BYTES,
            "heartbeat metadata capacity exceeded",
        )
        fd = os.open(
            self.output / "heartbeat.json",
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
        )
        with os.fdopen(fd, "wb") as stream:
            info = os.fstat(stream.fileno())
            identity = (info.st_dev, info.st_ino)
            require(stream.write(encoded) == len(encoded), "incomplete heartbeat metadata write")
            stream.flush()
            os.fsync(stream.fileno())
        self._heartbeat_expected = (encoded, identity)

def utc_now() -> datetime:
    return datetime.now(UTC)


def check_deadline(
    deadline: float | None,
    deadline_utc: datetime | None,
    *,
    monotonic: Callable[[], float] | None = None,
    wall_now: Callable[[], datetime] | None = None,
) -> None:
    require(deadline is None or (monotonic or time.monotonic)() < deadline,
            "monotonic deadline exceeded")
    require(deadline_utc is None or (wall_now or utc_now)() < deadline_utc,
            "absolute UTC deadline exceeded")


def wait_after(
    target: datetime,
    deadline: float,
    *,
    deadline_utc: datetime | None = None,
    utc_now: Callable[[], datetime] = utc_now,
    monotonic: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> datetime:
    previous = utc_now()
    while True:
        current = utc_now()
        def current_wall_time(value: datetime = current) -> datetime:
            return value

        check_deadline(deadline, deadline_utc, monotonic=monotonic, wall_now=current_wall_time)
        require(current >= previous, "controller clock moved backwards")
        if current > target:
            return current
        previous = current
        sleep(min(0.1, max(0.001, (target - current).total_seconds())))


def public_inputs(
    index: int, kind: str, now: datetime, window: int, seed: int
) -> tuple[Mission, tuple[Observation, ...], tuple[CaseProbability, ...], bytes]:
    require(kind in {"positive", "negative"}, "unknown public fixture")
    source = canonical(
        {
            "synthetic": True,
            "seed": seed,
            "cycle": index,
            "signal": 0.8 if kind == "positive" else 0.5,
            "count": 24,
            "baseline": 0.5,
        }
    ).encode()
    digest = hashlib.sha256(source).hexdigest()
    mission = Mission(
        tenant_id=f"cycle-{index}",
        mission_id="discovery",
        cutoff=now + timedelta(seconds=window),
        max_steps=16,
    )
    observations = tuple(
        Observation(
            observation_id=f"obs-{i:02d}",
            source_sha256=digest,
            observed_at=now,
            statement="Public synthetic engineering signal; not a skill benchmark.",
            value=0.8 if kind == "positive" else 0.5,
            baseline_probability=0.5,
        )
        for i in range(24)
    )
    baseline = tuple(CaseProbability(case_id=f"case-{i:02d}", probability=0.5) for i in range(24))
    return mission, observations, baseline, source


def git(
    *arguments: str, deadline: float | None = None, deadline_utc: datetime | None = None
) -> bytes:
    check_deadline(deadline, deadline_utc)
    process = subprocess.Popen(  # noqa: S603 -- fixed local read-only Git argv
        ["/usr/bin/git", "--no-optional-locks", "-c", "core.fsmonitor=false", *arguments],
        cwd=ROOT,
        env={
            "PATH": "/usr/bin:/bin",
            "GIT_NO_LAZY_FETCH": "1",
            "GIT_NO_REPLACE_OBJECTS": "1",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
        },
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        close_fds=True,
    )
    collected = [bytearray(), bytearray()]
    deadline = min(deadline if deadline is not None else float("inf"), time.monotonic() + 10)
    try:
        with selectors.DefaultSelector() as selector:
            for index, stream in enumerate((process.stdout, process.stderr)):
                if stream is None:
                    raise SoakFailure("Git pipe unavailable")
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, selectors.EVENT_READ, index)
            while selector.get_map():
                check_deadline(deadline, deadline_utc)
                for key, _ in selector.select(min(0.1, max(0, deadline - time.monotonic()))):
                    block = os.read(key.fd, 65536)
                    if not block:
                        selector.unregister(key.fileobj)
                    else:
                        collected[key.data].extend(block)
                        require(
                            len(collected[key.data]) <= 2 * 1024 * 1024,
                            "Git output capacity exceeded",
                        )
        check_deadline(deadline, deadline_utc)
        require(
            process.wait(timeout=max(0.001, deadline - time.monotonic())) == 0,
            "Git source inspection failed",
        )
        return bytes(collected[0])
    finally:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=5)
        for stream in (process.stdout, process.stderr):
            if stream:
                stream.close()


def fingerprint(
    deadline: float | None = None, deadline_utc: datetime | None = None
) -> dict[str, Any]:
    def inspect(*arguments: str) -> bytes:
        return git(*arguments, deadline=deadline, deadline_utc=deadline_utc)

    require(Path.cwd().resolve() == ROOT, "run from the pinned checkout root")
    require(
        not inspect(
            "status",
            "--porcelain",
            "--",
            "src",
            "tools",
            "tests",
            "integration",
            "pyproject.toml",
            "uv.lock",
        ).strip(),
        "pinned clean inputs required",
    )
    identity = inspect("rev-parse", "HEAD", "HEAD^{tree}").decode().splitlines()
    paths = inspect(
        "ls-tree",
        "-r",
        "--name-only",
        "-z",
        identity[0],
        "--",
        "src",
        "tools",
        "pyproject.toml",
        "uv.lock",
    ).split(b"\x00")
    files: dict[str, str] = {}
    source_bytes = 0
    for raw in paths:
        check_deadline(deadline, deadline_utc)
        if not raw:
            continue
        name = raw.decode()
        if not (
            name.endswith(".py")
            or (name.startswith("tools/") and name.endswith((".c", ".h")))
            or name in {"pyproject.toml", "uv.lock"}
        ):
            continue
        require(len(files) < 512, "source inventory capacity")
        path = ROOT / name
        require(
            path.is_relative_to(ROOT)
            and path.resolve() == path
            and path.is_file()
            and not path.is_symlink()
            and path.stat().st_nlink == 1,
            "source route changed",
        )
        require(path.stat().st_size <= 1024 * 1024, "source file capacity exceeded")
        content = path.read_bytes()
        source_bytes += len(content)
        require(source_bytes <= 32 * 1024 * 1024, "source byte capacity exceeded")
        require(
            content == inspect("cat-file", "blob", f"{identity[0]}:{name}"),
            "source differs from pinned Git blob",
        )
        files[name] = hashlib.sha256(content).hexdigest()
    require(1 <= len(files) <= 512, "source inventory capacity")
    imported_source_matches()
    check_deadline(deadline, deadline_utc)
    return {
        "commit": identity[0],
        "tree": identity[1],
        "files": files,
        "python": sys.version,
        "interpreter": str(Path(sys.executable).resolve()),
        "interpreter_sha256": hashlib.sha256(
            Path(sys.executable).resolve().read_bytes()
        ).hexdigest(),
        "dependencies": {
            name: importlib.metadata.version(name)
            for name in ("pydantic", "psycopg", "psycopg-binary")
        },
    }


def imported_source_matches() -> None:
    for name, module in list(sys.modules.items()):
        if name == "zero_day" or name.startswith("zero_day."):
            filename = getattr(module, "__file__", None)
            require(
                isinstance(filename, str) and Path(filename).resolve().is_relative_to(ROOT / "src"),
                "imported Zero-Day module is outside the pinned source tree",
            )
    postgres_lab_file = getattr(sys.modules["postgres_lab"], "__file__", None)
    require(
        isinstance(postgres_lab_file, str)
        and Path(postgres_lab_file).resolve() == ROOT / "tools/postgres_lab.py",
        "imported lifecycle harness is outside the pinned source tree",
    )


def unchanged(
    record: dict[str, Any], deadline: float | None = None, deadline_utc: datetime | None = None
) -> None:
    imported_source_matches()
    for name, digest in record["files"].items():
        check_deadline(deadline, deadline_utc)
        path = ROOT / name
        require(
            path.resolve() == path and hashlib.sha256(path.read_bytes()).hexdigest() == digest,
            "source changed during soak",
        )
    require(
        hashlib.sha256(Path(sys.executable).resolve().read_bytes()).hexdigest()
        == record["interpreter_sha256"],
        "interpreter changed during soak",
    )
    for name, version in record["dependencies"].items():
        require(importlib.metadata.version(name) == version, "dependency changed during soak")


def crash_control(
    config: PostgresConfig, schema: str, index: int, deadline: float,
    *, deadline_utc: datetime | None = None,
) -> None:
    check_deadline(deadline, deadline_utc)
    tenant = f"crash-{index}"
    envelope = {
        name: str(getattr(config, name))
        if name in {"socket_dir", "data_dir", "owned_root"}
        else getattr(config, name)
        for name in ("socket_dir", "data_dir", "owned_root", "database", "user", "port", "lab_id")
    }
    code = f"""import sys,json,time
from pathlib import Path
sys.path.insert(0,{str(ROOT / "src")!r})
from zero_day.postgres import PostgresConfig,PostgresLedger
from zero_day.ledger import Stage
data=json.loads(sys.argv[1])
for field in ('socket_dir','data_dir','owned_root'): data[field]=Path(data[field])
ledger=PostgresLedger(PostgresConfig(**data),schema=sys.argv[2])
with ledger.exclusive(sys.argv[3],'mission'):
 ledger.register(sys.argv[3],'mission','a'*64,max_steps=3)
 ledger.append(sys.argv[3],'mission','start',Stage.STARTED,{{}})
 ledger.append(sys.argv[3],'mission','scout',Stage.SCOUTED,{{}})
 ledger.reserve_execution(sys.argv[3],'mission','synthesized',Stage.SYNTHESIZED)
 print('RESERVATION_COMMITTED',flush=True)
 time.sleep(60)
"""
    child = subprocess.Popen(  # noqa: S603 -- fixed trusted helper, owned PID only
        [sys.executable, "-I", "-c", code, canonical(envelope), schema, tenant],
        cwd=ROOT,
        env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        close_fds=True,
    )
    try:
        stdout = bytearray()
        stderr = bytearray()
        helper_deadline = min(deadline, time.monotonic() + 8)
        with selectors.DefaultSelector() as selector:
            for stream, target in ((child.stdout, stdout), (child.stderr, stderr)):
                if stream is None:
                    raise SoakFailure("helper pipe unavailable")
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, selectors.EVENT_READ, target)
            while b"\n" not in stdout:
                check_deadline(helper_deadline, deadline_utc)
                require(
                    time.monotonic() < helper_deadline and selector.get_map(),
                    "owned crash helper did not commit",
                )
                for key, _ in selector.select(min(0.1, max(0, helper_deadline - time.monotonic()))):
                    block = os.read(key.fd, 4096)
                    if not block:
                        selector.unregister(key.fileobj)
                    else:
                        key.data.extend(block)
                        require(len(key.data) <= 8192, "helper diagnostic capacity")
        require(
            stdout.decode().strip() == "RESERVATION_COMMITTED", "unexpected crash helper marker"
        )
        check_deadline(deadline, deadline_utc)
        os.kill(child.pid, signal.SIGKILL)
        require(child.wait(timeout=5) == -signal.SIGKILL, "owned helper not killed")
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)
        for stream in (child.stdout, child.stderr):
            if stream:
                stream.close()
    check_deadline(deadline, deadline_utc)
    ledger = PostgresLedger(config, schema=schema)
    with ledger.exclusive(tenant, "mission"):
        require(ledger.has_pending(tenant, "mission"), "committed reservation lost after SIGKILL")
        failed = ledger.finalize_pending_failure(tenant, "mission", "owned_client_sigkill")
        require(
            failed is not None and failed.stage is Stage.FAILED, "crash reservation not finalized"
        )
        require(
            len(ledger.history(tenant, "mission")) == 3
            and not ledger.has_pending(tenant, "mission"),
            "crash accounting mismatch",
        )


def cycle(
    config: PostgresConfig,
    schema: str,
    index: int,
    deadline: float,
    options: Options,
    pinned: dict[str, Any],
) -> dict[str, Any]:
    started = time.monotonic()

    def checkpoint() -> None:
        check_deadline(deadline, options.deadline_utc)

    checkpoint()
    unchanged(pinned, deadline, options.deadline_utc)
    checkpoint()
    now = utc_now()
    kind = "positive" if (index + options.seed) % 2 == 0 else "negative"
    mission, observations, baseline, source = public_inputs(
        index, kind, now, options.window_seconds, options.seed
    )
    tenant, identity = mission.tenant_id, mission.mission_id
    principals = laboratory_principals(mission, now=utc_now())
    ledger = PostgresLedger(config, schema=schema)
    queue = JobQueue(config, schema=schema)
    submission, resolution, scoring = (
        SubmissionAuthority(),
        ResolutionAuthority(),
        ScoringAuthority(),
    )
    book = PostgresForecastBook(
        config,
        schema=schema,
        submission_authority=submission,
        resolution_authority=resolution,
        scoring_authority=scoring,
    )
    checkpoint()
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = list(
            pool.map(lambda _: queue.enqueue(tenant, identity, "main", {"fixture": kind}), range(4))
        )
    require(len(set(jobs)) == 1, "duplicate enqueue disagreed")
    checkpoint()
    with ThreadPoolExecutor(max_workers=4) as pool:
        leases = list(
            pool.map(
                lambda n: queue.claim(
                    tenant, identity, f"worker-{n}", now=utc_now(), lease_seconds=120
                ),
                range(4),
            )
        )
    winners = [value for value in leases if value is not None]
    require(len(winners) == 1, "concurrent claim did not have one winner")
    lease = winners[0]
    checkpoint()
    queue.enqueue(tenant, "expiry", "negative", {}, max_attempts=2)
    stale = queue.claim(tenant, "expiry", "expiry-worker", now=utc_now(), lease_seconds=1)
    if stale is None:
        raise SoakFailure("expiry control was not claimed")
    with ledger.exclusive(tenant, identity):
        checkpoint()
        definition = hashlib.sha256(
            canonical(
                {
                    "profile": "public-synthetic-soak-v1",
                    "mission": mission.model_dump(mode="json"),
                    "observations": [item.model_dump(mode="json") for item in observations],
                    "baseline": [item.model_dump(mode="json") for item in baseline],
                    "source_commit": pinned["commit"],
                    "source_tree": pinned["tree"],
                }
            ).encode()
        ).hexdigest()
        ledger.register(tenant, identity, definition, max_steps=mission.max_steps)
        ledger.append(
            tenant,
            identity,
            "start",
            Stage.STARTED,
            {
                "synthetic": True,
                "mission": mission.model_dump(mode="json"),
                "observations": [item.model_dump(mode="json") for item in observations],
                "baseline": [item.model_dump(mode="json") for item in baseline],
                "public_source": source.decode(),
            },
        )
        checkpoint()
        authorize(principals[Capability.OBSERVE], mission, Capability.OBSERVE, utc_now())
        selected = scout(observations, mission)
        ledger.append(tenant, identity, "scout", Stage.SCOUTED, {"count": len(selected)})
        checkpoint()
        authorize(principals[Capability.SYNTHESIZE], mission, Capability.SYNTHESIZE, utc_now())
        ledger.reserve_execution(tenant, identity, "synthesized", Stage.SYNTHESIZED)
        checkpoint()
        service = IsolatedSynthesizer(SandboxRunner())
        hypotheses = service.synthesize(mission, selected)
        checkpoint()
        require(
            "outcome" not in service.last_input and "resolved_at" not in service.last_input,
            "labels entered cognitive envelope",
        )
        ledger.append(
            tenant,
            identity,
            "synthesized",
            Stage.SYNTHESIZED,
            {"hypotheses": [item.model_dump(mode="json") for item in hypotheses]},
        )
        stamp = utc_now()
        frozen = FrozenForecastBundle(
            tenant_id=tenant,
            mission_id=identity,
            cutoff=mission.cutoff,
            forecast_at=stamp,
            dataset_sha256=hashlib.sha256(source).hexdigest(),
            baseline_name="public-synthetic-cutoff-half",
            baseline=baseline,
            candidates=tuple(
                CandidateForecast(
                    candidate_id=h.hypothesis_id,
                    predictions=tuple(
                        CaseProbability(case_id=p.case_id, probability=h.probability)
                        for p in baseline
                    ),
                )
                for h in hypotheses
            ),
        )
        authorize(principals[Capability.EXPERIMENT], mission, Capability.EXPERIMENT, utc_now())
        checkpoint()
        digest = book.submit(frozen, authority=submission, now=utc_now())
        require(digest == forecast_digest(frozen), "frozen digest mismatch")
        resolved_at = wait_after(
            mission.cutoff, min(deadline, started + options.window_seconds + 15),
            deadline_utc=options.deadline_utc,
        )
        resolved = OutcomeBundle(
            tenant_id=tenant,
            mission_id=identity,
            forecast_sha256=digest,
            outcomes=tuple(
                ResolvedOutcome(
                    case_id=p.case_id,
                    outcome=1 if kind == "positive" else i % 2,
                    resolved_at=resolved_at,
                )
                for i, p in enumerate(baseline)
            ),
        )
        authorize(principals[Capability.EXPERIMENT], mission, Capability.EXPERIMENT, utc_now())
        checkpoint()
        book.resolve(resolved, authority=resolution, now=utc_now())
        checkpoint()
        receipt = book.score(tenant, identity, authority=scoring)
        require(receipt.certification == "HELD", "laboratory certification escaped")
        results = tuple(
            CandidateResult(hypothesis_id=s.candidate_id, summary=s.summary) for s in receipt.scores
        )
        ledger.append(
            tenant,
            identity,
            "experimented",
            Stage.EXPERIMENTED,
            {
                "forecast_sha256": digest,
                "outcomes_sha256": receipt.outcomes_sha256,
                "results": [item.model_dump(mode="json") for item in results],
            },
        )
        checkpoint()
        authorize(principals[Capability.CHALLENGE], mission, Capability.CHALLENGE, utc_now())
        challenges = adversary(results, synthetic=True)
        ledger.append(
            tenant,
            identity,
            "challenged",
            Stage.CHALLENGED,
            {"concerns": list(challenges.concerns)},
        )
        checkpoint()
        authorize(principals[Capability.ARBITRATE], mission, Capability.ARBITRATE, utc_now())
        disposition = arbitrate(results, challenges)
        expected = Outcome.HELD if kind == "positive" else Outcome.NO_DISCOVERY
        require(disposition.outcome is expected, "public negative/positive control mismatch")
        ledger.append(
            tenant, identity, "arbitrated", Stage.ARBITRATED, disposition.model_dump(mode="json")
        )
        tail = ledger.append(
            tenant, identity, "terminal", Stage(expected.value), {"certification": "HELD"}
        )
        require(
            len(ledger.history(tenant, identity)) == 7 and not ledger.has_pending(tenant, identity),
            "mission history did not retain all gates",
        )
        require(
            book.score(tenant, identity, authority=scoring) == receipt,
            "immutable score replay changed",
        )
    checkpoint()
    completed = queue.complete(
        lease, result={"forecast_sha256": digest, "outcome": expected.value}, now=utc_now()
    )
    require(completed.status is JobStatus.SUCCEEDED, "delivery acknowledgement missing")
    wait_after(stale.expires_at, deadline, deadline_utc=options.deadline_utc)
    try:
        queue.complete(stale, result={}, now=utc_now())
    except QueueConflict:
        pass
    else:
        raise SoakFailure("expired lease acknowledged")
    require(queue.recover(tenant, "expiry", now=utc_now()) == 1, "expired work was not held")
    queue.retry(tenant, "expiry", "negative")
    retry = queue.claim(tenant, "expiry", "retry-worker", now=utc_now())
    require(
        retry is not None and retry.attempt == 2 and retry.token != stale.token,
        "explicit retry accounting mismatch",
    )
    if retry is None:
        raise SoakFailure("explicit retry accounting mismatch")
    queue.complete(retry, result={"negative_control": True}, now=utc_now())
    checkpoint()
    evidence_authority = EvidenceAuthority()
    evidence = PostgresEvidenceLedger(config, schema=schema, authority=evidence_authority)
    evidence.add_raw("source", tenant, source, authority=evidence_authority)
    evidence.add_hypothesis("claim", tenant, ("source",), authority=evidence_authority)
    evidence.retract("source", tenant, authority=evidence_authority)
    require(
        evidence.get("claim", tenant).state is EvidenceState.CONTESTED, "retraction lost lineage"
    )
    crash = index == 0 or (index + 1) % options.crash_every == 0
    if crash:
        checkpoint()
        ledger.register(tenant, "budget", "b" * 64, max_steps=2)
        ledger.append(tenant, "budget", "start", Stage.STARTED, {})
        ledger.append(tenant, "budget", "scout", Stage.SCOUTED, {})
        try:
            ledger.reserve_execution(tenant, "budget", "synth", Stage.SYNTHESIZED)
        except BudgetExhausted:
            pass
        else:
            raise SoakFailure("exhausted budget reserved work")
        require(not ledger.has_pending(tenant, "budget"), "budget denial left pending work")
        crash_control(config, schema, index, deadline, deadline_utc=options.deadline_utc)
    db_size = None
    if index % 10 == 0:
        with config.connect() as db:
            row = db.execute("SELECT pg_database_size(current_database())").fetchone()
            db_size = row[0] if row is not None else None
        require(
            type(db_size) is int and db_size <= MAX_DATABASE_BYTES, "database capacity exceeded"
        )
    checkpoint()
    unchanged(pinned, deadline, options.deadline_utc)
    checkpoint()
    return {
        "index": index,
        "fixture": kind,
        "elapsed_seconds": time.monotonic() - started,
        "observed_at": now.isoformat(),
        "forecast_at": frozen.forecast_at.isoformat(),
        "cutoff": mission.cutoff.isoformat(),
        "resolved_at": resolved_at.isoformat(),
        "forecast_sha256": digest,
        "receipt_sha256": hashlib.sha256(receipt.model_dump_json().encode()).hexdigest(),
        "ledger_head_sha256": tail.sha256,
        "outcome": expected.value,
        "cases": len(baseline),
        "hypotheses": len(hypotheses),
        "crash_control": crash,
        "database_bytes": db_size,
        "certification": "HELD",
    }


def run_loop(
    options: Options,
    execute: Callable[[int, float], dict[str, Any]],
    monotonic: Callable[[], float],
    emit: Callable[[dict[str, Any]], None],
    *,
    started_at: float | None = None,
    wall_now: Callable[[], datetime] | None = None,
) -> dict[str, Any]:
    started = monotonic() if started_at is None else started_at
    deadline = started + options.duration_seconds
    completed = 0
    reason = "duration_limit"
    state = "COMPLETED"
    last = None
    try:
        while completed < options.max_cycles:
            if (options.deadline_utc is not None
                    and (options.deadline_utc - (wall_now or utc_now)()).total_seconds()
                    < options.window_seconds + 6):
                reason = "insufficient_wall_cycle_window"
                break
            if deadline - monotonic() < options.window_seconds + 6:
                reason = "insufficient_cycle_window"
                break
            last = execute(completed, deadline)
            check_deadline(deadline, options.deadline_utc, monotonic=monotonic, wall_now=wall_now)
            emit(last)
            completed += 1
        else:
            reason = "cycle_limit"
    except (KeyboardInterrupt, SystemExit) as exc:
        state, reason = "INTERRUPTED", "handled_cancellation"
        last = {"error_type": type(exc).__name__}
    except Exception as exc:
        state, reason = "FAILED", "invariant_or_execution_failure"
        last = {
            "cycle_index": completed,
            "error_type": type(exc).__module__ + "." + type(exc).__qualname__,
            "frames": [
                {"file": Path(frame.filename).name, "line": frame.lineno, "function": frame.name}
                for frame in traceback.extract_tb(exc.__traceback__)[-8:]
            ],
        }
        if isinstance(exc, SoakFailure):
            last["invariant"] = str(exc)
            if str(exc) == "absolute UTC deadline exceeded":
                reason = "absolute_deadline_exceeded"
    if not completed and state == "COMPLETED":
        state = "FAILED"
    return {
        "state": state,
        "reason": reason,
        "cycles": completed,
        "elapsed_seconds": monotonic() - started,
        "requested_duration_seconds": options.duration_seconds,
        "requested_max_cycles": options.max_cycles,
        "deadline_utc": options.deadline_utc.isoformat() if options.deadline_utc else None,
        "last": last,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--duration-seconds", type=float, required=True)
    parser.add_argument("--max-cycles", type=int, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--window-seconds", type=int, default=10)
    parser.add_argument("--crash-every", type=int, default=25)
    parser.add_argument("--deadline-utc", type=parse_deadline_utc)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pg-bin", type=Path, required=True)
    args = parser.parse_args(argv)
    heartbeat = BoundedHeartbeat()
    started = time.monotonic()
    started_wall = utc_now()
    report: dict[str, Any] = {"state": "FAILED", "reason": "setup_failed", "cycles": 0}
    sink = None
    pinned = None
    server_run = None
    options = None
    schema = "genesis_soak_" + uuid.uuid4().hex
    try:
        options = Options(
            args.duration_seconds, args.max_cycles, args.seed,
            args.window_seconds, args.crash_every,
            deadline_utc=args.deadline_utc,
        )
        output = validate_artifact_root(args.output)
        output.mkdir(parents=True, exist_ok=False)
        output.chmod(0o700)
        sink = ReportSink(output, heartbeat)
        require(LIFECYCLE_VERSION == 2, "reviewed lifecycle version 2 required")
        check_deadline(started + options.duration_seconds, options.deadline_utc)
        pinned = fingerprint(
            deadline=started + options.duration_seconds, deadline_utc=options.deadline_utc
        )
        require(
            started + options.duration_seconds - time.monotonic() >= options.window_seconds + 6,
            "insufficient work window after source inspection",
        )
        require(
            options.deadline_utc is None
            or (options.deadline_utc - utc_now()).total_seconds() >= options.window_seconds + 6,
            "insufficient absolute UTC work window before server startup",
        )
        with owned_postgres(args.pg_bin, artifact_root=output / "server") as config:
            server_run = config.owned_root
            report = run_loop(
                options,
                lambda index, deadline: cycle(config, schema, index, deadline, options, pinned),
                time.monotonic,
                sink.event,
                started_at=started,
            )
    except (KeyboardInterrupt, SystemExit) as exc:
        report.update(
            state="INTERRUPTED", reason="handled_cancellation", error_type=type(exc).__name__
        )
    except Exception as exc:
        report.update(
            state="FAILED",
            reason="setup_or_shutdown_failed",
            error_type=type(exc).__module__ + "." + type(exc).__qualname__,
        )
    report.update(
        {
            "source": pinned,
            "schema": schema,
            "seed": args.seed,
            "argv": sys.argv if argv is None else [str(Path(__file__)), *argv],
            "started_at": started_wall.isoformat(),
            "deadline_utc": options.deadline_utc.isoformat()
            if options and options.deadline_utc else None,
            "qualification": "UNQUALIFIED_LABORATORY",
            "certification": "HELD",
            "lifecycle_version": LIFECYCLE_VERSION,
            "limits": {"database_bytes": MAX_DATABASE_BYTES, "output_bytes": MAX_OUTPUT_BYTES},
            "limitations": [
                "Known public synthetic outcomes; no predictive skill or hidden holdout.",
                "Trusted controller/host; no independent assurance or signed evidence.",
                "Deadline checked between bounded phases; "
                "in-flight operations and teardown have bounded grace.",
                "Filesystem scans, writes, flushes, synchronization, closure and publication "
                "have no enforced elapsed-time bound.",
            ],
        }
    )
    if server_run is not None:
        try:
            lifecycle = json.loads((server_run / "lifecycle.json").read_text())
            report["server_run"] = str(server_run)
            require(
                lifecycle.get("lifecycle_version") == LIFECYCLE_VERSION,
                "owned lifecycle version mismatch",
            )
            report["server_stopped"] = lifecycle["stopped"]
            if lifecycle["stopped"] is not True:
                report["state"] = "FAILED"
        except Exception as exc:
            report.update(
                state="FAILED",
                reason="lifecycle_unconfirmed",
                error_type=type(exc).__module__ + "." + type(exc).__qualname__,
            )
    publication_started = utc_now()
    report.update(
        recorded_before_publication_at=publication_started.isoformat(),
        elapsed_before_publication_seconds=time.monotonic() - started,
        wall_elapsed_before_publication_seconds=(
            publication_started - started_wall
        ).total_seconds(),
    )
    published = False
    if sink is not None:
        try:
            sink.finish(report)
            published = True
        except Exception as exc:
            report.update(
                state="FAILED",
                reason="evidence_finalization_failed",
                error_type=type(exc).__module__ + "." + type(exc).__qualname__,
            )
    terminal = {key: report[key] for key in ("state", "reason", "cycles", "certification")}
    if published:
        terminal["publication_finished_at"] = utc_now().isoformat()
        terminal["elapsed_before_terminal_stdout_seconds"] = time.monotonic() - started
    heartbeat.emit(terminal)
    return (
        0
        if (
            report["state"] == "COMPLETED"
            and report["cycles"] > 0
            and report.get("server_stopped") is True
        )
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
