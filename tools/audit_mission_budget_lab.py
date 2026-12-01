"""Read-only, second-implementation audit of closed public synthetic budget snapshots."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import stat
from collections import defaultdict
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

MAX_SNAPSHOT = 32 * 1024 * 1024
MAX_EXPORT = 32 * 1024 * 1024
MAX_ROWS = 4096
MAX_MISSIONS = 64
MAX_MISSION_ROWS = 3073
MAX_OPERATIONS = 1024
MAX_BODY = 4096
CEILINGS = {"micro": 500_000, "standard": 5_000_000, "advanced": 25_000_000, "deep": 100_000_000}
type Id = Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]
type Sha = Annotated[str, Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")]
type Amount = Annotated[int, Field(ge=0, le=100_000_000)]
type OperationCount = Annotated[int, Field(ge=0, le=MAX_OPERATIONS)]
type One = Annotated[int, Field(ge=1, le=1)]
type At = Annotated[str, Field(min_length=20, max_length=32)]


class AuditRejected(ValueError):
    """The capture, schema, history or export did not verify."""


class OutsideAuditProfile(AuditRejected):
    """This bounded reader cannot establish a complete result for this input."""


class _Model(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid", hide_input_in_errors=True)


class Producer(_Model):
    commit: Literal["2cf726f16d3fdfd261cf382f48f720b6496fb1a2"]
    tree: Literal["23e149c6854f37ab9f0bb75ee88e0ed0fb2cca6f"]
    blob: Literal["9e12e2e7fdf741bc5d4491b87ccd21e5209ed5cf"]
    sha256: Literal["ac066528b07552bda88f391fef65f331a8601bb72cef3e291941e6860a2dee25"]


class Scope(_Model):
    mode: Literal["OFFLINE_SIMULATION"]
    ledger_id: Id
    tenant_id: Id
    mission_id: Id
    definition_sha256: Sha


class Manifest(_Model):
    format_version: One
    capture_id: Id
    mode: Literal["QUIESCENT_SINGLE_FILE"]
    scope: Scope
    store_generation: Sha
    snapshot_bytes: Annotated[int, Field(ge=100, le=MAX_SNAPSHOT)]
    snapshot_sha256: Sha
    producer: Producer


class _Request(_Model):
    operation_key: Id
    maximum_micro_usd: Annotated[int, Field(ge=1, le=100_000_000)]
    tariff_id: Literal["synthetic-v1"]
    adapter_id: Literal["counter-v1"]
    request_sha256: Sha


class _Cost(_Model):
    actual_micro_usd: Amount
    record_id: Id
    evidence_sha256: Sha


class _Config(_Model):
    kind: Literal["configure"]
    tier: Literal["micro", "standard", "advanced", "deep"]
    cap: Amount


class _Work(_Model):
    kind: Literal["reserve", "claim", "release"]
    request: _Request


class _Bill(_Model):
    kind: Literal["settle"]
    request: _Request
    cost: _Cost


class _Event(_Model):
    scope: Scope
    at: At
    write_id: Sha
    command: Annotated[_Config | _Work | _Bill, Field(discriminator="kind")]


class ExportRow(_Model):
    seq: Annotated[int, Field(ge=1, le=MAX_MISSION_ROWS)]
    cost_id: Id | None
    payload_ascii: Annotated[str, Field(min_length=1, max_length=MAX_BODY)]


class Operation(_Model):
    request: _Request
    phase: Literal["RESERVED", "CLAIMED_HELD", "RELEASED_UNSENT", "SETTLED"]
    reserved_at: At
    claimed_at: At | None
    closed_at: At | None
    cost: _Cost | None


class Summary(_Model):
    tier: Literal["micro", "standard", "advanced", "deep"]
    cap: Amount
    spent: Amount
    held: Amount
    available: Amount
    reserves: OperationCount
    claims: OperationCount
    releases: OperationCount
    settlements: OperationCount
    unresolved_claims: OperationCount
    operations: Annotated[tuple[Operation, ...], Field(max_length=MAX_OPERATIONS)]


class TenantCoverage(_Model):
    tenant_id: Id
    missions: Annotated[int, Field(ge=1, le=MAX_MISSIONS)]
    events: Annotated[int, Field(ge=1, le=MAX_ROWS)]


class _Export(_Model):
    format_version: One
    purpose: Literal["OFFLINE_MISSION_BUDGET_HISTORY"]
    producer_profile: Literal["MATCHED_PINNED_FORMAT_2"]
    producer_execution_evidence: Literal["UNVERIFIED"]
    manifest: Manifest
    store_events: Annotated[int, Field(ge=1, le=MAX_ROWS)]
    store_missions: Annotated[int, Field(ge=1, le=MAX_MISSIONS)]
    declared_tenant_coverage: Annotated[tuple[TenantCoverage, ...],
                                      Field(min_length=1, max_length=MAX_MISSIONS)]
    rows: Annotated[tuple[ExportRow, ...], Field(min_length=1, max_length=MAX_MISSION_ROWS)]
    history_sha256: Sha
    summary: Summary


@dataclass(frozen=True, slots=True)
class SnapshotAudit:
    export_wire: bytes
    store_events: int
    store_missions: int
    tenant_coverage: tuple[TenantCoverage, ...]
    producer_profile_verified: Literal[True] = True
    producer_execution_evidence: Literal["UNVERIFIED"] = "UNVERIFIED"
    coverage: Literal["WHOLE_SNAPSHOT"] = "WHOLE_SNAPSHOT"


@dataclass(frozen=True, slots=True)
class MissionAudit:
    summary: Summary
    history_sha256: str
    declared_store_events: int
    declared_store_missions: int
    declared_tenant_coverage: tuple[TenantCoverage, ...]
    coverage: Literal["SELECTED_MISSION_ONLY"] = "SELECTED_MISSION_ONLY"
    producer_profile_verified: Literal[True] = True
    producer_execution_evidence: Literal["UNVERIFIED"] = "UNVERIFIED"


def _wire(model: _Model) -> bytes:
    return json.dumps(model.model_dump(mode="json"), sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("ascii")


def _decode[T: _Model](model: type[T], data: bytes, limit: int) -> T:
    if type(data) is not bytes or len(data) > limit:
        raise OutsideAuditProfile("bounded bytes required")
    if not data.startswith(b"{") or not data.endswith(b"}") or not data.isascii():
        raise AuditRejected("canonical ASCII object required")
    depth = tokens = 0
    quoted = escaped = False
    start = 0
    for i, char in enumerate(data):
        if quoted:
            if i - start > 2 * MAX_BODY + 2:
                raise OutsideAuditProfile("string exceeds audit parsing limit")
            if escaped:
                escaped = False
            elif char == 92:
                escaped = True
            elif char == 34:
                quoted = False
        elif char == 34:
            quoted, start = True, i
        elif char in b"{}[],:":
            tokens += 1
            depth += int(char in b"{[") - int(char in b"}]")
            if not 0 <= depth <= 16 or tokens > 160_000:
                raise OutsideAuditProfile("JSON structure exceeds audit parsing limit")
    try:
        value = model.model_validate_json(data)
    except ValidationError as exc:
        if exc.error_count() == 1:
            error = exc.errors(include_input=False, include_url=False)[0]
            if (error["type"] == "less_than_equal" and error["loc"] in (
                    ("snapshot_bytes",), ("manifest", "snapshot_bytes"))
                    and error.get("ctx", {}).get("le") == MAX_SNAPSHOT):
                raise OutsideAuditProfile("declared snapshot exceeds the byte limit") from exc
        raise AuditRejected("invalid audit wire structure") from exc
    # Re-encoding removes duplicate fields and noncanonical spellings; neither can compare equal.
    if _wire(value) != data:
        raise AuditRejected("noncanonical or ambiguous audit wire")
    return value


def _instant(value: str) -> int:
    try:
        dt = datetime.fromisoformat(value)
    except ValueError as exc:
        raise AuditRejected("invalid decision timestamp") from exc
    offset = dt.utcoffset()
    if offset is None or offset % timedelta(minutes=1):
        raise AuditRejected("decision requires a whole-minute UTC offset")
    if dt.isoformat().replace("+00:00", "Z") != value:
        raise AuditRejected("noncanonical decision timestamp")
    day_us = (dt.hour * 3600 + dt.minute * 60 + dt.second) * 1_000_000 + dt.microsecond
    return dt.toordinal() * 86_400_000_000 + day_us - offset // timedelta(microseconds=1)


def _snapshot_bytes(path: Path, capture: Manifest) -> bytes:
    def detached() -> None:
        if any(os.path.lexists(str(path) + s) for s in ("-wal", "-shm", "-journal")):
            raise AuditRejected("snapshot has a SQLite side file")

    detached()
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
                raise AuditRejected("snapshot must be a single-link regular file")
            if before.st_size > MAX_SNAPSHOT:
                raise OutsideAuditProfile("physical snapshot exceeds the byte limit")
            if before.st_size != capture.snapshot_bytes:
                raise AuditRejected("snapshot file size differs from manifest")
            with os.fdopen(fd, "rb", closefd=False) as stream:
                data = stream.read(before.st_size + 1)
            after = os.fstat(fd)
            named = os.stat(path, follow_symlinks=False)
        finally:
            os.close(fd)
    except OSError as exc:
        raise AuditRejected("snapshot is not an accessible regular capture") from exc
    detached()
    def identity(info: os.stat_result) -> tuple[int, ...]:
        return (info.st_dev, info.st_ino, info.st_size, info.st_nlink, info.st_mtime_ns,
                info.st_ctime_ns)
    if (identity(before) != identity(after) or identity(after) != identity(named)
            or len(data) != capture.snapshot_bytes or hashlib.sha256(data).hexdigest()
            != capture.snapshot_sha256):
        raise AuditRejected("snapshot changed or digest differs from manifest")
    if data[:16] != b"SQLite format 3\0" or data[18:20] != b"\x01\x01":
        raise AuditRejected("closed rollback-journal SQLite image required")
    page_bytes = int.from_bytes(data[16:18], "big")
    page_bytes = 65536 if page_bytes == 1 else page_bytes
    if (not 512 <= page_bytes <= 65536 or page_bytes & (page_bytes - 1)
            or int.from_bytes(data[28:32], "big") * page_bytes != len(data)):
        raise AuditRejected("SQLite header and physical image size disagree")
    return data


@contextmanager
def _open_image(image: bytes) -> Iterator[sqlite3.Connection]:
    if (not hasattr(sqlite3.Connection, "deserialize")
            or not hasattr(sqlite3.Connection, "setconfig")
            or not hasattr(sqlite3, "SQLITE_DBCONFIG_ENABLE_LOAD_EXTENSION")):
        raise OutsideAuditProfile("required SQLite memory audit capabilities are unavailable")
    try:
        with closing(sqlite3.connect(":memory:", isolation_level=None)) as db:
            db.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)
            db.setconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_LOAD_EXTENSION, False)
            db.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 65536)
            db.deserialize(image)
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            if (db.execute("PRAGMA query_only").fetchone() != (1,)
                    or db.execute("PRAGMA trusted_schema").fetchone() != (0,)
                    or db.getconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_LOAD_EXTENSION)
                    or not db.getconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE)):
                raise OutsideAuditProfile("read-only SQLite configuration unavailable")
            remaining = 20_000
            def interrupt() -> int:
                nonlocal remaining
                remaining -= 1
                return int(remaining <= 0)
            db.set_progress_handler(interrupt, 1000)
            yield db
    except UnicodeDecodeError as exc:
        raise AuditRejected("SQLite text is not valid UTF-8") from exc
    except sqlite3.NotSupportedError as exc:
        raise OutsideAuditProfile("SQLite build lacks the required audit settings") from exc
    except sqlite3.Error as exc:
        bounded_errors = (sqlite3.SQLITE_INTERRUPT, sqlite3.SQLITE_TOOBIG)
        if getattr(exc, "sqlite_errorcode", None) in bounded_errors:
            raise OutsideAuditProfile("SQLite audit operation exceeded limits") from exc
        raise AuditRejected("SQLite audit image or query failed") from exc


_SCHEMA = {
    ("table", "budget_event", "budget_event"):
        "0dbab43975e8b81d4460cb85f5812ba8a7ffcb28b98830039f2afa30102a459f",
    ("table", "budget_store", "budget_store"):
        "9a6688b75d5ae48dcac89da0940cfc4a7239573e0560b1b985183fe18c819841",
    ("index", "sqlite_autoindex_budget_event_1", "budget_event"): None,
    ("index", "sqlite_autoindex_budget_event_2", "budget_event"): None,
}


def _check_store(db: sqlite3.Connection, manifest: Manifest) -> None:
    schema = db.execute("SELECT type,name,tbl_name,sql FROM sqlite_schema LIMIT 7").fetchall()
    actual = {}
    stats = set()
    for kind, name, table, sql in schema:
        if kind == "table" and name == table and (name, sql) in {
            ("sqlite_stat1", "CREATE TABLE sqlite_stat1(tbl,idx,stat)"),
            ("sqlite_stat4", "CREATE TABLE sqlite_stat4(tbl,idx,neq,nlt,ndlt,sample)"),
        }:
            stats.add(name)
        elif sql is None or type(sql) is str:
            actual[(kind, name, table)] = hashlib.sha256(sql.encode()).hexdigest() if sql else None
        else:
            raise AuditRejected("invalid budget schema record")
    if actual != _SCHEMA or len(schema) != len(_SCHEMA) + len(stats):
        raise AuditRejected("unrecognized format 2 schema")
    if stats and "sqlite_stat1" not in stats:
        raise AuditRejected("incomplete SQLite statistics schema")
    header = db.execute("SELECT version=2 AND ledger_id=? AND generation=? "
                        "FROM budget_store NOT INDEXED LIMIT 2",
                        (manifest.scope.ledger_id, manifest.store_generation)).fetchall()
    if header != [(1,)]:
        raise AuditRejected("store generation, ledger or version differs")
    if stats:
        raise OutsideAuditProfile("SQLite ANALYZE statistics are outside this audit profile")


type Key = tuple[str, str]


def _read_rows(db: sqlite3.Connection) -> dict[Key, list[ExportRow]]:
    # No index is trusted as proof of uniqueness. Bound key lengths before fetching text.
    metadata = db.execute(
        "SELECT rowid, "
        "CASE WHEN typeof(tenant)='text' AND length(CAST(tenant AS BLOB)) BETWEEN 1 AND 64 "
        "THEN tenant END, "
        "CASE WHEN typeof(mission)='text' AND length(CAST(mission AS BLOB)) BETWEEN 1 AND 64 "
        "THEN mission END, CASE WHEN typeof(seq)='integer' THEN seq END, "
        "CASE WHEN typeof(payload)='blob' THEN length(payload) END, cost_id IS NULL, "
        "CASE WHEN typeof(cost_id)='text' AND length(CAST(cost_id AS BLOB)) BETWEEN 1 AND 64 "
        "THEN cost_id END FROM budget_event NOT INDEXED LIMIT ?", (MAX_ROWS + 1,)
    ).fetchall()
    if len(metadata) > MAX_ROWS:
        raise OutsideAuditProfile("store row cap exceeded")
    lookup: dict[int, tuple[Key, int, int, str | None]] = {}
    sequences: dict[Key, set[int]] = defaultdict(set)
    charges: set[tuple[str, str]] = set()
    for rowid, tenant, mission, seq, size, no_cost, cost in metadata:
        if (not isinstance(tenant, str) or not isinstance(mission, str)
                or not isinstance(seq, int) or not 1 <= seq <= MAX_MISSION_ROWS
                or not isinstance(size, int) or not 1 <= size <= MAX_BODY
                or not no_cost and not isinstance(cost, str)):
            raise AuditRejected("invalid budget row metadata")
        key = (tenant, mission)
        if seq in sequences[key]:
            raise AuditRejected("duplicate physical sequence")
        sequences[key].add(seq)
        if len(sequences) > MAX_MISSIONS:
            raise OutsideAuditProfile("mission count exceeds audit limit")
        if cost is not None:
            if (tenant, cost) in charges:
                raise AuditRejected("duplicate physical billing ID in tenant")
            charges.add((tenant, cost))
        lookup[rowid] = (key, seq, size, cost)
    if any(max(seqs) != len(seqs) for seqs in sequences.values()):
        raise AuditRejected("incomplete mission sequence")
    groups: dict[Key, list[ExportRow]] = defaultdict(list)
    for rowid, payload in db.execute("SELECT rowid,payload FROM budget_event NOT INDEXED LIMIT ?",
                                     (MAX_ROWS + 1,)):
        location = lookup.pop(rowid, None)
        if location is None:
            raise AuditRejected("row metadata changed")
        key, seq, size, cost = location
        if type(payload) is not bytes or len(payload) != size or not payload.isascii():
            raise AuditRejected("row body differs from verified metadata")
        groups[key].append(ExportRow(seq=seq, cost_id=cost, payload_ascii=payload.decode("ascii")))
    if lookup:
        raise AuditRejected("row missing after metadata check")
    for group in groups.values():
        group.sort(key=lambda row: row.seq)
    return groups


def _used(operation: Operation) -> int:
    if operation.cost is not None:
        return operation.cost.actual_micro_usd
    return 0 if operation.closed_at is not None else operation.request.maximum_micro_usd


def _summarize(rows: tuple[ExportRow, ...], ledger_id: str, key: Key) -> tuple[Scope, Summary]:
    if not 1 <= len(rows) <= MAX_MISSION_ROWS:
        raise OutsideAuditProfile("invalid selected mission length")
    scope: Scope | None = None
    config: _Config | None = None
    facts: dict[str, Operation] = {}
    nonces: set[str] = set()
    local_costs: set[str] = set()
    last: int | None = None
    for seq, row in enumerate(rows, 1):
        if not row.payload_ascii.isascii():
            raise AuditRejected("ASCII event required")
        event = _decode(_Event, row.payload_ascii.encode("ascii"), MAX_BODY)
        time = _instant(event.at)
        if row.seq != seq or last is not None and time < last or event.write_id in nonces:
            raise AuditRejected("noncontiguous row, reused nonce or decreasing time")
        last = time
        nonces.add(event.write_id)
        scope = event.scope if scope is None else scope
        if (event.scope != scope or scope.ledger_id != ledger_id
                or (scope.tenant_id, scope.mission_id) != key):
            raise AuditRejected("logical event scope differs")
        cmd = event.command
        if row.cost_id != (cmd.cost.record_id if isinstance(cmd, _Bill) else None):
            raise AuditRejected("physical cost ID differs from decision")
        if isinstance(cmd, _Config):
            if seq != 1 or cmd.cap > CEILINGS[cmd.tier]:
                raise AuditRejected("invalid initial cap")
            config = cmd
            continue
        if config is None:
            raise AuditRejected("mission has no initial configuration")
        req = cmd.request
        prior = facts.get(req.operation_key)
        if cmd.kind == "reserve":
            if prior is not None or len(facts) >= MAX_OPERATIONS:
                raise AuditRejected("duplicate reservation or operation bound exceeded")
            if req.maximum_micro_usd + sum(map(_used, facts.values())) > config.cap:
                raise AuditRejected("reservation exceeded capacity at its decision")
            facts[req.operation_key] = Operation(
                request=req, phase="RESERVED", reserved_at=event.at,
                claimed_at=None, closed_at=None, cost=None,
            )
        elif prior is None or prior.request != req:
            raise AuditRejected("transition has no matching original request")
        elif cmd.kind == "claim" and prior.phase == "RESERVED":
            facts[req.operation_key] = prior.model_copy(update={
                "phase": "CLAIMED_HELD", "claimed_at": event.at})
        elif cmd.kind == "release" and prior.phase == "RESERVED":
            facts[req.operation_key] = prior.model_copy(update={
                "phase": "RELEASED_UNSENT", "closed_at": event.at})
        elif isinstance(cmd, _Bill) and prior.phase == "CLAIMED_HELD":
            if (cmd.cost.actual_micro_usd > req.maximum_micro_usd
                    or cmd.cost.record_id in local_costs):
                raise AuditRejected("invalid settlement amount or reused record")
            local_costs.add(cmd.cost.record_id)
            facts[req.operation_key] = prior.model_copy(update={
                "phase": "SETTLED", "closed_at": event.at, "cost": cmd.cost})
        else:
            raise AuditRejected("invalid operation phase transition")
    if config is None or scope is None:
        raise AuditRejected("empty or unconfigured mission")
    spent = sum(op.cost.actual_micro_usd for op in facts.values() if op.cost is not None)
    held = sum(op.request.maximum_micro_usd for op in facts.values() if op.closed_at is None)
    return scope, Summary(
        cap=config.cap, tier=config.tier, spent=spent, held=held,
        available=config.cap - spent - held, reserves=len(facts),
        claims=sum(op.claimed_at is not None for op in facts.values()),
        releases=sum(op.phase == "RELEASED_UNSENT" for op in facts.values()),
        settlements=sum(op.cost is not None for op in facts.values()),
        unresolved_claims=sum(op.phase == "CLAIMED_HELD" for op in facts.values()),
        operations=tuple(facts.values()),
    )


def _history(manifest: Manifest, rows: tuple[ExportRow, ...]) -> str:
    h = hashlib.sha256(b"genesis-budget-audit-history-v1\0")
    def frame(data: bytes) -> None:
        h.update(len(data).to_bytes(4, "big"))
        h.update(data)
    frame(_wire(manifest.producer))
    frame(_wire(manifest.scope))
    frame(manifest.store_generation.encode("ascii"))
    for row in rows:
        frame(row.seq.to_bytes(4, "big"))
        frame(b"\0" if row.cost_id is None else b"\1" + row.cost_id.encode("ascii"))
        frame(row.payload_ascii.encode("ascii"))
    return h.hexdigest()


@contextmanager
def _public_dto_errors() -> Iterator[None]:
    try:
        yield
    except ValidationError as exc:
        raise AuditRejected("invalid typed audit data") from exc


@_public_dto_errors()
def audit_snapshot(path: Path, manifest_wire: bytes) -> SnapshotAudit:
    manifest = _decode(Manifest, manifest_wire, MAX_BODY)
    image = _snapshot_bytes(path, manifest)
    with _open_image(image) as db:
        _check_store(db, manifest)
        groups = _read_rows(db)
        if db.execute("PRAGMA quick_check(1)").fetchall() != [("ok",)]:
            raise AuditRejected("SQLite image failed structural check")
    key = (manifest.scope.tenant_id, manifest.scope.mission_id)
    if key not in groups:
        raise AuditRejected("selected mission absent")
    selected: Summary | None = None
    tenant_sizes: dict[str, list[int]] = defaultdict(list)
    for group, items in groups.items():
        scope, summary = _summarize(tuple(items), manifest.scope.ledger_id, group)
        tenant_sizes[group[0]].append(len(items))
        if group == key:
            if scope != manifest.scope:
                raise AuditRejected("selected mission definition differs from manifest")
            selected = summary
    assert selected is not None
    rows = tuple(groups[key])
    coverage = tuple(TenantCoverage(tenant_id=tenant, missions=len(sizes), events=sum(sizes))
                     for tenant, sizes in sorted(tenant_sizes.items()))
    count = sum(group_counts.events for group_counts in coverage)
    export = _Export(format_version=1, purpose="OFFLINE_MISSION_BUDGET_HISTORY",
                     producer_profile="MATCHED_PINNED_FORMAT_2",
                     producer_execution_evidence="UNVERIFIED", manifest=manifest,
                     store_events=count, store_missions=len(groups),
                     declared_tenant_coverage=coverage, rows=rows,
                     history_sha256=_history(manifest, rows), summary=selected)
    result = _wire(export)
    if len(result) > MAX_EXPORT:
        raise OutsideAuditProfile("portable export exceeds byte limit")
    return SnapshotAudit(result, count, len(groups), coverage)


def _check_declarations(export: _Export) -> None:
    groups = export.declared_tenant_coverage
    ids = [entry.tenant_id for entry in groups]
    selected = export.manifest.scope.tenant_id
    if (ids != sorted(set(ids)) or selected not in ids
            or sum(g.events for g in groups) != export.store_events
            or sum(g.missions for g in groups) != export.store_missions):
        raise AuditRejected("coverage declarations disagree with tenant or store totals")
    for entry in groups:
        missions, events = entry.missions, entry.events
        if entry.tenant_id == selected:
            missions -= 1
            events -= len(export.rows)
        if not missions <= events <= missions * MAX_MISSION_ROWS:
            raise AuditRejected("impossible per-tenant mission/event coverage declaration")


@_public_dto_errors()
def verify_export(export_wire: bytes, manifest_wire: bytes) -> MissionAudit:
    """Verify selected history. Cross-mission coverage declarations need the original snapshot."""
    manifest = _decode(Manifest, manifest_wire, MAX_BODY)
    export = _decode(_Export, export_wire, MAX_EXPORT)
    if export.manifest != manifest:
        raise AuditRejected("foreign capture manifest")
    _check_declarations(export)
    key = (manifest.scope.tenant_id, manifest.scope.mission_id)
    scope, summary = _summarize(export.rows, manifest.scope.ledger_id, key)
    history = _history(manifest, export.rows)
    if scope != manifest.scope or summary != export.summary or history != export.history_sha256:
        raise AuditRejected("portable history, selected scope or summary differs")
    return MissionAudit(summary, history, export.store_events, export.store_missions,
                        export.declared_tenant_coverage)


if __name__ == "__main__":
    raise SystemExit("Use audit_snapshot(path, manifest_wire) or verify_export(wire, manifest).")
