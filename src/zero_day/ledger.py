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
import stat
from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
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
MAX_STEPS = 32
MAX_PAYLOAD_BYTES = 1_048_576
MAX_STAGE_BYTES = max(len(stage.value) for stage in Stage)
DIGEST = re.compile(r"[a-f0-9]{64}\Z", re.ASCII)
ZERO = "0" * 64
IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,64}\Z", re.ASCII)

_SCHEMA_DDL = (
    """CREATE TABLE IF NOT EXISTS missions (
        tenant TEXT NOT NULL, mission TEXT NOT NULL, definition TEXT NOT NULL,
        max_steps INTEGER NOT NULL, last_seq INTEGER NOT NULL DEFAULT 0,
        last_hash TEXT NOT NULL, PRIMARY KEY(tenant,mission))""",
    """CREATE TABLE IF NOT EXISTS events (
        tenant TEXT NOT NULL, mission TEXT NOT NULL, seq INTEGER NOT NULL,
        event_id TEXT NOT NULL, stage TEXT NOT NULL, payload TEXT NOT NULL,
        previous_hash TEXT NOT NULL, hash TEXT NOT NULL,
        PRIMARY KEY(tenant,mission,seq), UNIQUE(tenant,mission,event_id),
        FOREIGN KEY(tenant,mission) REFERENCES missions(tenant,mission))""",
    """CREATE TABLE IF NOT EXISTS pending (
        tenant TEXT NOT NULL, mission TEXT NOT NULL, event_id TEXT NOT NULL,
        stage TEXT NOT NULL, PRIMARY KEY(tenant,mission),
        UNIQUE(tenant,mission,event_id),
        FOREIGN KEY(tenant,mission) REFERENCES missions(tenant,mission))""",
)
_LEDGER_TABLES = ("missions", "events", "pending")


def _sqlite_shape(db: LedgerConnection, cap: int) -> tuple[Any, ...]:
    """Read a bounded manifest of only objects that can change ledger semantics."""
    objects = db.execute(
        "SELECT type,name,tbl_name,"
        "substr(sql,1,8193) "
        "FROM sqlite_schema WHERE name IN ('missions','events','pending') "
        "OR tbl_name IN ('missions','events','pending') LIMIT ?",
        (cap,),
    ).fetchall()
    if len(objects) >= cap:
        raise LedgerCorruption("unexpected laboratory ledger schema")
    normalized = []
    for kind, name, table, definition in objects:
        if definition is not None:
            if type(definition) is not str:
                raise LedgerCorruption("unexpected laboratory ledger schema")
            definition = " ".join(definition.split())
        normalized.append((kind, name, table, definition))
    result: list[Any] = [tuple(sorted(normalized))]
    for name in _LEDGER_TABLES:
        columns = db.execute(
            'SELECT cid,name,type,"notnull",substr(dflt_value,1,8193),pk,hidden '
            "FROM pragma_table_xinfo(?) LIMIT 9", (name,),
        ).fetchall()
        indexes = tuple(db.execute(
            'SELECT seq,name,"unique",origin,partial FROM pragma_index_list(?) LIMIT 4',
            (name,),
        ).fetchall())
        foreign = db.execute(
            "SELECT id,seq,\"table\",\"from\",\"to\",on_update,on_delete,\"match\" "
            "FROM pragma_foreign_key_list(?) LIMIT 3", (name,),
        ).fetchall()
        if len(columns) >= 9 or len(indexes) >= 4 or len(foreign) >= 3:
            raise LedgerCorruption("unexpected laboratory ledger schema")
        result.append(tuple(columns))
        result.append(indexes)
        result.append(tuple(foreign))
        for _, index_name, *_ in indexes:
            if type(index_name) is not str or not re.fullmatch(
                r"sqlite_autoindex_" + name + r"_[0-9]+", index_name, re.ASCII
            ):
                raise LedgerCorruption("unexpected laboratory ledger index")
            details = db.execute(
                "SELECT seqno,cid,name,\"desc\",coll,\"key\" "
                "FROM pragma_index_xinfo(?) LIMIT 5", (index_name,),
            ).fetchall()
            if len(details) >= 5:
                raise LedgerCorruption("unexpected laboratory ledger index")
            result.append(tuple(details))
    return tuple(result)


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


def _sqlite_text(value: bytes) -> str:
    try:
        return value.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise LedgerCorruption("invalid stored text encoding") from exc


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

    def _text_bytes(self, column: str) -> str:
        """SQL fragments here take only fixed ledger column names, never request data."""
        if self.backend != "sqlite-laboratory":
            raise LedgerConflict("ledger byte-length projection unavailable")
        # Canonical JSON, identifiers and hashes are printable ASCII. SQLite stores
        # text in the database encoding, which can also be UTF-16 in an existing file.
        # On SQLite 3.43+, octet_length(column) can read the stored byte count
        # directly from record metadata. Older SQLite versions use the same file encoding.
        physical = (
            f"octet_length({column})"
            if sqlite3.sqlite_version_info >= (3, 43, 0)
            else f"length(CAST({column} AS BLOB))"
        )
        return (
            f"CASE WHEN typeof({column})='text' THEN CASE "
            f"WHEN length(CAST('x' AS BLOB))=1 THEN {physical} "
            f"WHEN {physical} <= {2 * MAX_PAYLOAD_BYTES} "
            f"AND instr({column},char(0))=0 AND {column} NOT GLOB '*[^ -~]*' "
            f"THEN {physical}/2 END END"
        )

    def _bounded_integer(self, column: str, minimum: int) -> str:
        return (
            f"CASE WHEN typeof({column})='integer' AND {column} BETWEEN {minimum} "
            f"AND {MAX_STEPS} THEN {column} END"
        )

    def _bounded_text(self, column: str, maximum: int) -> str:
        return f"CASE WHEN {self._text_bytes(column)} BETWEEN 1 AND {maximum} THEN {column} END"

    def _header(
        self, db: LedgerConnection, tenant: str, mission: str
    ) -> tuple[str, int, int, str] | None:
        # SQL guards the scalar transfer even when a damaged SQLite integer contains a blob.
        fields = ",".join(
            (
                self._bounded_text("definition", 64),
                self._bounded_integer("max_steps", 1),
                self._bounded_integer("last_seq", 0),
                self._bounded_text("last_hash", 64),
            )
        )
        rows = db.execute(
            f"SELECT {fields} FROM missions WHERE tenant=? AND mission=? LIMIT 2",  # noqa: S608
            (tenant, mission),
        ).fetchall()
        if not rows:
            return None
        if len(rows) != 1 or type(rows[0]) is not tuple or len(rows[0]) != 4:
            raise LedgerCorruption("invalid mission header")
        definition, maximum, count, head = rows[0]
        if (
            type(maximum) is not int
            or not 1 <= maximum <= MAX_STEPS
            or type(count) is not int
            or not 0 <= count <= maximum
            or type(definition) is not str
            or not DIGEST.fullmatch(definition)
            or type(head) is not str
            or not DIGEST.fullmatch(head)
            or (count == 0 and head != ZERO)
        ):
            raise LedgerCorruption("invalid mission header")
        return definition, maximum, count, head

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
            directory_info = os.fstat(directory_fd)
            if (
                not stat.S_ISDIR(directory_info.st_mode)
                or directory_info.st_uid != os.getuid()
                or stat.S_IMODE(directory_info.st_mode) != 0o700
            ):
                raise LedgerConflict("private mission lock directory required")
            name = hashlib.sha256(canonical([tenant, mission]).encode()).hexdigest() + ".lock"
            lock_fd = os.open(
                name,
                os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK,
                0o600,
                dir_fd=directory_fd,
            )
            lock_info = os.fstat(lock_fd)
            if (
                not stat.S_ISREG(lock_info.st_mode)
                or lock_info.st_uid != os.getuid()
                or lock_info.st_nlink != 1
                or stat.S_IMODE(lock_info.st_mode) != 0o600
            ):
                raise LedgerConflict("private regular mission lock file required")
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
        self.path = path.absolute()
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        except FileExistsError:
            pass
        else:
            try:
                os.fchmod(fd, 0o600)
            finally:
                os.close(fd)
        try:
            with closing(sqlite3.connect(":memory:")) as canonical:
                for ddl in _SCHEMA_DDL:
                    canonical.execute(ddl)
                expected = _sqlite_shape(canonical, 9)
            with self._db() as db:
                present = db.execute(
                    "SELECT name FROM sqlite_schema "
                    "WHERE name IN ('missions','events','pending') LIMIT 4"
                ).fetchall()
                if present and len(present) != 3:
                    raise LedgerCorruption("incomplete laboratory ledger schema")
                for ddl in _SCHEMA_DDL:
                    db.execute(ddl)
                if _sqlite_shape(db, len(expected[0]) + 1) != expected:
                    raise LedgerCorruption("unexpected laboratory ledger schema")
        except sqlite3.DatabaseError as exc:
            raise LedgerCorruption("laboratory ledger schema unavailable") from exc

    @contextmanager
    def _db(self) -> Iterator[LedgerConnection]:
        try:
            info = self.path.lstat()
        except FileNotFoundError:
            raise LedgerConflict("private regular laboratory ledger required") from None
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o600
        ):
            raise LedgerConflict("private regular laboratory ledger required")
        db = sqlite3.connect(
            self.path.absolute().as_uri() + "?mode=rw", uri=True, timeout=5, isolation_level=None
        )
        db.text_factory = _sqlite_text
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
        if type(max_steps) is not int or not 1 <= max_steps <= MAX_STEPS:
            raise ValueError("max_steps must be an integer in 1..32")
        with self._db() as db:
            existing = self._header(db, tenant, mission)
            if existing is not None:
                if existing[:2] != (definition_sha256, max_steps):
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
        _, maximum, count, head = header
        columns = ",".join(
            (
                self._bounded_integer("seq", 1),
                self._bounded_text("event_id", 64),
                self._bounded_text("stage", MAX_STAGE_BYTES),
                self._bounded_text("previous_hash", 64),
                self._bounded_text("hash", 64),
            )
        )
        payload_bytes = self._text_bytes("payload")
        selection = " FROM events WHERE tenant=? AND mission=? ORDER BY seq LIMIT ?"
        params = (tenant, mission, count + 1)
        metadata = db.execute(
            "SELECT " + columns + "," + payload_bytes + selection, params
        ).fetchall()
        if len(metadata) != count:
            raise LedgerCorruption("mission event count differs from header")

        previous = ZERO
        previous_stage: Stage | None = None
        ids: set[str] = set()
        for index, row in enumerate(metadata, 1):
            if type(row) is not tuple or len(row) != 6:
                raise LedgerCorruption("invalid event metadata")
            seq, event_id, stage, predecessor, digest, size = row
            if (
                type(seq) is not int
                or seq != index
                or type(event_id) is not str
                or not IDENTIFIER.fullmatch(event_id)
                or event_id in ids
                or type(stage) is not str
                or type(predecessor) is not str
                or predecessor != previous
                or type(digest) is not str
                or not DIGEST.fullmatch(digest)
                or type(size) is not int
                or not 1 <= size <= MAX_PAYLOAD_BYTES
            ):
                raise LedgerCorruption("invalid event metadata")
            try:
                current_stage = Stage(stage)
                self._transition(previous_stage, current_stage)
            except ValueError as exc:
                raise LedgerCorruption("invalid event transition") from exc
            ids.add(event_id)
            previous, previous_stage = digest, current_stage

        if previous != head:
            raise LedgerCorruption("mission head does not match event metadata")
        pending = self._pending(db, tenant, mission)
        if len(metadata) + len(pending) > maximum:
            raise LedgerCorruption("mission head or budget does not match history")
        if pending:
            event_id, stage = pending[0]
            try:
                if event_id in ids:
                    raise ValueError("completed reservation")
                self._transition(previous_stage, stage)
            except ValueError as exc:
                raise LedgerCorruption("invalid pending execution") from exc
        if not metadata:
            return []

        # One checked size per contiguous seq. A changed size or unexpected seq yields
        # NULL; fixed-size scalars are independently bounded in this second statement.
        cases = " ".join(f"WHEN {n} THEN CAST(? AS INTEGER)" for n in range(1, count + 1))
        projection = f"CASE WHEN {payload_bytes} = (CASE seq {cases} END) THEN payload END"
        rows = db.execute(
            "SELECT " + columns + "," + projection + selection,
            (*[row[-1] for row in metadata], *params),
        ).fetchall()
        if len(rows) != count:
            raise LedgerCorruption("event count changed during readback")
        events: list[Event] = []
        for row, checked in zip(rows, metadata, strict=True):
            if (
                type(row) is not tuple
                or len(row) != 6
                or type(row[0]) is not int
                or row[:5] != checked[:5]
                or type(row[5]) is not str
            ):
                raise LedgerCorruption("event changed during readback")
            try:
                if len(row[5].encode()) != checked[5]:
                    raise ValueError("event size changed")
                event = Event(row[0], row[1], Stage(row[2]), row[5], row[3], row[4])
                if canonical(json.loads(event.payload_json)) != event.payload_json:
                    raise ValueError("noncanonical payload")
                if _digest(tenant, mission, header[0], event) != event.sha256:
                    raise ValueError("hash mismatch")
            except (ValueError, TypeError, RecursionError) as exc:
                raise LedgerCorruption("invalid event history") from exc
            events.append(event)
        return events

    def _pending(self, db: LedgerConnection, tenant: str, mission: str) -> list[tuple[str, Stage]]:
        fields = ",".join(
            (self._bounded_text("event_id", 64), self._bounded_text("stage", MAX_STAGE_BYTES))
        )
        rows = db.execute(
            f"SELECT {fields} FROM pending WHERE tenant=? AND mission=? LIMIT 2",  # noqa: S608
            (tenant, mission),
        ).fetchall()
        if not rows:
            return []
        if len(rows) != 1 or type(rows[0]) is not tuple or len(rows[0]) != 2:
            raise LedgerCorruption("invalid pending execution")
        event_id, stage = rows[0]
        if (
            type(event_id) is not str
            or not IDENTIFIER.fullmatch(event_id)
            or type(stage) is not str
            or stage not in ORDER[1:]
        ):
            raise LedgerCorruption("invalid pending execution")
        return [(event_id, Stage(stage))]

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
            header = self._header(db, tenant, mission)
            assert header is not None
            if len(events) + len(pending) >= header[1]:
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
        if len(encoded.encode()) > MAX_PAYLOAD_BYTES:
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
        header = self._header(db, tenant, mission)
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
