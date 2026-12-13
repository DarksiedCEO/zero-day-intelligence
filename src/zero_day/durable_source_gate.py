"""Explicit, local durable freeze decisions for the public synthetic source gate."""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal, Self

import psycopg
from psycopg import sql
from pydantic import Field, field_validator, model_validator

from zero_day.evidence import Digest, EvidenceAuthority
from zero_day.forecast_book import (
    FrozenForecastBundle,
    SubmissionAuthority,
    forecast_digest,
    validate_freeze,
)
from zero_day.ledger import _identifier, canonical
from zero_day.postgres import PostgresScopeError, PostgresUnavailable
from zero_day.postgres_evidence import MAX_EVENTS, PostgresEvidenceLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.source_gate import (
    EvidenceScope,
    GuardedForecastReceipt,
    SourceGate,
    SourceGateDenied,
    SourceManifest,
    _Contract,
)

MAX_RECEIPT_BYTES = 128 * 1024
MAX_ADMISSIONS = 1024
MAX_TENANT_BYTES = 16 * 1024 * 1024
_TABLE = "source_admissions_v1"
_GUARD = "source_admissions_v1_immutable"
_BODY = "BEGIN RAISE EXCEPTION 'immutable source admission'; END;"
_DOMAIN = "zero-day.durable-source-admission.v1"


class AdmissionMissing(LookupError):
    """The selected identity has no stored durable admission."""


class _DurableVersion(_Contract):
    format_version: Literal[1] = 1

    @field_validator("format_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("durable admission version 1 required")
        return value


class DurableAdmission(_DurableVersion):
    forecast: FrozenForecastBundle
    receipt: GuardedForecastReceipt
    admission_sha256: Digest

    @model_validator(mode="after")
    def exact_pair(self) -> Self:
        frozen, receipt = self.forecast, self.receipt
        if (
            (receipt.tenant_id, receipt.mission_id) != (frozen.tenant_id, frozen.mission_id)
            or receipt.manifest_sha256 != frozen.dataset_sha256
            or receipt.forecast_sha256 != forecast_digest(frozen)
            or self.admission_sha256 != _encode(receipt)[1]
        ):
            raise ValueError("durable admission differs from its forecast or receipt")
        _validate_receipt(receipt, receipt.scope, frozen.tenant_id, frozen.mission_id)
        validate_freeze(frozen, now=receipt.admitted_at)
        return self


class CurrentAdmission(_DurableVersion):
    admission: DurableAdmission
    current_head_seq: Annotated[int, Field(ge=1, le=MAX_EVENTS)]
    current_head_sha256: Digest

    @model_validator(mode="after")
    def consistent_head(self) -> Self:
        original = self.admission.receipt
        if self.current_head_seq < original.evidence_head_seq or (
            self.current_head_seq == original.evidence_head_seq
            and self.current_head_sha256 != original.evidence_head_sha256
        ):
            raise ValueError("current evidence head contradicts its original admission anchor")
        return self


def _encode(receipt: GuardedForecastReceipt) -> tuple[str, str]:
    fields = receipt.model_dump(mode="json")
    encoded = canonical(fields)
    if not 0 < len(encoded.encode()) <= MAX_RECEIPT_BYTES:
        raise SourceGateDenied("admission receipt exceeds capacity")
    content = canonical({"domain": _DOMAIN, "format_version": 1, "receipt": fields})
    return encoded, hashlib.sha256(content.encode()).hexdigest()


def _validate_receipt(
    receipt: GuardedForecastReceipt, scope: EvidenceScope, tenant: str, mission: str
) -> None:
    if (
        receipt.scope != scope
        or (receipt.tenant_id, receipt.mission_id) != (tenant, mission)
        or receipt.manifest.refs[0].scope != scope
        or receipt.manifest.refs[0].tenant_id != tenant
        or receipt.manifest.sha256() != receipt.manifest_sha256
        or receipt.evidence_head_seq > MAX_EVENTS
        # Each distinct bound record requires raw, provenance, source support and binding.
        or receipt.evidence_head_seq < 4 * len(receipt.manifest.refs)
        or receipt.admitted_at.utcoffset() != timedelta(0)
    ):
        raise SourceGateDenied("invalid durable admission receipt")


def _decode(
    version: int, encoded: str, digest: str, scope: EvidenceScope, tenant: str, mission: str
) -> GuardedForecastReceipt:
    try:
        # All fields in this wire contract are ASCII identifiers, hashes, enum labels, or
        # timestamps. The largest legal receipt has one refs array and 131 objects.
        if (
            type(version) is not int
            or version != 1
            or type(encoded) is not str
            or not 0 < len(encoded) <= MAX_RECEIPT_BYTES
            or not encoded.isascii()
            or encoded.count("[") != 1
            or encoded.count("{") > 132
        ):
            raise ValueError
        receipt = GuardedForecastReceipt.model_validate_json(encoded)
        if _encode(receipt) != (encoded, digest):
            raise ValueError
        _validate_receipt(receipt, scope, tenant, mission)
        return receipt
    except (ValueError, TypeError, RecursionError, UnicodeError):
        raise SourceGateDenied("invalid stored source admission") from None


# Identical definitions are parsed by the installed PostgreSQL server on creation and
# on reopen. The temporary shape template has no foreign key to the permanent book.
_COLUMNS = """
    tenant text NOT NULL CHECK (tenant ~ '^[A-Za-z0-9_-]{1,64}$'),
    mission text NOT NULL CHECK (mission ~ '^[A-Za-z0-9_-]{1,64}$'),
    version integer NOT NULL CHECK (version = 1),
    receipt text NOT NULL CHECK (octet_length(receipt) BETWEEN 1 AND 131072),
    digest text NOT NULL CHECK (digest ~ '^[0-9a-f]{64}$'),
    PRIMARY KEY (tenant, mission)
"""
# psycopg.SQL.format treats regex repetition braces as placeholders.
_DEFINITION = sql.SQL(_COLUMNS)
_FK = sql.SQL(
    ", FOREIGN KEY (tenant,mission) REFERENCES {} (tenant,mission) "
    "ON UPDATE RESTRICT ON DELETE RESTRICT"
)


def _shape(db: Any, relation: int) -> tuple[Any, Any, Any]:
    columns = db.execute(
        """
        WITH bounded AS MATERIALIZED (
            SELECT a.attnum,a.attname,a.atttypid,a.atttypmod,a.attnotnull,
                   a.attcollation,a.atthasdef,a.attidentity,a.attgenerated,
                   a.attisdropped,a.attacl,d.adbin,d.adrelid
            FROM pg_attribute a LEFT JOIN pg_attrdef d
              ON d.adrelid=a.attrelid AND d.adnum=a.attnum
            WHERE a.attrelid=%s AND a.attnum>0 LIMIT 7
        )
        SELECT attnum,attname,atttypid,atttypmod,attnotnull,attcollation,
               atthasdef,attidentity,attgenerated,attisdropped,attacl IS NULL,
               CASE WHEN pg_column_size(adbin)<=8192
                    THEN left(pg_get_expr(adbin,adrelid),8193) END
        FROM bounded ORDER BY attnum
    """,
        (relation,),
    ).fetchall()
    rules = db.execute(
        """
        WITH bounded AS MATERIALIZED (
            SELECT contype,conkey,conbin,conrelid,condeferrable,condeferred,
                   convalidated,connoinherit,conenforced,conislocal,coninhcount
            FROM pg_constraint WHERE conrelid=%s AND contype<>'f' LIMIT 12
        )
        SELECT contype,conkey,
               CASE WHEN pg_column_size(conbin)<=8192
                    THEN left(pg_get_expr(conbin,conrelid),8193) END,
               condeferrable,condeferred,convalidated,connoinherit,conenforced,
               conislocal,coninhcount
        FROM bounded ORDER BY contype,conkey,3
    """,
        (relation,),
    ).fetchall()
    # The template has one index. A second row is enough to reject an extra index.
    # Names, OIDs of individual indexes, and maintenance state vary across relations.
    indexes = db.execute(
        """
        WITH bounded AS MATERIALIZED (
            SELECT i.*,c.relam FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid
            WHERE i.indrelid=%s LIMIT 2
        )
        SELECT i.indnatts,i.indnkeyatts,i.indisunique,i.indnullsnotdistinct,i.indisprimary,
               i.indisexclusion,i.indimmediate,i.indisvalid,i.indisready,i.indislive,
               i.indkey::smallint[],i.indclass::oid[],i.indcollation::oid[],i.indoption::smallint[],
               CASE WHEN pg_column_size(i.indexprs)<=8192
                    THEN left(pg_get_expr(i.indexprs,i.indrelid),8193) END,
               CASE WHEN pg_column_size(i.indpred)<=8192
                    THEN left(pg_get_expr(i.indpred,i.indrelid),8193) END,i.relam,
               EXISTS(SELECT 1 FROM pg_constraint k WHERE k.conrelid=i.indrelid
                      AND k.contype='p' AND k.conindid=i.indexrelid)
        FROM bounded i ORDER BY i.indisprimary DESC,i.indexrelid
    """,
        (relation,),
    ).fetchall()
    return columns, rules, indexes


@dataclass(frozen=True)
class _AdmissionWrite:
    frozen: FrozenForecastBundle
    receipt: GuardedForecastReceipt
    encoded: str
    digest: str
    before: dict[str, tuple[str, GuardedForecastReceipt]]
    prior_bytes: int
    evidence_bytes: int


class DurableSourceGate:
    def __init__(
        self,
        evidence: PostgresEvidenceLedger,
        book: PostgresForecastBook,
        *,
        evidence_authority: EvidenceAuthority,
        submission_authority: SubmissionAuthority,
        clock: Callable[[], datetime],
    ) -> None:
        self._gate = SourceGate(
            evidence,
            book,
            evidence_authority=evidence_authority,
            submission_authority=submission_authority,
            clock=clock,
        )
        self._evidence, self._book = evidence, book
        self._table = sql.Identifier(evidence.schema, _TABLE)
        self._install()

    @property
    def scope(self) -> EvidenceScope:
        return self._gate.scope

    def _install(self) -> None:
        schema = self.scope.schema_name
        guard = sql.Identifier(schema, _GUARD)
        lock = int.from_bytes(hashlib.sha256(schema.encode()).digest()[:8], "big", signed=True)
        try:
            with self._evidence.config.connect() as db:
                db.execute("SET LOCAL search_path TO pg_catalog")
                db.execute("SELECT pg_advisory_xact_lock(%s)", (lock,))
                marker = db.execute(
                    sql.SQL("SELECT owner,version FROM {} LIMIT 2").format(
                        sql.Identifier(schema, "_genesis_owner")
                    )
                ).fetchall()
                if marker != [("zero-day-lab", 1)]:
                    raise PostgresScopeError("unowned admission schema")
                relation = db.execute(
                    "SELECT to_regclass(%s)::oid", (schema + "." + _TABLE,)
                ).fetchone()
                if relation == (None,):
                    db.execute(
                        sql.SQL("CREATE TABLE {} ({}{})").format(
                            self._table, _DEFINITION, _FK.format(self._book.table)
                        )
                    )
                    db.execute(
                        sql.SQL(
                            "CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql AS {}"
                        ).format(guard, sql.Literal(_BODY))
                    )
                    db.execute(
                        sql.SQL(
                            "CREATE TRIGGER immutable BEFORE UPDATE OR DELETE OR TRUNCATE "
                            "ON {} FOR EACH STATEMENT EXECUTE FUNCTION {}()"
                        ).format(self._table, guard)
                    )
                self._validate_installation(db, schema)
        except psycopg.Error as exc:
            raise PostgresUnavailable("durable admission initialization failed") from exc

    def _validate_installation(self, db: Any, schema: str) -> None:
        row = db.execute(
            """
            SELECT c.oid FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname=%s AND c.relname=%s AND c.relkind='r' AND c.relpersistence='p'
            AND c.relowner=current_user::regrole AND NOT c.relrowsecurity
            AND NOT c.relforcerowsecurity AND NOT c.relhasrules AND c.relacl IS NULL
            AND NOT EXISTS(SELECT 1 FROM pg_inherits WHERE c.oid IN (inhrelid,inhparent))
        """,
            (schema, _TABLE),
        ).fetchone()
        if row is None:
            raise PostgresScopeError("unexpected durable admission relation")
        relation = row[0]
        db.execute(
            sql.SQL("CREATE TEMP TABLE admission_shape ({}) ON COMMIT DROP").format(_DEFINITION)
        )
        template = db.execute("SELECT 'pg_temp.admission_shape'::regclass::oid").fetchone()[0]
        template_shape = _shape(db, template)
        if (len(template_shape[0]), len(template_shape[1]), len(template_shape[2])) != (5, 11, 1):
            raise PostgresScopeError("unsupported durable admission shape template")
        if template_shape != _shape(db, relation):
            raise PostgresScopeError("unexpected durable admission table shape")
        keys = db.execute(
            """
            SELECT conkey,confkey,confrelid=to_regclass(%s),confupdtype::text,confdeltype::text,
                   confmatchtype::text,convalidated,condeferrable,condeferred,conenforced
            FROM pg_constraint WHERE conrelid=%s AND contype='f' LIMIT 2
        """,
            (schema + ".forecast_books", relation),
        ).fetchall()
        if keys != [([1, 2], [1, 2], True, "r", "r", "s", True, False, False, True)]:
            raise PostgresScopeError("unexpected durable admission forecast link")
        enabled = db.execute(
            """
            WITH bounded AS MATERIALIZED (
                SELECT t.tgenabled FROM pg_trigger t
                JOIN pg_constraint c ON c.oid=t.tgconstraint
                WHERE c.conrelid=%s AND c.contype='f' AND t.tgisinternal LIMIT 5
            )
            SELECT count(*),bool_and(tgenabled='O') FROM bounded
        """,
            (relation,),
        ).fetchone()
        if enabled != (4, True):
            raise PostgresScopeError("unexpected durable admission foreign key guards")
        guards = db.execute(
            """
            SELECT t.tgname,t.tgtype,t.tgenabled::text,t.tgnargs,t.tgqual IS NULL,t.tgconstraint,
                   cardinality(t.tgattr::smallint[])=0,
                   n.nspname,p.proname,l.lanname,
                   CASE WHEN octet_length(p.prosrc)<=8192 THEN p.prosrc END,
                   p.proowner=current_user::regrole,
                   p.pronargs,p.prorettype='trigger'::regtype,p.prosecdef,p.proconfig IS NULL
            FROM pg_trigger t JOIN pg_proc p ON p.oid=t.tgfoid
            JOIN pg_namespace n ON n.oid=p.pronamespace JOIN pg_language l ON l.oid=p.prolang
            WHERE t.tgrelid=%s AND NOT t.tgisinternal LIMIT 2
        """,
            (relation,),
        ).fetchall()
        if guards != [
            (
                "immutable",
                58,
                "O",
                0,
                True,
                0,
                True,
                schema,
                _GUARD,
                "plpgsql",
                _BODY,
                True,
                0,
                True,
                False,
                True,
            )
        ]:
            raise PostgresScopeError("unexpected durable admission write guard")

    def _rows(
        self, db: Any, tenant: str, mission: str | None = None, *, reserve_bytes: int = 0
    ) -> tuple[dict[str, tuple[str, GuardedForecastReceipt]], int]:
        """Read locked, size-bounded entries for an inventory or one indexed identity."""
        predicate = sql.SQL("tenant=%s") if mission is None else sql.SQL("tenant=%s AND mission=%s")
        params = (tenant,) if mission is None else (tenant, mission)
        limit = MAX_ADMISSIONS + 1 if mission is None else 2
        sizes = db.execute(
            sql.SQL(
                "SELECT CASE WHEN octet_length(mission) BETWEEN 1 AND 64 THEN mission END,"
                "version,octet_length(receipt),octet_length(digest) FROM {} WHERE {} "
                "ORDER BY mission LIMIT %s FOR UPDATE"
            ).format(self._table, predicate),
            (*params, limit),
        ).fetchall()
        if len(sizes) >= limit or (reserve_bytes and len(sizes) >= MAX_ADMISSIONS):
            raise SourceGateDenied("admission row capacity exceeded")
        total = 0
        expected = {}
        for key, version, size, digest_size in sizes:
            _identifier(key)
            if (
                key in expected
                or type(version) is not int
                or version != 1
                or type(size) is not int
                or not 0 < size <= MAX_RECEIPT_BYTES
                or digest_size != 64
            ):
                raise SourceGateDenied("invalid admission row bounds")
            total += size
            expected[key] = size
        if total + reserve_bytes > MAX_TENANT_BYTES:
            raise SourceGateDenied("admission tenant byte capacity exceeded")
        if not expected:
            return {}, 0
        # Locked rows cannot grow between statements. Restrict the second query to
        # exactly the validated keys and their individual sizes as a transfer bound.
        rows = db.execute(
            sql.SQL("""
            SELECT a.mission,a.version,a.receipt,a.digest FROM {} a
            JOIN unnest(%s::text[],%s::integer[]) AS b(mission,bytes)
            ON b.mission=a.mission AND b.bytes=octet_length(a.receipt)
            WHERE a.tenant=%s AND octet_length(a.digest)=64 ORDER BY a.mission LIMIT %s
        """).format(self._table),
            (list(expected), list(expected.values()), tenant, limit),
        ).fetchall()
        result = {}
        for key, version, encoded, digest in rows:
            if key in result or key not in expected or len(encoded.encode()) != expected[key]:
                raise SourceGateDenied("admission changed during readback")
            result[key] = digest, _decode(version, encoded, digest, self.scope, tenant, key)
        if result.keys() != expected.keys():
            raise SourceGateDenied("admission changed during readback")
        return result, total

    def _pair(
        self, frozen: FrozenForecastBundle, digest: str, row: tuple[str, GuardedForecastReceipt]
    ) -> DurableAdmission:
        admission_digest, receipt = row
        if receipt.forecast_sha256 != digest:
            raise SourceGateDenied("stored forecast differs from admission")
        return DurableAdmission(forecast=frozen, receipt=receipt, admission_sha256=admission_digest)

    def _lock_inventory(self, db: Any, tenant: str) -> None:
        """Take existing admission row locks before coordinating with a mission header."""
        rows = db.execute(
            sql.SQL("SELECT 1 FROM {} WHERE tenant=%s ORDER BY mission LIMIT %s FOR UPDATE").format(
                self._table
            ),
            (tenant, MAX_ADMISSIONS),
        ).fetchall()
        if len(rows) >= MAX_ADMISSIONS:
            raise SourceGateDenied("admission row capacity exceeded")

    def _eligible_locked(
        self, db: Any, frozen: FrozenForecastBundle, manifest: SourceManifest
    ) -> tuple[int, str, int]:
        owner, seq, head, total = self._evidence._load(db, frozen.tenant_id)
        self._gate._check_fresh(db, frozen, manifest, owner)
        return seq, head, total

    def _plan_locked(
        self,
        db: Any,
        frozen: FrozenForecastBundle,
        manifest: SourceManifest,
        snapshot: tuple[int, str, int],
    ) -> _AdmissionWrite:
        seq, head, total = snapshot
        tenant = frozen.tenant_id
        receipt = self._gate._draft_locked(frozen, manifest, seq, head)
        encoded, digest = _encode(receipt)
        receipt_bytes = len(encoded.encode())
        before, prior_bytes = self._rows(db, tenant, reserve_bytes=receipt_bytes)
        if frozen.mission_id in before:
            raise SourceGateDenied("admission identity occupied")
        return _AdmissionWrite(frozen, receipt, encoded, digest, before, prior_bytes, total)

    def _write_locked(self, db: Any, plan: _AdmissionWrite) -> None:
        frozen, receipt = plan.frozen, plan.receipt
        self._gate._freeze_locked(db, frozen, receipt)
        written = db.execute(
            sql.SQL(
                "INSERT INTO {} (tenant,mission,version,receipt,digest) VALUES (%s,%s,1,%s,%s)"
            ).format(self._table),
            (frozen.tenant_id, frozen.mission_id, plan.encoded, plan.digest),
        )
        if written.rowcount != 1:
            raise SourceGateDenied("durable admission insert unconfirmed")

    def _confirm_locked(self, db: Any, plan: _AdmissionWrite) -> DurableAdmission:
        frozen, receipt = plan.frozen, plan.receipt
        tenant, mission = frozen.tenant_id, frozen.mission_id
        before = plan.before
        db.execute("SET CONSTRAINTS ALL IMMEDIATE")
        after, final_bytes = self._rows(db, tenant)
        if (
            final_bytes != plan.prior_bytes + len(plan.encoded.encode())
            or after.keys() != before.keys() | {mission}
            or any(after[k][0] != old[0] for k, old in before.items())
            or _encode(after[mission][1]) != (plan.encoded, plan.digest)
        ):
            raise SourceGateDenied("durable admission inventory mismatch")
        confirmed = self._book._confirm_fresh(
            db, frozen, self._book._encoded(frozen), receipt.forecast_sha256
        )
        decision = self._pair(confirmed, receipt.forecast_sha256, after[mission])
        seq, head, total = (
            receipt.evidence_head_seq,
            receipt.evidence_head_sha256,
            plan.evidence_bytes,
        )
        rows, byte_count = self._evidence._verified_rows(db, tenant)
        if not rows or (len(rows), rows[-1][4], byte_count) != (seq, head, total):
            raise SourceGateDenied("evidence changed during admission")
        return decision

    def submit(self, bundle: FrozenForecastBundle, manifest: SourceManifest) -> DurableAdmission:
        frozen, manifest = self._gate._request(bundle, manifest)
        try:
            with self._evidence.config.connect() as db:
                snapshot = self._eligible_locked(db, frozen, manifest)
                plan = self._plan_locked(db, frozen, manifest, snapshot)
                self._write_locked(db, plan)
                decision = self._confirm_locked(db, plan)
            return decision
        except psycopg.Error as exc:
            raise PostgresUnavailable("durable admission unavailable or uncertain") from exc

    def _read_pair(self, db: Any, tenant: str, mission: str) -> DurableAdmission:
        frozen = self._book._load(db, tenant, mission, include_outcomes=False)
        rows, _ = self._rows(db, tenant, mission)
        if mission not in rows:
            raise AdmissionMissing("no durable source admission for this identity")
        if frozen is None:
            raise SourceGateDenied("admission forecast is missing")
        return self._pair(frozen[0], frozen[1], rows[mission])

    def _read_request(self, tenant: str, mission: str) -> None:
        self._gate._authorize()
        _identifier(tenant)
        _identifier(mission)

    def historical(self, tenant: str, mission: str) -> DurableAdmission:
        self._read_request(tenant, mission)
        try:
            with self._evidence.config.connect() as db:
                self._evidence._lock_tenant(db, tenant)
                return self._read_pair(db, tenant, mission)
        except psycopg.Error as exc:
            raise PostgresUnavailable("durable admission read unavailable") from exc

    def _current_locked(self, db: Any, tenant: str, mission: str) -> tuple[CurrentAdmission, int]:
        """Validate the admission and current evidence on one owner-controlled transaction."""
        rows, byte_count = self._evidence._verified_rows(db, tenant)
        owner = self._evidence._replay(tenant, rows)
        decision = self._read_pair(db, tenant, mission)
        receipt = decision.receipt
        if (
            receipt.evidence_head_seq > len(rows)
            or rows[receipt.evidence_head_seq - 1][4] != receipt.evidence_head_sha256
        ):
            raise SourceGateDenied("durable admission evidence anchor mismatch")
        observations = self._gate._observations(owner, receipt.manifest, tenant)
        if any(o.observed_at > decision.forecast.forecast_at for o in observations):
            raise SourceGateDenied("admitted Observation unavailable at forecast time")
        current = CurrentAdmission(
            admission=decision, current_head_seq=len(rows), current_head_sha256=rows[-1][4]
        )
        return current, byte_count

    def verify_current(self, tenant: str, mission: str) -> CurrentAdmission:
        self._read_request(tenant, mission)
        try:
            with self._evidence.config.connect() as db:
                current, _ = self._current_locked(db, tenant, mission)
                return current
        except psycopg.Error as exc:
            raise PostgresUnavailable("current admission verification unavailable") from exc
