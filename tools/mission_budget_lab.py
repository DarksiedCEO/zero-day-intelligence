"""Unintegrated, synthetic-only SQLite monetary reservation owner."""

from __future__ import annotations

import json
import os
import secrets
import sqlite3
import stat
from collections.abc import Callable, Iterator, Sequence
from contextlib import closing, contextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal

from pydantic import Field, TypeAdapter, model_validator

from zero_day.contracts import Identifier, StrictModel
from zero_day.temporal import LosslessAwareDatetime, instant_microseconds

MAX_ATTEMPTS = 1_024
MAX_EVENT_BYTES = 4_096
type Tier = Literal["micro", "standard", "advanced", "deep"]
CEILINGS: dict[Tier, int] = {
    "micro": 500_000, "standard": 5_000_000, "advanced": 25_000_000, "deep": 100_000_000,
}
type Micros = Annotated[int, Field(ge=0, le=100_000_000)]
type Digest = Annotated[str, Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")]
type Phase = Literal["RESERVED", "CLAIMED_HELD", "RELEASED_UNSENT", "SETTLED"]


class BudgetDenied(ValueError):
    """Missing authority, capacity or admissible clock."""


class BudgetConflict(ValueError):
    """The scoped operation or requested transition conflicts with existing records."""


class BudgetCorrupt(ValueError):
    """Schema, persisted decisions or post-write acknowledgement did not verify."""


class BudgetUncertain(RuntimeError):
    """Commit or its independent confirmation was uncertain. Recover by the original key."""


class Role(StrEnum):
    CONFIGURE = "CONFIGURE"
    WORK = "WORK"
    RECONCILE = "RECONCILE"
    READ = "READ"


class Scope(StrictModel):
    mode: Literal["OFFLINE_SIMULATION"]
    ledger_id: Identifier
    tenant_id: Identifier
    mission_id: Identifier
    definition_sha256: Digest


class Grant(StrictModel):
    scope: Scope
    role: Role
    expires_at: LosslessAwareDatetime


class Request(StrictModel):
    operation_key: Identifier
    request_sha256: Digest
    maximum_micro_usd: Annotated[int, Field(gt=0, le=100_000_000)]
    tariff_id: Literal["synthetic-v1"]
    adapter_id: Literal["counter-v1"]


class Cost(StrictModel):
    actual_micro_usd: Micros
    record_id: Identifier
    evidence_sha256: Digest


class _Configure(StrictModel):
    kind: Literal["configure"] = "configure"
    tier: Tier
    cap: Micros

    @model_validator(mode="after")
    def bounded_cap(self) -> _Configure:
        if self.cap > CEILINGS[self.tier]:
            raise ValueError("synthetic cap exceeds the proposed tier ceiling")
        return self


class _Transition(StrictModel):
    kind: Literal["reserve", "claim", "release"]
    request: Request


class _Settle(StrictModel):
    kind: Literal["settle"] = "settle"
    request: Request
    cost: Cost


type Command = Annotated[_Configure | _Transition | _Settle, Field(discriminator="kind")]


class _Decision(StrictModel):
    write_id: Digest
    scope: Scope
    at: LosslessAwareDatetime
    command: Command


def _wire(decision: _Decision) -> bytes:
    return json.dumps(decision.model_dump(mode="json"), sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("ascii")


@dataclass(frozen=True, slots=True)
class Configuration:
    scope: Scope
    tier: Tier
    cap: int
    configured_at: datetime


@dataclass(frozen=True, slots=True)
class Balance:
    scope: Scope
    tier: Tier
    cap: int
    held: int
    spent: int

    @property
    def available(self) -> int:
        return self.cap - self.held - self.spent


@dataclass(frozen=True, slots=True)
class Attempt:
    scope: Scope
    request: Request
    state: Phase
    reserved_at: datetime
    claimed_at: datetime | None = None
    closed_at: datetime | None = None
    cost: Cost | None = None


@dataclass(frozen=True, slots=True)
class Claim:
    attempt: Attempt
    fresh: bool


@dataclass
class _State:
    scope: Scope
    config: Configuration | None = None
    attempts: dict[str, Attempt] = field(default_factory=dict)
    held: int = 0
    spent: int = 0
    last_at: datetime | None = None
    write_ids: set[str] = field(default_factory=set)

    def time_decreased(self, at: datetime) -> bool:
        return self.last_at is not None and (
            instant_microseconds(at) < instant_microseconds(self.last_at)
        )

    def balance(self) -> Balance:
        if self.config is None:
            raise BudgetDenied("no mission cap is configured")
        return Balance(self.scope, self.config.tier, self.config.cap, self.held, self.spent)

    def apply(self, command: Command, at: datetime) -> bool:
        """Return whether the command is a fresh decision. Mutates only local replay state."""
        if isinstance(command, _Configure):
            if self.config is not None:
                if (self.config.tier, self.config.cap) != (command.tier, command.cap):
                    raise BudgetConflict("mission cap is immutable")
                return False
            self.config = Configuration(self.scope, command.tier, command.cap, at)
            return True
        balance = self.balance()
        request = command.request
        previous = self.attempts.get(request.operation_key)
        if previous is not None and previous.request != request:
            raise BudgetConflict("operation key is already bound to a different request")
        if command.kind == "reserve":
            if previous is not None:
                return False
            if len(self.attempts) >= MAX_ATTEMPTS or request.maximum_micro_usd > balance.available:
                raise BudgetDenied("mission budget exhausted")
            current = Attempt(self.scope, request, "RESERVED", at)
            self.held += request.maximum_micro_usd
        elif previous is None:
            raise BudgetConflict("reservation required")
        elif command.kind == "claim":
            if previous.state == "RELEASED_UNSENT":
                raise BudgetConflict("released reservation cannot dispatch")
            if previous.state != "RESERVED":
                return False
            current = replace(previous, state="CLAIMED_HELD", claimed_at=at)
        elif command.kind == "release":
            if previous.state == "RELEASED_UNSENT":
                return False
            if previous.state != "RESERVED":
                raise BudgetConflict("claimed reservation cannot be released as unsent")
            current = replace(previous, state="RELEASED_UNSENT", closed_at=at)
            self.held -= request.maximum_micro_usd
        elif isinstance(command, _Settle):
            cost = command.cost
            if previous.state == "SETTLED":
                if previous.cost != cost:
                    raise BudgetConflict("settlement already recorded with different evidence")
                return False
            if previous.state != "CLAIMED_HELD":
                raise BudgetConflict("settlement requires an existing dispatch claim")
            if cost.actual_micro_usd > request.maximum_micro_usd:
                raise BudgetConflict("cost exceeds amount held for this request")
            current = replace(previous, state="SETTLED", closed_at=at, cost=cost)
            self.held -= request.maximum_micro_usd
            self.spent += cost.actual_micro_usd
        else:
            raise BudgetCorrupt("unexpected budget decision")
        self.attempts[request.operation_key] = current
        return True


_HEADER = """CREATE TABLE budget_store (
    version INTEGER NOT NULL PRIMARY KEY CHECK(version=2), ledger_id TEXT NOT NULL,
    generation TEXT NOT NULL
)"""
_EVENTS = """CREATE TABLE budget_event (
    tenant TEXT NOT NULL, mission TEXT NOT NULL, seq INTEGER NOT NULL CHECK(seq>0),
    payload BLOB NOT NULL CHECK(typeof(payload)='blob' AND length(payload) BETWEEN 1 AND 4096),
    cost_id TEXT, PRIMARY KEY(tenant,mission,seq), UNIQUE(tenant,cost_id)
)"""
type Row = tuple[int, bytes, str | None]
_KEY = TypeAdapter(Identifier)


def _checked[T: StrictModel](cls: type[T], item: T) -> T:
    if type(item) is not cls:
        raise ValueError(f"typed {cls.__name__} required")
    return cls.model_validate(item.model_dump(warnings="error"))


def _utc() -> datetime:
    return datetime.now(UTC)


class BudgetLedger:
    """Trusted host composition over an owner-provisioned, private laboratory directory."""

    def __init__(self, path: Path, scope: Scope, grants: Sequence[Grant], *,
                 clock: Callable[[], datetime] = _utc) -> None:
        self._scope = _checked(Scope, scope)
        self._path = Path(path).absolute()
        self._clock = clock
        self._grants: dict[Role, Grant] = {}
        for grant in grants:
            checked = _checked(Grant, grant)
            if checked.scope != self._scope or checked.role in self._grants:
                raise BudgetDenied("wrong scope or duplicate role for retained grant")
            self._grants[checked.role] = grant
        self._lock = Lock()
        self._dispatches = 0

    @property
    def synthetic_dispatches(self) -> int:
        with self._lock:
            return self._dispatches

    def _authorize(self, grant: Grant, role: Role) -> datetime:
        if type(grant) is not Grant or self._grants.get(role) is not grant:
            raise BudgetDenied("retained scoped role required")
        checked = _checked(Grant, grant)
        now = self._clock()
        if (checked.scope != self._scope or checked.role != role
                or instant_microseconds(now) >= instant_microseconds(checked.expires_at)):
            raise BudgetDenied("authority has expired or no longer matches scope")
        return now

    def _connect(self) -> sqlite3.Connection:
        info = self._path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600):
            raise BudgetDenied("private regular laboratory database required")
        return sqlite3.connect(self._path.as_uri() + "?mode=rw", uri=True,
                               isolation_level=None, timeout=1.0)

    @contextmanager
    def _transaction(self, grant: Grant, role: Role, *, creating: bool = False
                     ) -> Iterator[sqlite3.Connection]:
        self._authorize(grant, role)
        with closing(self._connect()) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN IMMEDIATE")
            self._authorize(grant, role)
            if not creating:
                self._validate_store(db)
            yield db
            try:
                db.commit()
                if db.in_transaction:
                    raise BudgetUncertain("commit returned with the write transaction still open")
            except sqlite3.Error as exc:
                raise BudgetUncertain("commit response uncertain; inspect original key") from exc

    def initialize(self, grant: Grant) -> None:
        self._authorize(grant, Role.CONFIGURE)
        fd = os.open(self._path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            os.fchmod(fd, 0o600)
        finally:
            os.close(fd)
        # Keep even a partially initialized fresh file for inspection. Never adopt or overwrite it.
        generation = secrets.token_hex(32)
        with self._transaction(grant, Role.CONFIGURE, creating=True) as db:
            db.execute(_HEADER)
            db.execute(_EVENTS)
            db.execute("INSERT INTO budget_store VALUES (2,?,?)",
                       (self._scope.ledger_id, generation))
            self._validate_store(db, generation)
        with self._committed_view(grant, Role.CONFIGURE, generation):
            pass

    @contextmanager
    def _committed_view(self, grant: Grant, role: Role,
                        generation: str) -> Iterator[sqlite3.Connection]:
        """A new connection sees durable writes. Hold its lock through local acknowledgement."""
        self._authorize(grant, role)
        try:
            with closing(self._connect()) as db:
                db.execute("PRAGMA trusted_schema=OFF")
                db.execute("BEGIN IMMEDIATE")
                self._authorize(grant, role)
                self._validate_store(db, generation)
                yield db
        except (sqlite3.Error, OSError, BudgetCorrupt, BudgetConflict) as exc:
            raise BudgetUncertain("durable budget decision could not be confirmed") from exc

    def _validate_store(self, db: sqlite3.Connection, generation: str | None = None) -> str:
        # Compare the bounded user-object set as well as SQLite-managed uniqueness declarations.
        shapes = db.execute(
            "SELECT count(*), coalesce(sum((type='table' AND name='budget_store' AND sql=?) "
            "OR (type='table' AND name='budget_event' AND sql=?)),0) "
            "FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*'", (_HEADER, _EVENTS)
        ).fetchone()
        if shapes != (2, 2):
            raise BudgetCorrupt("unexpected budget schema")
        header = db.execute(
            "SELECT CASE WHEN version=2 AND ledger_id=? AND typeof(generation)='text' "
            "AND length(CAST(generation AS BLOB))=64 AND generation NOT GLOB '*[^0-9a-f]*' "
            "THEN generation END FROM budget_store LIMIT 2", (self._scope.ledger_id,)
        ).fetchall()
        if len(header) != 1 or type(header[0][0]) is not str:
            raise BudgetCorrupt("unexpected store identity or format")
        actual: str = header[0][0]
        if generation is not None and actual != generation:
            raise BudgetCorrupt("store generation changed")
        return actual

    def _rows(self, db: sqlite3.Connection) -> list[Row]:
        scope = (self._scope.tenant_id, self._scope.mission_id)
        limit = 1 + MAX_ATTEMPTS * 3
        metadata = db.execute(
            "SELECT CASE WHEN typeof(seq)='integer' THEN seq END, typeof(seq), "
            "typeof(payload), length(payload), typeof(cost_id), "
            "length(CAST(cost_id AS BLOB)) FROM budget_event WHERE tenant=? AND mission=? "
            "ORDER BY seq LIMIT ?", (*scope, limit + 1)
        ).fetchall()
        if len(metadata) > limit:
            raise BudgetCorrupt("too many mission budget decisions")
        for index, meta in enumerate(metadata, 1):
            seq, seq_type, payload_type, size, cost_type, cost_size = meta
            if (seq_type != "integer" or seq != index or payload_type != "blob"
                    or not 1 <= size <= MAX_EVENT_BYTES or not (
                        cost_type == "null" or cost_type == "text" and 1 <= cost_size <= 64
                    )):
                raise BudgetCorrupt("invalid budget row metadata")
        rows = db.execute(
            "SELECT seq, payload, cost_id FROM budget_event WHERE tenant=? AND mission=? "
            "ORDER BY seq LIMIT ?", (*scope, limit)
        ).fetchall()
        if len(rows) != len(metadata):
            raise BudgetCorrupt("budget row readback changed")
        return rows

    def _load(self, db: sqlite3.Connection) -> tuple[_State, list[Row]]:
        rows = self._rows(db)
        state = _State(self._scope)
        for seq, body, cost_id in rows:
            try:
                event = _Decision.model_validate_json(body)
            except ValueError as exc:
                raise BudgetCorrupt("invalid stored budget decision") from exc
            if event.write_id in state.write_ids:
                raise BudgetCorrupt("duplicate budget decision identity")
            state.write_ids.add(event.write_id)
            if _wire(event) != body or self._cost_id(event.command) != cost_id:
                raise BudgetCorrupt("noncanonical budget decision")
            if event.scope != self._scope:
                if seq == 1 and event.scope.model_copy(update={
                    "definition_sha256": self._scope.definition_sha256
                }) == self._scope:
                    raise BudgetConflict("mission already bound to a different definition")
                raise BudgetCorrupt("stored decision scope differs")
            if state.time_decreased(event.at):
                raise BudgetCorrupt("stored decision clock decreased")
            try:
                changed = state.apply(event.command, event.at)
            except (BudgetDenied, BudgetConflict) as exc:
                raise BudgetCorrupt("inconsistent stored budget decision") from exc
            if not changed:
                raise BudgetCorrupt("replayed duplicate decision")
            state.last_at = event.at
        return state, rows

    @staticmethod
    def _cost_id(command: Command) -> str | None:
        return command.cost.record_id if isinstance(command, _Settle) else None

    def _decide(self, grant: Grant, role: Role, command: Command) -> tuple[_State, bool]:
        with self._transaction(grant, role) as db:
            state, before = self._load(db)
            now = self._authorize(grant, role)
            fresh = state.apply(command, now)
            if fresh:
                generation = self._validate_store(db)
                if state.time_decreased(now):
                    raise BudgetDenied("budget decision clock decreased")
                write_id = secrets.token_hex(32)
                if write_id in state.write_ids:
                    raise BudgetConflict("fresh budget decision identity required")
                wire = _wire(_Decision(write_id=write_id, scope=self._scope, at=now,
                                       command=command))
                cost_id = self._cost_id(command)
                seq = len(before) + 1
                if cost_id is not None and db.execute(
                    "SELECT 1 FROM budget_event WHERE tenant=? AND cost_id=?",
                    (self._scope.tenant_id, cost_id)
                ).fetchone():
                    raise BudgetConflict("cost record already charged in this tenant")
                cursor = db.execute(
                    "INSERT INTO budget_event(tenant, mission, seq, payload, cost_id) "
                    "VALUES (?,?,?,?,?)",
                    (self._scope.tenant_id, self._scope.mission_id, seq, wire, cost_id)
                )
                expected = [*before, (seq, wire, cost_id)]
                if cursor.rowcount != 1 or self._rows(db) != expected:
                    raise BudgetCorrupt("budget decision write or readback failed")
                self._validate_store(db, generation)
            self._authorize(grant, role)
        if not fresh:
            return state, False
        with self._committed_view(grant, role, generation) as confirmed:
            current, rows = self._load(confirmed)
            if rows[:len(expected)] != expected:
                raise BudgetUncertain("committed history lacks this exact budget decision")
            self._authorize(grant, role)
            if command.kind == "claim":
                if current.attempts[command.request.operation_key].state != "CLAIMED_HELD":
                    return current, False
                # The injected clock may observe the public counter. Never call
                # a host callback while holding its non-reentrant lock.
                self._authorize(grant, role)
                with self._lock:
                    self._dispatches += 1
            return state, True

    def configure(self, grant: Grant, tier: Tier, cap: int) -> Configuration:
        state, _ = self._decide(grant, Role.CONFIGURE, _Configure(tier=tier, cap=cap))
        assert state.config is not None
        return state.config

    def reserve(self, grant: Grant, request: Request) -> Attempt:
        command = _Transition(kind="reserve", request=_checked(Request, request))
        state, _ = self._decide(grant, Role.WORK, command)
        return state.attempts[command.request.operation_key]

    def release(self, grant: Grant, request: Request) -> Attempt:
        command = _Transition(kind="release", request=_checked(Request, request))
        state, _ = self._decide(grant, Role.WORK, command)
        return state.attempts[command.request.operation_key]

    def claim(self, grant: Grant, request: Request) -> Claim:
        command = _Transition(kind="claim", request=_checked(Request, request))
        state, fresh = self._decide(grant, Role.WORK, command)
        return Claim(state.attempts[command.request.operation_key], fresh)

    def settle(self, grant: Grant, request: Request, cost: Cost) -> Attempt:
        command = _Settle(request=_checked(Request, request), cost=_checked(Cost, cost))
        state, _ = self._decide(grant, Role.RECONCILE, command)
        return state.attempts[command.request.operation_key]

    def balance(self, grant: Grant) -> Balance:
        with self._transaction(grant, Role.READ) as db:
            state, _ = self._load(db)
            self._authorize(grant, Role.READ)
            return state.balance()

    def attempt(self, grant: Grant, key: str) -> Attempt | None:
        key = _KEY.validate_python(key, strict=True)
        with self._transaction(grant, Role.READ) as db:
            state, _ = self._load(db)
            state.balance()
            self._authorize(grant, Role.READ)
            return state.attempts.get(key)
