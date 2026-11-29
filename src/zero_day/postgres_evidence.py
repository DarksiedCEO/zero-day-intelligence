"""Bounded controller-owned PostgreSQL evidence journal; never an attestation.

Tenant-local operations replay through EvidenceLedger, the sole transition owner.
Hash chains detect accidental corruption, not a malicious database/host owner.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
from typing import Annotated, Any, Literal

import psycopg
from psycopg import sql
from pydantic import Field, TypeAdapter, ValidationError, field_validator

from zero_day.contracts import EvidenceState, Identifier, StrictModel
from zero_day.evidence import (
    EvidenceAuthority,
    EvidenceDenied,
    EvidenceLedger,
    EvidenceRecord,
    SourceSpan,
)
from zero_day.ledger import _identifier, canonical
from zero_day.postgres import (
    PostgresConfig,
    PostgresScopeError,
    PostgresUnavailable,
    ensure_lab_schema,
)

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


Operation = Annotated[_Raw | _Derived | _Transition, Field(discriminator="operation")]
_OPERATION = TypeAdapter[Operation](Operation)


def decode_operation(encoded: str) -> _Raw | _Derived | _Transition:
    """Reject unknown versions, fields, duplicate keys and noncanonical journals."""
    try:
        if type(encoded) is not str or len(encoded.encode()) > MAX_EVENT_BYTES:
            raise ValueError
        operation = _OPERATION.validate_json(encoded)
        if canonical(operation.model_dump(mode="json")) != encoded:
            raise ValueError
        return operation
    except (ValueError, TypeError, RecursionError, UnicodeError):
        raise EvidenceDenied("invalid evidence journal operation") from None


def _event_digest(tenant: str, seq: int, operation: str, result: str, previous_hash: str) -> str:
    content = canonical([tenant, seq, operation, result, previous_hash])
    return hashlib.sha256(content.encode()).hexdigest()


class PostgresEvidenceLedger:
    """Standalone laboratory API with tenant-local IDs and bounded replay.

    Authority is an opaque identity retained in the trusted process; it is not a
    credential or authenticated public API. No record snapshots are imported.
    Reopening receives a fresh controller-owned capability rather than restoring
    privileges from storage. Retraction closure is reconstructed by canonical logic.
    """

    def __init__(
        self, config: PostgresConfig, *, schema: str, authority: EvidenceAuthority
    ) -> None:
        if type(authority) is not EvidenceAuthority:
            raise EvidenceDenied("explicit controller authority required")
        if not isinstance(config, PostgresConfig):
            raise EvidenceDenied("owned laboratory configuration required")
        self.__authority = authority
        ensure_lab_schema(config, schema)
        self.config = config
        self.schema = schema
        self.table = sql.Identifier(schema, "evidence_journal")
        self.head_table = sql.Identifier(schema, "evidence_heads")
        try:
            with config.connect() as db:
                db.execute(
                    "SELECT pg_advisory_xact_lock(%s)",
                    (self._lock_key("schema"),),
                )
                db.execute(
                    sql.SQL(
                        "CREATE TABLE IF NOT EXISTS {} (tenant TEXT NOT NULL, "
                        "seq INTEGER NOT NULL CHECK(seq>0), operation TEXT NOT NULL, "
                        "result TEXT NOT NULL, previous_hash TEXT NOT NULL, hash TEXT NOT NULL, "
                        "PRIMARY KEY(tenant,seq))"
                    ).format(self.table)
                )
                db.execute(
                    sql.SQL(
                        "CREATE TABLE IF NOT EXISTS {} (tenant TEXT PRIMARY KEY, "
                        "last_seq INTEGER NOT NULL CHECK(last_seq>0), last_hash TEXT NOT NULL, "
                        "total_bytes BIGINT NOT NULL CHECK(total_bytes>0))"
                    ).format(self.head_table)
                )
        except psycopg.Error:
            raise PostgresUnavailable("evidence journal initialization unavailable") from None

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
        self, ledger: EvidenceLedger, operation: _Raw | _Derived | _Transition
    ) -> EvidenceRecord:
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

    def _load(self, db: Any, tenant: str) -> tuple[EvidenceLedger, int, str, int]:
        db.execute("SELECT pg_advisory_xact_lock(%s)", (self._lock_key(tenant),))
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
                "SELECT seq,operation,result,previous_hash,hash FROM {} "
                "WHERE tenant=%s ORDER BY seq LIMIT %s"
            ),
            (tenant, MAX_EVENTS + 1),
        ).fetchall()
        if len(rows) != len(sizes):
            raise EvidenceDenied("evidence journal changed during validation")
        ledger = EvidenceLedger(self.__authority)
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
            operation = decode_operation(encoded)
            if operation.tenant_id != tenant:
                raise EvidenceDenied("evidence journal tenant mismatch")
            try:
                record = self._apply(ledger, operation)
                if canonical(record.model_dump(mode="json")) != result:
                    raise EvidenceDenied("evidence journal result mismatch")
            except (ValueError, TypeError, UnicodeError):
                raise EvidenceDenied("evidence journal replay denied") from None
            previous = digest
        if head is not None and head[1] != previous:
            raise EvidenceDenied("evidence journal head mismatch")
        return ledger, len(rows), previous, total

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
            encoded = canonical(operation.model_dump(mode="json"))
            if len(encoded.encode()) > MAX_EVENT_BYTES:
                raise EvidenceDenied("evidence operation capacity exceeded")
            with self.config.connect() as db:
                ledger, seq, previous, total = self._load(db, operation.tenant_id)
                if seq >= MAX_EVENTS:
                    raise EvidenceDenied("evidence journal event capacity exceeded")
                record = self._apply(ledger, operation)
                result = canonical(record.model_dump(mode="json"))
                size = len(encoded.encode()) + len(result.encode()) + EVENT_DIGEST_BYTES
                if size > MAX_EVENT_BYTES or total + size > MAX_JOURNAL_BYTES:
                    raise EvidenceDenied("evidence journal byte capacity exceeded")
                digest = _event_digest(operation.tenant_id, seq + 1, encoded, result, previous)
                written = db.execute(
                    self._sql(
                        "INSERT INTO {} (tenant,seq,operation,result,previous_hash,hash) "
                        "VALUES (%s,%s,%s,%s,%s,%s)"
                    ),
                    (operation.tenant_id, seq + 1, encoded, result, previous, digest),
                )
                if written.rowcount != 1:
                    raise EvidenceDenied("evidence journal write was not confirmed")
                head_written = db.execute(
                    sql.SQL(
                        "INSERT INTO {} (tenant,last_seq,last_hash,total_bytes) "
                        "VALUES (%s,%s,%s,%s) "
                        "ON CONFLICT(tenant) DO UPDATE SET last_seq=EXCLUDED.last_seq, "
                        "last_hash=EXCLUDED.last_hash,total_bytes=EXCLUDED.total_bytes"
                    ).format(self.head_table),
                    (operation.tenant_id, seq + 1, digest, total + size),
                )
                if head_written.rowcount != 1:
                    raise EvidenceDenied("evidence journal head was not confirmed")
                db.execute("SET CONSTRAINTS ALL IMMEDIATE")
                persisted, persisted_seq, persisted_hash, persisted_bytes = self._load(
                    db, operation.tenant_id
                )
                if (persisted_seq, persisted_hash, persisted_bytes) != (
                    seq + 1,
                    digest,
                    total + size,
                ) or persisted.get(operation.record_id, operation.tenant_id) != record:
                    raise EvidenceDenied("evidence journal state was not confirmed")
                return record
        except psycopg.Error:
            raise PostgresUnavailable("evidence journal transaction unavailable") from None
        except PostgresScopeError:
            raise
        except (ValidationError, ValueError, TypeError, RecursionError, UnicodeError):
            raise EvidenceDenied("evidence journal write denied") from None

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
