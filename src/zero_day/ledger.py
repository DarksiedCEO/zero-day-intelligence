"""Explicit SQLite laboratory ledger; hash chains detect accidental corruption.

This is not an authenticated audit log or a PostgreSQL implementation. A writer
with database access can recompute the chain; independent signed anchors remain
an assurance requirement.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol


class LedgerCursor(Protocol):
    """Minimal decoded-row boundary shared by SQL laboratory adapters."""

    @property
    def rowcount(self) -> int: ...

    def fetchone(self) -> Any: ...

    def fetchall(self) -> list[Any]: ...


class LedgerConnection(Protocol):
    """Only the parameterized SQL operations canonical ledger logic needs."""

    def execute(self, query: str, parameters: Sequence[object] = ()) -> LedgerCursor: ...


class LedgerConflict(ValueError):
    """A mission identity, idempotency key or transition conflicts."""


class LedgerCorruption(ValueError):
    """Persisted history does not match its recorded chain."""


class BudgetExhausted(ValueError):
    """The mission cannot reserve another stage execution."""


class MissionBusy(RuntimeError):
    """Another local process owns this mission's execution lock."""


class Stage(StrEnum):
    STARTED = "STARTED"
    SCOUTED = "SCOUTED"
    SYNTHESIZED = "SYNTHESIZED"
    EXPERIMENTED = "EXPERIMENTED"
    CHALLENGED = "CHALLENGED"
    ARBITRATED = "ARBITRATED"
    HELD = "HELD"
    NO_DISCOVERY = "NO_DISCOVERY"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"


ORDER = (
    Stage.STARTED,
    Stage.SCOUTED,
    Stage.SYNTHESIZED,
    Stage.EXPERIMENTED,
    Stage.CHALLENGED,
    Stage.ARBITRATED,
)
TERMINAL = frozenset({Stage.HELD, Stage.NO_DISCOVERY, Stage.FAILED, Stage.UNKNOWN})
ZERO = "0" * 64
IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,64}\Z", re.ASCII)


@dataclass(frozen=True)
class Event:
    sequence: int
    event_id: str
    stage: Stage
    payload_json: str
    previous_sha256: str
    sha256: str


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _identifier(value: str) -> None:
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError("invalid identifier")


def _digest(tenant: str, mission: str, definition: str, event: Event) -> str:
    content = canonical(
        [
            tenant,
            mission,
            definition,
            event.sequence,
            event.event_id,
            event.stage.value,
            event.payload_json,
            event.previous_sha256,
        ]
    )
    return hashlib.sha256(content.encode()).hexdigest()


class Ledger:
    backend = "sqlite-laboratory"

    def _flush_deferred_checks(self, db: LedgerConnection) -> None:
        """SQLite has no deferred DML trigger queue; commit still gates return.

        Other transports must explicitly implement their confirmation barrier.
        This is not a fallback for an unrecognized database backend.
        """
        if self.backend != "sqlite-laboratory":
            raise LedgerConflict("persistence confirmation backend unavailable")

    @staticmethod
    def _header(db: LedgerConnection, tenant: str, mission: str) -> Any:
        return db.execute(
            "SELECT definition,max_steps,last_seq,last_hash FROM missions "
            "WHERE tenant=? AND mission=?",
            (tenant, mission),
        ).fetchone()

    @staticmethod
    def _written(cursor: LedgerCursor) -> None:
        if cursor.rowcount != 1:
            raise LedgerCorruption("persistence write was not confirmed")

    @contextmanager
    def exclusive(self, tenant: str, mission: str) -> Iterator[None]:
        """OS-managed lock releases on process death; no unsafe lease expiry."""
        _identifier(tenant)
        _identifier(mission)
        directory = self.path.absolute().parent / ".genesis-locks"
        directory.mkdir(mode=0o700, exist_ok=True)
        directory_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        lock_fd = -1
        try:
            name = hashlib.sha256(canonical([tenant, mission]).encode()).hexdigest() + ".lock"
            lock_fd = os.open(
                name, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600, dir_fd=directory_fd
            )
            if os.fstat(lock_fd).st_nlink != 1:
                raise LedgerConflict("hard-linked lock file rejected")
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise MissionBusy("mission already executing") from exc
            yield
        finally:
            if lock_fd >= 0:
                os.close(lock_fd)
            os.close(directory_fd)

    def __init__(self, path: Path):
        self.path = path
        with self._db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS missions (
                tenant TEXT NOT NULL, mission TEXT NOT NULL, definition TEXT NOT NULL,
                max_steps INTEGER NOT NULL, last_seq INTEGER NOT NULL DEFAULT 0,
                last_hash TEXT NOT NULL, PRIMARY KEY(tenant,mission))""")
            db.execute("""CREATE TABLE IF NOT EXISTS events (
                tenant TEXT NOT NULL, mission TEXT NOT NULL, seq INTEGER NOT NULL,
                event_id TEXT NOT NULL, stage TEXT NOT NULL, payload TEXT NOT NULL,
                previous_hash TEXT NOT NULL, hash TEXT NOT NULL,
                PRIMARY KEY(tenant,mission,seq), UNIQUE(tenant,mission,event_id),
                FOREIGN KEY(tenant,mission) REFERENCES missions(tenant,mission))""")
            db.execute("""CREATE TABLE IF NOT EXISTS pending (
                tenant TEXT NOT NULL, mission TEXT NOT NULL, event_id TEXT NOT NULL,
                stage TEXT NOT NULL, PRIMARY KEY(tenant,mission),
                UNIQUE(tenant,mission,event_id),
                FOREIGN KEY(tenant,mission) REFERENCES missions(tenant,mission))""")

    @contextmanager
    def _db(self) -> Iterator[LedgerConnection]:
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def register(
        self, tenant: str, mission: str, definition_sha256: str, *, max_steps: int
    ) -> None:
        _identifier(tenant)
        _identifier(mission)
        if not re.fullmatch(r"[a-f0-9]{64}", definition_sha256):
            raise ValueError("invalid definition digest")
        if type(max_steps) is not int or not 1 <= max_steps <= 32:
            raise ValueError("max_steps must be an integer in 1..32")
        with self._db() as db:
            existing = db.execute(
                "SELECT definition,max_steps FROM missions WHERE tenant=? AND mission=?",
                (tenant, mission),
            ).fetchone()
            if existing is not None:
                if existing != (definition_sha256, max_steps):
                    raise LedgerConflict("mission definition changed")
                self._history(db, tenant, mission)
                return
            self._written(
                db.execute(
                    "INSERT INTO missions VALUES (?,?,?,?,0,?)",
                    (tenant, mission, definition_sha256, max_steps, ZERO),
                )
            )
            self._flush_deferred_checks(db)
            if self._header(db, tenant, mission) != (definition_sha256, max_steps, 0, ZERO):
                raise LedgerCorruption("mission registration was not confirmed")
            if self._history(db, tenant, mission) or self._pending(db, tenant, mission):
                raise LedgerCorruption("mission registration introduced unexpected state")

    def _history(self, db: LedgerConnection, tenant: str, mission: str) -> list[Event]:
        header = self._header(db, tenant, mission)
        if header is None:
            raise LedgerConflict("unknown mission")
        rows = db.execute(
            "SELECT seq,event_id,stage,payload,previous_hash,hash FROM events "
            "WHERE tenant=? AND mission=? ORDER BY seq",
            (tenant, mission),
        ).fetchall()
        events: list[Event] = []
        previous = ZERO
        for number, row in enumerate(rows, 1):
            try:
                event = Event(row[0], row[1], Stage(row[2]), row[3], row[4], row[5])
                if canonical(json.loads(event.payload_json)) != event.payload_json:
                    raise ValueError("noncanonical payload")
                if event.sequence != number or event.previous_sha256 != previous:
                    raise ValueError("broken sequence")
                if _digest(tenant, mission, header[0], event) != event.sha256:
                    raise ValueError("hash mismatch")
                self._transition(events[-1].stage if events else None, event.stage)
            except (ValueError, TypeError) as exc:
                raise LedgerCorruption("invalid event history") from exc
            previous = event.sha256
            events.append(event)
        pending = self._pending(db, tenant, mission)
        if (
            len(events) != header[2]
            or previous != header[3]
            or len(events) + len(pending) > header[1]
        ):
            raise LedgerCorruption("mission head or budget does not match history")
        if pending:
            event_id, stage = pending[0]
            try:
                _identifier(event_id)
                if stage not in ORDER[1:] or any(e.event_id == event_id for e in events):
                    raise ValueError("invalid reserved execution")
                self._transition(events[-1].stage if events else None, stage)
            except ValueError as exc:
                raise LedgerCorruption("invalid pending execution") from exc
        return events

    @staticmethod
    def _pending(db: LedgerConnection, tenant: str, mission: str) -> list[tuple[str, Stage]]:
        rows = db.execute(
            "SELECT event_id,stage FROM pending WHERE tenant=? AND mission=?", (tenant, mission)
        ).fetchall()
        try:
            if len(rows) > 1:
                raise ValueError("multiple pending executions")
            return [(row[0], Stage(row[1])) for row in rows]
        except (ValueError, TypeError) as exc:
            raise LedgerCorruption("invalid pending execution") from exc

    @staticmethod
    def _transition(previous: Stage | None, stage: Stage) -> None:
        if previous is None and stage == Stage.STARTED:
            return
        if previous in TERMINAL:
            raise LedgerConflict("mission already terminated")
        if previous in ORDER:
            index = ORDER.index(previous)
            if stage in {Stage.FAILED, Stage.UNKNOWN}:
                return
            if index < len(ORDER) - 1 and stage == ORDER[index + 1]:
                return
            if previous == Stage.ARBITRATED and stage in {Stage.HELD, Stage.NO_DISCOVERY}:
                return
        raise LedgerConflict("forbidden mission transition")

    def history(self, tenant: str, mission: str) -> list[Event]:
        with self._db() as db:
            return self._history(db, tenant, mission)

    def ensure_capacity(self, tenant: str, mission: str, event_id: str) -> None:
        """Check pure-stage capacity; actual execution requires a durable reservation."""
        _identifier(event_id)
        with self._db() as db:
            events = self._history(db, tenant, mission)
            pending = self._pending(db, tenant, mission)
            if pending:
                raise LedgerConflict("pending execution requires completion, not retry")
            if any(event.event_id == event_id for event in events):
                return
            header = db.execute(
                "SELECT max_steps FROM missions WHERE tenant=? AND mission=?", (tenant, mission)
            ).fetchone()
            assert header is not None
            if len(events) + len(pending) >= header[0]:
                raise BudgetExhausted("mission step budget exhausted")

    def reserve_execution(self, tenant: str, mission: str, event_id: str, stage: Stage) -> None:
        """Durably charge one new work attempt before any external execution.

        Exactly one pending attempt is allowed per mission. A prior attempt is
        never permission to retry: complete it or finalize its failure first.
        """
        _identifier(event_id)
        if not isinstance(stage, Stage):
            raise ValueError("typed stage required")
        if stage not in ORDER[1:]:
            raise LedgerConflict("only noninitial work stages can reserve execution")
        with self._db() as db:
            events = self._history(db, tenant, mission)
            if self._pending(db, tenant, mission):
                raise LedgerConflict("pending execution requires completion, not retry")
            if any(event.event_id == event_id for event in events):
                raise LedgerConflict("completed execution cannot be reserved again")
            header = self._header(db, tenant, mission)
            assert header is not None
            if len(events) >= header[1]:
                raise BudgetExhausted("mission step budget exhausted")
            self._transition(events[-1].stage if events else None, stage)
            self._written(
                db.execute(
                    "INSERT INTO pending VALUES (?,?,?,?)", (tenant, mission, event_id, stage.value)
                )
            )
            self._flush_deferred_checks(db)
            if (
                self._header(db, tenant, mission) != header
                or self._history(db, tenant, mission) != events
                or self._pending(db, tenant, mission) != [(event_id, stage)]
            ):
                raise LedgerCorruption("execution reservation was not confirmed")

    def has_pending(self, tenant: str, mission: str) -> bool:
        """Inspect only validated persisted reservations."""
        with self._db() as db:
            self._history(db, tenant, mission)
            return bool(self._pending(db, tenant, mission))

    def finalize_pending_failure(self, tenant: str, mission: str, reason: str) -> Event | None:
        """Consume a pending attempt as FAILED within its already charged slot."""
        if not isinstance(reason, str) or not 1 <= len(reason) <= 4096:
            raise ValueError("failure reason must contain 1..4096 characters")
        with self._db() as db:
            self._history(db, tenant, mission)
            pending = self._pending(db, tenant, mission)
            if not pending:
                return None
            event_id, attempted_stage = pending[0]
            return self._append(
                db,
                tenant,
                mission,
                event_id,
                Stage.FAILED,
                canonical({"reason": reason, "attempted_stage": attempted_stage.value}),
            )

    def append(
        self, tenant: str, mission: str, event_id: str, stage: Stage, payload: dict[str, object]
    ) -> Event:
        _identifier(event_id)
        if not isinstance(stage, Stage):
            raise ValueError("typed stage required")
        encoded = canonical(payload)
        if len(encoded.encode()) > 1_048_576:
            raise ValueError("event payload exceeds 1 MiB")
        with self._db() as db:
            return self._append(db, tenant, mission, event_id, stage, encoded)

    def _append(
        self,
        db: LedgerConnection,
        tenant: str,
        mission: str,
        event_id: str,
        stage: Stage,
        encoded: str,
    ) -> Event:
        events = self._history(db, tenant, mission)
        pending = self._pending(db, tenant, mission)
        if pending and pending[0][0] != event_id:
            raise LedgerConflict("another execution is pending")
        for event in events:
            if event.event_id == event_id:
                if event.stage != stage or event.payload_json != encoded:
                    raise LedgerConflict("idempotency key reused for different content")
                return event
        header = db.execute(
            "SELECT definition,max_steps FROM missions WHERE tenant=? AND mission=?",
            (tenant, mission),
        ).fetchone()
        assert header is not None
        if pending:
            if stage not in {pending[0][1], Stage.FAILED, Stage.UNKNOWN}:
                raise LedgerConflict("reserved stage mismatch")
            self._written(
                db.execute(
                    "DELETE FROM pending WHERE tenant=? AND mission=? AND event_id=?",
                    (tenant, mission, event_id),
                )
            )
        elif len(events) + len(pending) >= header[1]:
            raise BudgetExhausted("mission step budget exhausted")
        self._transition(events[-1].stage if events else None, stage)
        previous = events[-1].sha256 if events else ZERO
        event = Event(len(events) + 1, event_id, stage, encoded, previous, "")
        digest = _digest(tenant, mission, header[0], event)
        event = Event(event.sequence, event_id, stage, encoded, previous, digest)
        self._written(
            db.execute(
                "INSERT INTO events VALUES (?,?,?,?,?,?,?,?)",
                (tenant, mission, event.sequence, event_id, stage.value, encoded, previous, digest),
            )
        )
        self._written(
            db.execute(
                "UPDATE missions SET last_seq=?,last_hash=? WHERE tenant=? AND mission=?",
                (event.sequence, digest, tenant, mission),
            )
        )
        self._flush_deferred_checks(db)
        if (
            self._header(db, tenant, mission) != (header[0], header[1], event.sequence, digest)
            or self._history(db, tenant, mission) != [*events, event]
            or self._pending(db, tenant, mission)
        ):
            raise LedgerCorruption("event append was not confirmed")
        return event
