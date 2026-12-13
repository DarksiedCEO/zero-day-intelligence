"""Bounded controller-owned PostgreSQL evidence journal; never an attestation.

Tenant-local operations replay through EvidenceLedger, the sole transition owner.
Hash chains detect accidental corruption, not a malicious database/host owner.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

import psycopg
from psycopg import sql
from pydantic import Field, TypeAdapter, ValidationError, field_validator

from zero_day.contracts import EvidenceState, Identifier, StrictModel
from zero_day.evidence import (
    BindingIdentity,
    BoundDomainCaseReceipt,
    BoundObservationReceipt,
    Digest,
    EvidenceAuthority,
    EvidenceDenied,
    EvidenceLedger,
    EvidenceRecord,
    ExpiryDecision,
    ObservationBinding,
    SourceSpan,
)
from zero_day.ledger import _identifier, canonical
from zero_day.postgres import (
    PostgresConfig,
    PostgresScopeError,
    PostgresUnavailable,
    ensure_lab_schema,
)
from zero_day.temporal import LosslessAwareDatetime, instant_microseconds

MAX_EVENTS = 1024
MAX_JOURNAL_BYTES = 16 * 1024 * 1024
MAX_EVENT_BYTES = 4 * 1024 * 1024
GENESIS_HASH = "0" * 64
EVENT_DIGEST_BYTES = 128


class _OperationBase(StrictModel):
    version: Literal[1]
    record_id: Identifier
    tenant_id: Identifier

    @field_validator("version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("unsupported journal version")
        return value


class _Raw(_OperationBase):
    operation: Literal["add_raw"]
    source_base64: Annotated[str, Field(min_length=4, max_length=1398104)]

    @field_validator("source_base64")
    @classmethod
    def bounded_source(cls, value: str) -> str:
        try:
            source = base64.b64decode(value, validate=True)
        except (ValueError, binascii.Error):
            raise ValueError("invalid source encoding") from None
        if not 1 <= len(source) <= 1024 * 1024 or base64.b64encode(source).decode() != value:
            raise ValueError("invalid source encoding")
        return value


class _Derived(_OperationBase):
    operation: Literal["add_hypothesis", "add_creative"]
    parents: Annotated[tuple[Identifier, ...], Field(min_length=1, max_length=64)]


class _Transition(_OperationBase):
    operation: Literal["transition"]
    target: EvidenceState
    supporting_spans: Annotated[tuple[SourceSpan, ...], Field(max_length=64)]


class _BindObservation(BindingIdentity):
    version: Literal[2]
    operation: Literal["bind_synthetic_observation"]

    @field_validator("version", mode="before")
    @classmethod
    def exact_operation_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("integer journal version required")
        return value


class _BindDomainCase(StrictModel):
    """Separate domain-case journal operation; v1 Observation wire is unchanged."""

    version: Literal[4]
    operation: Literal["bind_synthetic_domain_case"]
    record_id: Identifier
    tenant_id: Identifier
    record_version: Literal[3]
    domain_source_format: Literal[1]
    source_sha256: Digest
    domain: Literal["sports", "advertising"]
    imported_at: LosslessAwareDatetime

    @field_validator("version", "record_version", "domain_source_format", mode="before")
    @classmethod
    def exact_integer(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("integer domain journal version required")
        return value

    @field_validator("imported_at")
    @classmethod
    def utc_imported_at(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)


class _Expire(StrictModel):
    """Recorded owner decision; journal replay never samples a clock."""

    version: Literal[3]
    operation: Literal["expire"]
    record_id: Identifier
    tenant_id: Identifier
    expected_version: Annotated[int, Field(ge=1)]
    expires_at: LosslessAwareDatetime
    decided_at: LosslessAwareDatetime

    @field_validator("version", "expected_version", mode="before")
    @classmethod
    def exact_integer(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("integer expiry protocol field required")
        return value


Operation = Annotated[
    _Raw | _Derived | _Transition | _BindObservation | _BindDomainCase | _Expire,
    Field(discriminator="operation"),
]
_OPERATION = TypeAdapter[Operation](Operation)
_EXPIRY_TIME = TypeAdapter(LosslessAwareDatetime)


def decode_operation(encoded: str) -> Operation:
    """Reject unknown versions, fields, duplicate keys and noncanonical journals."""
    try:
        if type(encoded) is not str or len(encoded.encode()) > MAX_EVENT_BYTES:
            raise ValueError
        operation = _OPERATION.validate_json(encoded)
        if canonical(operation.model_dump(mode="json")) != encoded:
            raise ValueError
        return operation
    except (ValueError, TypeError, OverflowError, RecursionError, UnicodeError):
        raise EvidenceDenied("invalid evidence journal operation") from None


def _event_digest(tenant: str, seq: int, operation: str, result: str, previous_hash: str) -> str:
    content = canonical([tenant, seq, operation, result, previous_hash])
    return hashlib.sha256(content.encode()).hexdigest()


_JOURNAL_DEFINITION = sql.SQL(
    "tenant TEXT NOT NULL, seq INTEGER NOT NULL CHECK(seq>0), "
    "operation TEXT NOT NULL, result TEXT NOT NULL, previous_hash TEXT NOT NULL, "
    "hash TEXT NOT NULL, PRIMARY KEY(tenant,seq)"
)
_HEADS_DEFINITION = sql.SQL(
    "tenant TEXT PRIMARY KEY, last_seq INTEGER NOT NULL CHECK(last_seq>0), "
    "last_hash TEXT NOT NULL, total_bytes BIGINT NOT NULL CHECK(total_bytes>0)"
)


def _evidence_shape(db: Any, relation: int) -> tuple[Any, Any, Any]:
    """Bounded structural snapshot, including column grants and index semantics."""
    columns = db.execute(
        """
        WITH bounded AS MATERIALIZED (
            SELECT a.attnum,a.attname,a.atttypid,a.atttypmod,a.attnotnull,a.attcollation,
                   a.atthasdef,a.attidentity,a.attgenerated,a.attisdropped,a.attacl,
                   d.adbin,d.adrelid
            FROM pg_attribute a LEFT JOIN pg_attrdef d
              ON d.adrelid=a.attrelid AND d.adnum=a.attnum
            WHERE a.attrelid=%s AND a.attnum>0 LIMIT 7
        )
        SELECT attnum,attname,atttypid,atttypmod,attnotnull,attcollation,
               atthasdef,CASE WHEN pg_column_size(adbin)<=8192
                   THEN left(pg_get_expr(adbin,adrelid),8193) END,
               attidentity,attgenerated,attisdropped,attacl IS NULL
        FROM bounded ORDER BY attnum
        """,
        (relation,),
    ).fetchall()
    constraints = db.execute(
        """
        WITH bounded AS MATERIALIZED (
            SELECT oid,contype,conkey,conbin,conrelid,condeferrable,condeferred,
                   convalidated,connoinherit,conenforced
            FROM pg_constraint WHERE conrelid=%s LIMIT 9
        )
        SELECT contype,conkey,CASE WHEN pg_column_size(conbin)<=8192
                   THEN left(pg_get_expr(conbin,conrelid),8193) END,
               condeferrable,condeferred,
               convalidated,connoinherit,conenforced
        FROM bounded
        ORDER BY 1,2,3
        """,
        (relation,),
    ).fetchall()
    indexes = db.execute(
        """
        WITH bounded AS MATERIALIZED (
            SELECT i.*,c.relam FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid
            WHERE i.indrelid=%s LIMIT 2
        )
        SELECT indnatts,indnkeyatts,indisunique,indnullsnotdistinct,indisprimary,
               indisexclusion,indimmediate,indisvalid,indisready,indislive,
               indkey::smallint[],indclass::oid[],indcollation::oid[],
               indoption::smallint[],
               CASE WHEN pg_column_size(indexprs)<=8192
                   THEN left(pg_get_expr(indexprs,indrelid),8193) END,
               CASE WHEN pg_column_size(indpred)<=8192
                   THEN left(pg_get_expr(indpred,indrelid),8193) END,relam
        FROM bounded ORDER BY indisprimary DESC,indexrelid
        """,
        (relation,),
    ).fetchall()
    return columns, constraints, indexes


class PostgresEvidenceLedger:
    """Standalone laboratory API with tenant-local IDs and bounded replay.

    Authority is an opaque identity retained in the trusted process; it is not a
    credential or authenticated public API. No record snapshots are imported.
    Reopening receives a fresh controller-owned capability rather than restoring
    privileges from storage. Retraction closure is reconstructed by canonical logic.
    """

    def __init__(
        self,
        config: PostgresConfig,
        *,
        schema: str,
        authority: EvidenceAuthority,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if type(authority) is not EvidenceAuthority:
            raise EvidenceDenied("explicit controller authority required")
        if clock is not None and not callable(clock):
            raise EvidenceDenied("trusted evidence clock required")
        if not isinstance(config, PostgresConfig):
            raise EvidenceDenied("owned laboratory configuration required")
        self.__authority = authority
        self.__clock = clock
        ensure_lab_schema(config, schema)
        self.config = config
        self.schema = schema
        self.table = sql.Identifier(schema, "evidence_journal")
        self.head_table = sql.Identifier(schema, "evidence_heads")
        try:
            with config.connect() as db:
                db.execute("SET LOCAL search_path TO pg_catalog")
                db.execute(
                    "SELECT pg_advisory_xact_lock(%s)",
                    (self._lock_key("schema"),),
                )
                for name, table, definition in (
                    ("evidence_journal", self.table, _JOURNAL_DEFINITION),
                    ("evidence_heads", self.head_table, _HEADS_DEFINITION),
                ):
                    found = db.execute(
                        "SELECT to_regclass(%s)::oid", (schema + "." + name,)
                    ).fetchone()
                    if found is None:
                        raise EvidenceDenied("evidence relation lookup unavailable")
                    if found[0] is None:
                        db.execute(sql.SQL("CREATE TABLE {} ({})").format(table, definition))
                    self._validate_installation(db, name, definition)
        except psycopg.Error:
            raise PostgresUnavailable("evidence journal initialization unavailable") from None

    def _validate_installation(self, db: Any, name: str, definition: sql.SQL) -> None:
        row = db.execute(
            """
            SELECT c.oid FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname=%s AND c.relname=%s AND c.relkind='r'
              AND c.relpersistence='p' AND c.relowner=current_user::regrole
              AND NOT c.relrowsecurity AND NOT c.relforcerowsecurity
              AND NOT c.relhasrules AND c.relacl IS NULL
              AND NOT EXISTS(SELECT 1 FROM pg_inherits
                             WHERE c.oid IN (inhrelid,inhparent))
              AND NOT EXISTS(SELECT 1 FROM pg_trigger WHERE tgrelid=c.oid)
            """,
            (self.schema, name),
        ).fetchone()
        if row is None:
            raise EvidenceDenied("unexpected evidence relation")
        template_name = "evidence_shape_" + name
        db.execute(
            sql.SQL("CREATE TEMP TABLE {} ({}) ON COMMIT DROP").format(
                sql.Identifier(template_name), definition
            )
        )
        template = db.execute(
            "SELECT to_regclass(%s)::oid", ("pg_temp." + template_name,)
        ).fetchone()
        if template is None or template[0] is None:
            raise EvidenceDenied("evidence shape template unavailable")
        template_shape = _evidence_shape(db, template[0])
        # PostgreSQL versions may record NOT NULL constraints in pg_constraint.
        # Refuse a version whose canonical template exceeds this bounded read.
        if (
            len(template_shape[0]) != (6 if name == "evidence_journal" else 4)
            or len(template_shape[1]) > 8
            or len(template_shape[2]) != 1
        ):
            raise EvidenceDenied("unsupported evidence shape template")
        if _evidence_shape(db, row[0]) != template_shape:
            raise EvidenceDenied("unexpected evidence table shape")

    def validate_authority(self, authority: EvidenceAuthority) -> None:
        """Validate retained controller authority without reading or mutating storage."""
        self._authorize(authority)

    def _authorize(self, authority: EvidenceAuthority) -> None:
        if type(authority) is not EvidenceAuthority or authority is not self.__authority:
            raise EvidenceDenied("controller authority required")

    def _lock_key(self, tenant: str) -> int:
        return int.from_bytes(
            hashlib.sha256(canonical(["evidence", self.schema, tenant]).encode()).digest()[:8],
            "big",
            signed=True,
        )

    def _sql(self, statement: str) -> sql.Composed:
        return sql.SQL(statement).format(self.table)

    def _apply(
        self, ledger: EvidenceLedger, operation: Operation
    ) -> EvidenceRecord | ObservationBinding | BoundDomainCaseReceipt:
        if isinstance(operation, _Expire):
            return ledger._apply_expiry(
                ExpiryDecision(
                    version=1,
                    tenant_id=operation.tenant_id,
                    record_id=operation.record_id,
                    expected_version=operation.expected_version,
                    expires_at=operation.expires_at,
                    decided_at=operation.decided_at,
                ),
                authority=self.__authority,
            )
        if isinstance(operation, _BindObservation):
            return ledger._bind_synthetic_observation(
                operation.record_id,
                operation.tenant_id,
                operation.source_sha256,
                operation.observation_id,
                operation.imported_at,
                authority=self.__authority,
            )
        if isinstance(operation, _BindDomainCase):
            return ledger._bind_synthetic_domain_case(
                operation.record_id,
                operation.tenant_id,
                operation.source_sha256,
                operation.domain,
                operation.imported_at,
                authority=self.__authority,
            )
        if isinstance(operation, _Raw):
            return ledger.add_raw(
                operation.record_id,
                operation.tenant_id,
                base64.b64decode(operation.source_base64, validate=True),
                authority=self.__authority,
            )
        if isinstance(operation, _Derived):
            method = (
                ledger.add_hypothesis
                if operation.operation == "add_hypothesis"
                else ledger.add_creative
            )
            return method(
                operation.record_id,
                operation.tenant_id,
                operation.parents,
                authority=self.__authority,
            )
        return ledger.transition(
            operation.record_id,
            operation.tenant_id,
            operation.target,
            supporting_spans=operation.supporting_spans,
            authority=self.__authority,
        )

    def _lock_tenant(self, db: Any, tenant: str) -> None:
        db.execute("SELECT pg_advisory_xact_lock(%s)", (self._lock_key(tenant),))

    def _verified_rows(
        self, db: Any, tenant: str
    ) -> tuple[list[tuple[int, str, str, str, str]], int]:
        """Validate the bounded byte chain under the tenant lock, without replay."""
        self._lock_tenant(db, tenant)
        head = db.execute(
            sql.SQL(
                "SELECT last_seq,CASE WHEN octet_length(last_hash)=64 THEN last_hash "
                "ELSE NULL END,total_bytes FROM {} WHERE tenant=%s FOR UPDATE"
            ).format(self.head_table),
            (tenant,),
        ).fetchone()
        if head is not None and (
            type(head[0]) is not int
            or not 1 <= head[0] <= MAX_EVENTS
            or type(head[1]) is not str
            or len(head[1]) != 64
            or type(head[2]) is not int
            or not 1 <= head[2] <= MAX_JOURNAL_BYTES
        ):
            raise EvidenceDenied("invalid evidence journal head")
        # Fetch only bounded metadata first; never transfer oversized journal bodies.
        sizes = db.execute(
            self._sql(
                "SELECT seq,octet_length(operation),octet_length(result), "
                "octet_length(previous_hash),octet_length(hash) FROM {} "
                "WHERE tenant=%s ORDER BY seq LIMIT %s"
            ),
            (tenant, MAX_EVENTS + 1),
        ).fetchall()
        if len(sizes) > MAX_EVENTS:
            raise EvidenceDenied("evidence journal event capacity exceeded")
        total = 0
        for index, row in enumerate(sizes, 1):
            seq, op_size, result_size, predecessor_size, digest_size = row
            if (
                type(seq) is not int
                or seq != index
                or type(op_size) is not int
                or type(result_size) is not int
                or not 0 < op_size <= MAX_EVENT_BYTES
                or not 0 < result_size <= MAX_EVENT_BYTES
                or op_size + result_size + EVENT_DIGEST_BYTES > MAX_EVENT_BYTES
                or predecessor_size != 64
                or digest_size != 64
            ):
                raise EvidenceDenied("invalid evidence journal bounds")
            total += op_size + result_size + EVENT_DIGEST_BYTES
            if total > MAX_JOURNAL_BYTES:
                raise EvidenceDenied("evidence journal byte capacity exceeded")
        if (head is None and sizes) or (
            head is not None and (head[0] != len(sizes) or head[2] != total)
        ):
            raise EvidenceDenied("evidence journal head mismatch")
        rows = db.execute(
            self._sql(
                "SELECT seq, "
                "CASE WHEN octet_length(operation)=(%s::integer[])[seq] THEN operation END, "
                "CASE WHEN octet_length(result)=(%s::integer[])[seq] THEN result END, "
                "CASE WHEN octet_length(previous_hash)=64 THEN previous_hash END, "
                "CASE WHEN octet_length(hash)=64 THEN hash END FROM {} "
                "WHERE tenant=%s ORDER BY seq LIMIT %s"
            ),
            ([r[1] for r in sizes], [r[2] for r in sizes], tenant, MAX_EVENTS + 1),
        ).fetchall()
        if len(rows) != len(sizes):
            raise EvidenceDenied("evidence journal changed during validation")
        previous = GENESIS_HASH
        for expected_seq, row in enumerate(rows, 1):
            seq, encoded, result, predecessor, digest = row
            if (
                seq != expected_seq
                or predecessor != previous
                or type(encoded) is not str
                or type(result) is not str
                or len(encoded.encode()) + len(result.encode()) + EVENT_DIGEST_BYTES
                > MAX_EVENT_BYTES
                or digest != _event_digest(tenant, seq, encoded, result, previous)
            ):
                raise EvidenceDenied("evidence journal integrity unavailable")
            previous = digest
        if head is not None and head[1] != previous:
            raise EvidenceDenied("evidence journal head mismatch")
        return rows, total

    def _replay(self, tenant: str, rows: list[tuple[int, str, str, str, str]]) -> EvidenceLedger:
        ledger = EvidenceLedger(self.__authority)
        recent: deque[tuple[str, str]] = deque(maxlen=3)
        for _, encoded, result, _, _ in rows:
            operation = decode_operation(encoded)
            if operation.tenant_id != tenant:
                raise EvidenceDenied("evidence journal tenant mismatch")
            if isinstance(operation, _BindObservation) and tuple(recent) != (
                (operation.record_id, "add_raw"),
                (operation.record_id, EvidenceState.PROVENANCE_RESOLVED.value),
                (operation.record_id, EvidenceState.SOURCE_REPORTED.value),
            ):
                raise EvidenceDenied("binding requires three adjacent fresh source events")
            if isinstance(operation, _BindDomainCase) and tuple(recent) != (
                (operation.record_id, "add_raw"),
                (operation.record_id, EvidenceState.PROVENANCE_RESOLVED.value),
                (operation.record_id, EvidenceState.SOURCE_REPORTED.value),
            ):
                raise EvidenceDenied("domain binding requires three adjacent fresh source events")
            step = (
                operation.target.value
                if isinstance(operation, _Transition)
                else operation.operation
            )
            recent.append((operation.record_id, step))
            try:
                record = self._apply(ledger, operation)
                if canonical(record.model_dump(mode="json")) != result:
                    raise EvidenceDenied("evidence journal result mismatch")
            except (ValueError, TypeError, UnicodeError):
                raise EvidenceDenied("evidence journal replay denied") from None
        return ledger

    def _load(self, db: Any, tenant: str) -> tuple[EvidenceLedger, int, str, int]:
        rows, total = self._verified_rows(db, tenant)
        return self._replay(tenant, rows), len(rows), rows[-1][4] if rows else GENESIS_HASH, total

    def get(self, record_id: str, tenant_id: str) -> EvidenceRecord:
        try:
            _identifier(record_id)
            _identifier(tenant_id)
            with self.config.connect() as db:
                ledger, _, _, _ = self._load(db, tenant_id)
                return ledger.get(record_id, tenant_id)
        except psycopg.Error:
            raise PostgresUnavailable("evidence journal read unavailable") from None
        except PostgresScopeError:
            raise
        except (ValueError, TypeError, UnicodeError):
            raise EvidenceDenied("evidence journal read denied") from None

    def _write(self, value: dict[str, Any], authority: EvidenceAuthority) -> EvidenceRecord:
        self._authorize(authority)
        try:
            operation = _OPERATION.validate_python(value)
        except ValidationError as exc:
            raise EvidenceDenied("invalid evidence operation") from exc
        if isinstance(operation, (_BindObservation, _BindDomainCase)):
            raise EvidenceDenied("binding requires a fresh atomic import")
        record = self._commit((operation,), authority)
        if not isinstance(record, EvidenceRecord):
            raise EvidenceDenied("unexpected evidence result")
        return record

    def _commit(
        self, operations: tuple[Operation, ...], authority: EvidenceAuthority
    ) -> EvidenceRecord | BoundObservationReceipt | BoundDomainCaseReceipt:
        self._authorize(authority)
        first = operations[0]
        try:
            encoded_operations = tuple(canonical(op.model_dump(mode="json")) for op in operations)
            if any(len(encoded.encode()) > MAX_EVENT_BYTES for encoded in encoded_operations):
                raise EvidenceDenied("evidence operation capacity exceeded")
            with self.config.connect() as db:
                ledger, seq, previous, total = self._load(db, first.tenant_id)
                for operation, encoded in zip(operations, encoded_operations, strict=True):
                    if seq >= MAX_EVENTS:
                        raise EvidenceDenied("evidence journal event capacity exceeded")
                    record = self._apply(ledger, operation)
                    if not isinstance(
                        operation, (_BindObservation, _BindDomainCase)
                    ) and record != ledger.get(operation.record_id, operation.tenant_id):
                        raise EvidenceDenied("evidence operation result mismatch")
                    result = canonical(record.model_dump(mode="json"))
                    size = len(encoded.encode()) + len(result.encode()) + EVENT_DIGEST_BYTES
                    if size > MAX_EVENT_BYTES or total + size > MAX_JOURNAL_BYTES:
                        raise EvidenceDenied("evidence journal byte capacity exceeded")
                    seq += 1
                    total += size
                    digest = _event_digest(first.tenant_id, seq, encoded, result, previous)
                    written = db.execute(
                        self._sql(
                            "INSERT INTO {} (tenant,seq,operation,result,previous_hash,hash) "
                            "VALUES (%s,%s,%s,%s,%s,%s)"
                        ),
                        (first.tenant_id, seq, encoded, result, previous, digest),
                    )
                    if written.rowcount != 1:
                        raise EvidenceDenied("evidence journal write was not confirmed")
                    previous = digest
                head_written = db.execute(
                    sql.SQL(
                        "INSERT INTO {} (tenant,last_seq,last_hash,total_bytes) "
                        "VALUES (%s,%s,%s,%s) "
                        "ON CONFLICT(tenant) DO UPDATE SET last_seq=EXCLUDED.last_seq, "
                        "last_hash=EXCLUDED.last_hash,total_bytes=EXCLUDED.total_bytes"
                    ).format(self.head_table),
                    (first.tenant_id, seq, previous, total),
                )
                if head_written.rowcount != 1:
                    raise EvidenceDenied("evidence journal head was not confirmed")
                db.execute("SET CONSTRAINTS ALL IMMEDIATE")
                persisted, persisted_seq, persisted_hash, persisted_bytes = self._load(
                    db, first.tenant_id
                )
                if (persisted_seq, persisted_hash, persisted_bytes) != (seq, previous, total):
                    raise EvidenceDenied("evidence journal head was not confirmed by replay")
                expected = ledger.get(first.record_id, first.tenant_id)
                if persisted.get(first.record_id, first.tenant_id) != expected:
                    raise EvidenceDenied("evidence journal state was not confirmed")
                if isinstance(record, ObservationBinding):
                    bound = persisted.historical_binding(
                        first.record_id, first.tenant_id, authority=authority
                    )
                    original = ledger.historical_binding(
                        first.record_id, first.tenant_id, authority=authority
                    )
                    if bound.model_dump_json() != original.model_dump_json():
                        raise EvidenceDenied("binding was not confirmed by replay")
                    return bound
                if isinstance(record, BoundDomainCaseReceipt):
                    bound_domain = persisted.historical_domain_binding(
                        first.record_id, first.tenant_id, authority=authority
                    )
                    original_domain = ledger.historical_domain_binding(
                        first.record_id, first.tenant_id, authority=authority
                    )
                    if bound_domain.model_dump_json() != original_domain.model_dump_json():
                        raise EvidenceDenied("domain binding was not confirmed by replay")
                    return bound_domain
                return expected
        except psycopg.Error:
            raise PostgresUnavailable("evidence journal transaction unavailable") from None
        except PostgresScopeError:
            raise
        except (ValueError, TypeError, OverflowError, RecursionError, UnicodeError):
            raise EvidenceDenied("evidence journal write denied") from None

    def _import_bound_source(
        self,
        record_id: str,
        tenant_id: str,
        source: bytes,
        span: SourceSpan,
        observation_id: str,
        imported_at: datetime,
        *,
        authority: EvidenceAuthority,
    ) -> BoundObservationReceipt:
        """Private importer boundary; the operator clock was sampled before admission."""
        self._authorize(authority)
        raw = _Raw(
            version=1,
            operation="add_raw",
            tenant_id=tenant_id,
            record_id=record_id,
            source_base64=base64.b64encode(source).decode(),
        )
        resolved = _Transition(
            version=1,
            operation="transition",
            record_id=record_id,
            tenant_id=tenant_id,
            target=EvidenceState.PROVENANCE_RESOLVED,
            supporting_spans=(),
        )
        reported = _Transition(
            version=1,
            operation="transition",
            record_id=record_id,
            tenant_id=tenant_id,
            target=EvidenceState.SOURCE_REPORTED,
            supporting_spans=(span,),
        )
        bind = _BindObservation(
            version=2,
            operation="bind_synthetic_observation",
            record_id=record_id,
            tenant_id=tenant_id,
            record_version=3,
            source_format=1,
            source_sha256=span.source_sha256,
            observation_id=observation_id,
            imported_at=imported_at,
        )
        result = self._commit((raw, resolved, reported, bind), authority)
        if type(result) is not BoundObservationReceipt:
            raise EvidenceDenied("bound import was not confirmed")
        return result

    def _import_bound_domain_source(
        self,
        record_id: str,
        tenant_id: str,
        source: bytes,
        span: SourceSpan,
        domain: Literal["sports", "advertising"],
        imported_at: datetime,
        *,
        authority: EvidenceAuthority,
    ) -> BoundDomainCaseReceipt:
        """Atomically journal a separate domain source and owner-derived case."""
        self._authorize(authority)
        raw = _Raw(
            version=1,
            operation="add_raw",
            tenant_id=tenant_id,
            record_id=record_id,
            source_base64=base64.b64encode(source).decode(),
        )
        resolved = _Transition(
            version=1,
            operation="transition",
            record_id=record_id,
            tenant_id=tenant_id,
            target=EvidenceState.PROVENANCE_RESOLVED,
            supporting_spans=(),
        )
        reported = _Transition(
            version=1,
            operation="transition",
            record_id=record_id,
            tenant_id=tenant_id,
            target=EvidenceState.SOURCE_REPORTED,
            supporting_spans=(span,),
        )
        bind = _BindDomainCase(
            version=4,
            operation="bind_synthetic_domain_case",
            record_id=record_id,
            tenant_id=tenant_id,
            record_version=3,
            domain_source_format=1,
            source_sha256=span.source_sha256,
            domain=domain,
            imported_at=imported_at,
        )
        result = self._commit((raw, resolved, reported, bind), authority)
        if type(result) is not BoundDomainCaseReceipt:
            raise EvidenceDenied("domain import was not confirmed")
        return result

    def historical_domain_binding(
        self, record_id: str, tenant_id: str, *, authority: EvidenceAuthority
    ) -> BoundDomainCaseReceipt:
        self._authorize(authority)
        try:
            _identifier(record_id)
            _identifier(tenant_id)
            with self.config.connect() as db:
                ledger, _, _, _ = self._load(db, tenant_id)
                return ledger.historical_domain_binding(record_id, tenant_id, authority=authority)
        except psycopg.Error:
            raise PostgresUnavailable("domain binding read unavailable") from None
        except (EvidenceDenied, PostgresScopeError):
            raise
        except (ValueError, TypeError, OverflowError):
            raise EvidenceDenied("domain binding read denied") from None

    def verify_current_domain_binding(
        self, tenant_id: str, candidate: BoundDomainCaseReceipt, *, authority: EvidenceAuthority
    ) -> BoundDomainCaseReceipt:
        self._authorize(authority)
        try:
            _identifier(tenant_id)
            with self.config.connect() as db:
                ledger, _, _, _ = self._load(db, tenant_id)
                return ledger.verify_current_domain_binding(
                    tenant_id, candidate, authority=authority
                )
        except psycopg.Error:
            raise PostgresUnavailable("domain binding read unavailable") from None
        except (EvidenceDenied, PostgresScopeError):
            raise
        except (ValueError, TypeError, OverflowError):
            raise EvidenceDenied("domain binding read denied") from None

    def historical_binding(
        self, record_id: str, tenant_id: str, *, authority: EvidenceAuthority
    ) -> BoundObservationReceipt:
        self._authorize(authority)
        try:
            _identifier(record_id)
            _identifier(tenant_id)
            with self.config.connect() as db:
                ledger, _, _, _ = self._load(db, tenant_id)
                return ledger.historical_binding(record_id, tenant_id, authority=authority)
        except psycopg.Error:
            raise PostgresUnavailable("binding read unavailable") from None
        except (EvidenceDenied, PostgresScopeError):
            raise
        except (ValueError, TypeError, OverflowError):
            raise EvidenceDenied("binding read denied") from None

    def verify_current_binding(
        self, tenant_id: str, candidate: BoundObservationReceipt, *, authority: EvidenceAuthority
    ) -> BoundObservationReceipt:
        self._authorize(authority)
        try:
            _identifier(tenant_id)
            with self.config.connect() as db:
                ledger, _, _, _ = self._load(db, tenant_id)
                return ledger.verify_current_binding(tenant_id, candidate, authority=authority)
        except psycopg.Error:
            raise PostgresUnavailable("binding read unavailable") from None
        except (EvidenceDenied, PostgresScopeError):
            raise
        except (ValueError, TypeError, OverflowError):
            raise EvidenceDenied("binding read denied") from None

    def add_raw(
        self, record_id: str, tenant_id: str, source: bytes, *, authority: EvidenceAuthority
    ) -> EvidenceRecord:
        self._authorize(authority)
        if not isinstance(source, bytes) or not 1 <= len(source) <= 1024 * 1024:
            raise EvidenceDenied("source must contain 1..1048576 bytes")
        return self._write(
            {
                "version": 1,
                "operation": "add_raw",
                "record_id": record_id,
                "tenant_id": tenant_id,
                "source_base64": base64.b64encode(source).decode(),
            },
            authority,
        )

    def add_hypothesis(
        self,
        record_id: str,
        tenant_id: str,
        parents: tuple[str, ...],
        *,
        authority: EvidenceAuthority,
    ) -> EvidenceRecord:
        return self._write(
            {
                "version": 1,
                "operation": "add_hypothesis",
                "record_id": record_id,
                "tenant_id": tenant_id,
                "parents": parents,
            },
            authority,
        )

    def add_creative(
        self,
        record_id: str,
        tenant_id: str,
        parents: tuple[str, ...],
        *,
        authority: EvidenceAuthority,
    ) -> EvidenceRecord:
        return self._write(
            {
                "version": 1,
                "operation": "add_creative",
                "record_id": record_id,
                "tenant_id": tenant_id,
                "parents": parents,
            },
            authority,
        )

    def transition(
        self,
        record_id: str,
        tenant_id: str,
        target: EvidenceState,
        *,
        authority: EvidenceAuthority,
        supporting_spans: tuple[SourceSpan, ...] = (),
    ) -> EvidenceRecord:
        self._authorize(authority)
        if (
            type(target) is not EvidenceState
            or not isinstance(supporting_spans, tuple)
            or len(supporting_spans) > 64
        ):
            raise EvidenceDenied("invalid evidence transition contract")
        # Budget each bounded span before serializing the full operation/result.
        # Its quote appears in both; reject incrementally, never encode 64 MiB first.
        # Count known bytes only here. _write enforces the exact complete size;
        # estimated fixed overhead must not reject valid near-cap operations.
        span_bytes = EVENT_DIGEST_BYTES
        try:
            for span in supporting_spans:
                if not isinstance(span, SourceSpan):
                    raise ValueError
                validated = SourceSpan.model_validate(
                    {
                        "source_sha256": span.source_sha256,
                        "start": span.start,
                        "end": span.end,
                        "quote": span.quote,
                    }
                )
                span_bytes += 2 * len(canonical(validated.model_dump(mode="json")).encode())
                if span_bytes > MAX_EVENT_BYTES:
                    raise ValueError
        except (ValueError, TypeError, RecursionError, UnicodeError):
            raise EvidenceDenied("evidence span capacity or contract denied") from None
        return self._write(
            {
                "version": 1,
                "operation": "transition",
                "record_id": record_id,
                "tenant_id": tenant_id,
                "target": target,
                "supporting_spans": supporting_spans,
            },
            authority,
        )

    def retract(
        self, record_id: str, tenant_id: str, *, authority: EvidenceAuthority
    ) -> EvidenceRecord:
        return self.transition(record_id, tenant_id, EvidenceState.RETRACTED, authority=authority)

    def expire(
        self,
        record_id: str,
        tenant_id: str,
        expires_at: datetime,
        *,
        authority: EvidenceAuthority,
    ) -> EvidenceRecord:
        """Persist a trusted owner expiry instant for deterministic later replay."""
        self._authorize(authority)
        clock = self.__clock
        if clock is None:
            raise EvidenceDenied("trusted evidence clock required")
        try:
            expiry = _EXPIRY_TIME.validate_python(expires_at, strict=True)
            decided = _EXPIRY_TIME.validate_python(clock(), strict=True)
            if instant_microseconds(decided) < instant_microseconds(expiry):
                raise EvidenceDenied("evidence expiry is not due")
        except EvidenceDenied:
            raise
        except Exception:
            raise EvidenceDenied("trusted evidence expiry unavailable") from None
        current = self.get(record_id, tenant_id)
        return self._write(
            {
                "version": 3,
                "operation": "expire",
                "record_id": record_id,
                "tenant_id": tenant_id,
                "expected_version": current.version,
                "expires_at": expiry,
                "decided_at": decided,
            },
            authority,
        )
