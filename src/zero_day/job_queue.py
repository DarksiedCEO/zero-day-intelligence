"""Trusted controller-only PostgreSQL queue; claiming never proves execution."""

from __future__ import annotations

import hashlib
import json
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

import psycopg
from psycopg import sql

from zero_day.ledger import _identifier, canonical
from zero_day.postgres import PostgresConfig, PostgresUnavailable, ensure_lab_schema


class QueueConflict(ValueError):
    """Identity, state or lease does not authorize this transition."""


class JobStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    HELD = "HELD"


MAX_JOB_JSON_BYTES = 65_536
MAX_RECOVERY_TARGETS = 128


def _payload(value: dict[str, Any]) -> str:
    if not isinstance(value, dict):
        raise ValueError("payload must be an object")

    remaining = MAX_JOB_JSON_BYTES
    nodes = 0

    def validate(item: Any) -> None:
        nonlocal remaining, nodes
        nodes += 1
        if nodes > MAX_JOB_JSON_BYTES:
            raise ValueError("payload exceeds 64 KiB")
        if type(item) is dict:
            if len(item) > MAX_JOB_JSON_BYTES:
                raise ValueError("payload exceeds 64 KiB")
            for key, child in item.items():
                if type(key) is not str:
                    raise ValueError("JSON keys must be strings")
                remaining -= len(key)
                if remaining < 0:
                    raise ValueError("payload exceeds 64 KiB")
                validate(child)
        elif type(item) is list:
            if len(item) > MAX_JOB_JSON_BYTES:
                raise ValueError("payload exceeds 64 KiB")
            for child in item:
                validate(child)
        elif type(item) is str:
            remaining -= len(item)
            if remaining < 0:
                raise ValueError("payload exceeds 64 KiB")
        elif type(item) is int:
            # Decimal output needs at least one digit per four value bits.
            if item.bit_length() // 4 > remaining:
                raise ValueError("payload exceeds 64 KiB")
        elif item is not None and type(item) not in (bool, float):
            raise ValueError("non-JSON value")

    try:
        validate(value)
        # iterencode emits the same canonical JSON as dumps but lets us stop
        # before materializing output larger than the queue's byte capacity.
        encoder = json.JSONEncoder(sort_keys=True, separators=(",", ":"), allow_nan=False)
        chunks: list[str] = []
        encoded_bytes = 0
        for chunk in encoder.iterencode(value):
            encoded_bytes += len(chunk.encode("utf-8"))
            if encoded_bytes > MAX_JOB_JSON_BYTES:
                raise ValueError("payload exceeds 64 KiB")
            chunks.append(chunk)
        return "".join(chunks)
    except (TypeError, OverflowError, RecursionError) as exc:
        raise ValueError("invalid JSON payload") from exc


def _time(value: datetime) -> datetime:
    try:
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise ValueError
        return value.astimezone(UTC)
    except Exception:  # A caller-supplied tzinfo can raise any ordinary exception.
        raise ValueError("queue timestamp cannot be represented in UTC") from None


@dataclass(frozen=True)
class Job:
    tenant: str
    mission: str
    job_id: str
    payload_json: str
    max_attempts: int
    attempts: int
    status: JobStatus
    result_json: str | None
    error_code: str | None

    def __post_init__(self) -> None:
        _scope(self.tenant, self.mission, self.job_id)
        if (
            type(self.max_attempts) is not int
            or not 1 <= self.max_attempts <= 3
            or type(self.attempts) is not int
            or not 0 <= self.attempts <= self.max_attempts
            or not isinstance(self.status, JobStatus)
        ):
            raise ValueError("invalid job state")
        for encoded in (self.payload_json, self.result_json):
            if encoded is not None:
                # Check character count before UTF-8 encoding or JSON parsing:
                # every encoded character takes at least one byte.
                if (
                    not isinstance(encoded, str)
                    or not 0 < len(encoded) <= MAX_JOB_JSON_BYTES
                    or len(encoded.encode()) > MAX_JOB_JSON_BYTES
                    or _payload(json.loads(encoded)) != encoded
                ):
                    raise ValueError("invalid canonical job JSON")
        if self.payload_json is None:
            raise ValueError("missing job payload")
        if self.error_code is not None:
            _identifier(self.error_code)

    @property
    def payload(self) -> dict[str, Any]:
        return json.loads(self.payload_json)  # type: ignore[no-any-return]


@dataclass(frozen=True)
class JobLease:
    job: Job
    worker_id: str
    token: str
    attempt: int
    expires_at: datetime

    def __post_init__(self) -> None:
        if (
            not isinstance(self.job, Job)
            or type(self.attempt) is not int
            or not 1 <= self.attempt <= self.job.max_attempts
            or self.attempt != self.job.attempts
        ):
            raise ValueError("invalid lease attempt")
        _identifier(self.worker_id)
        _identifier(self.token)
        object.__setattr__(self, "expires_at", _time(self.expires_at))


# PostgreSQL evaluates the byte-size guard before returning either text body
# to the client. An invalid stored body is represented by a tiny non-JSON
# sentinel so _job rejects it; NULL would be unsafe for the optional result.
_COLUMNS = (
    "tenant,mission,job_id,"
    "CASE WHEN octet_length(payload) BETWEEN 1 AND 65536 THEN payload ELSE '' END,"
    "max_attempts,attempts,status,"
    "CASE WHEN result IS NULL THEN NULL "
    "WHEN octet_length(result) BETWEEN 1 AND 65536 THEN result ELSE '' END,"
    "CASE WHEN error_code IS NULL THEN NULL "
    "WHEN octet_length(error_code) BETWEEN 1 AND 64 THEN error_code ELSE '' END"
)


def _job(row: Any) -> Job:
    try:
        if not isinstance(row, (tuple, list)) or len(row) < 9:
            raise ValueError
        return Job(
            row[0], row[1], row[2], row[3], row[4], row[5], JobStatus(row[6]), row[7], row[8]
        )
    except (ValueError, TypeError, IndexError, RecursionError, UnicodeError):
        raise QueueConflict("stored queue state is unavailable") from None


def _scope(tenant: str, mission: str, *job_ids: str) -> None:
    for value in (tenant, mission, *job_ids):
        _identifier(value)


_QUEUE_DEFINITION = sql.SQL(
    "tenant TEXT NOT NULL, mission TEXT NOT NULL, job_id TEXT NOT NULL, "
    "payload TEXT NOT NULL, max_attempts INTEGER NOT NULL "
    "CHECK(max_attempts BETWEEN 1 AND 3), "
    "attempts INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL, "
    "result TEXT, error_code TEXT, "
    "worker_id TEXT, token TEXT, expires_at TIMESTAMPTZ, "
    "PRIMARY KEY(tenant,mission,job_id), "
    "CHECK(attempts BETWEEN 0 AND max_attempts), "
    "CHECK(status IN ('QUEUED','RUNNING','SUCCEEDED','FAILED','HELD'))"
)


def _queue_shape(db: Any, relation: int) -> tuple[Any, Any, Any]:
    columns = db.execute(
        """
        WITH bounded AS MATERIALIZED (
            SELECT a.attnum,a.attname,a.atttypid,a.atttypmod,a.attnotnull,
                   a.attcollation,a.atthasdef,a.attidentity,a.attgenerated,
                   a.attisdropped,a.attacl,d.adbin,d.adrelid
            FROM pg_attribute a LEFT JOIN pg_attrdef d
              ON d.adrelid=a.attrelid AND d.adnum=a.attnum
            WHERE a.attrelid=%s AND a.attnum>0 LIMIT 13
        )
        SELECT a.attnum,a.attname,a.atttypid,a.atttypmod,a.attnotnull,a.attcollation,
               a.atthasdef,
               CASE WHEN pg_column_size(a.adbin)<=8192
                    THEN left(pg_get_expr(a.adbin,a.adrelid),8193) END,
               a.attidentity,a.attgenerated,a.attisdropped,a.attacl IS NULL
        FROM bounded a ORDER BY a.attnum
        """,
        (relation,),
    ).fetchall()
    constraints = db.execute(
        """
        WITH bounded AS MATERIALIZED (
            SELECT contype,conkey,conbin,conrelid,condeferrable,condeferred,
                   convalidated,connoinherit,conenforced,conislocal,coninhcount
            FROM pg_constraint WHERE conrelid=%s LIMIT 12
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
    indexes = db.execute(
        """
        WITH bounded AS MATERIALIZED (
            SELECT i.*,c.relam FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid
            WHERE i.indrelid=%s LIMIT 2
        )
        SELECT i.indnatts,i.indnkeyatts,i.indisunique,i.indnullsnotdistinct,i.indisprimary,
               i.indisexclusion,i.indimmediate,i.indisvalid,i.indisready,i.indislive,
               i.indkey::smallint[],i.indclass::oid[],i.indcollation::oid[],
               i.indoption::smallint[],
               CASE WHEN pg_column_size(i.indexprs)<=8192
                    THEN left(pg_get_expr(i.indexprs,i.indrelid),8193) END,
               CASE WHEN pg_column_size(i.indpred)<=8192
                    THEN left(pg_get_expr(i.indpred,i.indrelid),8193) END,i.relam
        FROM bounded i ORDER BY i.indisprimary DESC,i.indexrelid
        """,
        (relation,),
    ).fetchall()
    return columns, constraints, indexes


class JobQueue:
    def __init__(self, config: PostgresConfig, *, schema: str):
        ensure_lab_schema(config, schema)
        self.config = config
        self.schema = schema
        self.table = sql.Identifier(schema, "jobs")
        try:
            with config.connect() as db:
                db.execute("SET LOCAL search_path TO pg_catalog")
                lock_key = int.from_bytes(
                    hashlib.sha256((schema + ":jobs").encode()).digest()[:8], "big", signed=True
                )
                db.execute("SELECT pg_advisory_xact_lock(%s)", (lock_key,))
                relation_row = db.execute(
                    "SELECT to_regclass(%s)::oid", (schema + ".jobs",)
                ).fetchone()
                if relation_row is None:
                    raise QueueConflict("queue relation lookup unavailable")
                relation = relation_row[0]
                if relation is None:
                    db.execute(
                        sql.SQL("CREATE TABLE {} ({})").format(self.table, _QUEUE_DEFINITION)
                    )
                self._validate_installation(db)
        except psycopg.Error:
            raise PostgresUnavailable("queue initialization failed") from None

    def _validate_installation(self, db: Any) -> None:
        row = db.execute(
            """
            SELECT c.oid FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname=%s AND c.relname='jobs' AND c.relkind='r'
              AND c.relpersistence='p' AND c.relowner=current_user::regrole
              AND NOT c.relrowsecurity AND NOT c.relforcerowsecurity
              AND NOT c.relhasrules AND c.relacl IS NULL
              AND NOT EXISTS(SELECT 1 FROM pg_inherits
                             WHERE c.oid IN (inhrelid,inhparent))
              AND NOT EXISTS(SELECT 1 FROM pg_trigger WHERE tgrelid=c.oid)
            """,
            (self.schema,),
        ).fetchone()
        if row is None:
            raise QueueConflict("unexpected queue relation")
        db.execute(
            sql.SQL("CREATE TEMP TABLE queue_shape ({}) ON COMMIT DROP").format(
                _QUEUE_DEFINITION
            )
        )
        template_row = db.execute("SELECT 'pg_temp.queue_shape'::regclass::oid").fetchone()
        if template_row is None or template_row[0] is None:
            raise QueueConflict("queue shape template unavailable")
        template = template_row[0]
        template_shape = _queue_shape(db, template)
        if tuple(len(part) for part in template_shape) != (12, 11, 1):
            raise QueueConflict("unsupported queue shape template")
        if _queue_shape(db, row[0]) != template_shape:
            raise QueueConflict("unexpected queue table shape")

    def _sql(self, text: str) -> sql.Composed:
        return sql.SQL(text.replace("@columns", _COLUMNS)).format(self.table)

    @contextmanager
    def _db(self) -> Iterator[psycopg.Connection[Any]]:
        try:
            with self.config.connect() as db:
                yield db
        except psycopg.Error:
            raise PostgresUnavailable("queue transaction unavailable") from None

    def _row(self, db: Any, tenant: str, mission: str, job_id: str) -> Any:
        return db.execute(
            self._sql(
                "SELECT @columns,worker_id,token,expires_at FROM {} "
                "WHERE tenant=%s AND mission=%s AND job_id=%s FOR UPDATE"
            ),
            (tenant, mission, job_id),
        ).fetchone()

    def inspect(self, tenant: str, mission: str, job_id: str) -> Job | None:
        """Read one bounded queue snapshot without recovery or state mutation.

        The returned job is not a stable decision across concurrent commits.
        This call never reveals lease token or worker identity.
        """
        _scope(tenant, mission, job_id)
        with self._db() as db:
            db.execute("SET TRANSACTION READ ONLY")
            row = db.execute(
                self._sql(
                    "SELECT @columns,"
                    "CASE WHEN worker_id IS NULL THEN NULL "
                    "WHEN octet_length(worker_id) BETWEEN 1 AND 64 THEN worker_id ELSE '' END,"
                    "CASE WHEN token IS NULL THEN NULL "
                    "WHEN octet_length(token) BETWEEN 1 AND 64 THEN token ELSE '' END,"
                    "expires_at FROM {} "
                    "WHERE tenant=%s AND mission=%s AND job_id=%s"
                ),
                (tenant, mission, job_id),
            ).fetchone()
        if row is None:
            return None
        if not isinstance(row, (tuple, list)) or len(row) != 12:
            raise QueueConflict("stored queue state is unavailable")
        job = _job(row)
        worker, token, expiry = row[9:12]
        if job.status is JobStatus.RUNNING:
            try:
                _identifier(worker)
                _identifier(token)
                _time(expiry)
            except (ValueError, TypeError):
                raise QueueConflict("stored queue state is unavailable") from None
            if job.attempts < 1 or job.result_json is not None or job.error_code is not None:
                raise QueueConflict("stored queue state is unavailable")
        elif worker is not None or token is not None or expiry is not None:
            raise QueueConflict("stored queue state is unavailable")
        if (
            job.status is JobStatus.SUCCEEDED
            and (job.attempts < 1 or job.result_json is None or job.error_code is not None)
        ) or (
            job.status is JobStatus.FAILED
            and (job.attempts < 1 or job.error_code is None or job.result_json is not None)
        ) or (
            job.status is JobStatus.QUEUED
            and (
                job.attempts >= job.max_attempts
                or job.result_json is not None
                or job.error_code is not None
            )
        ) or (
            job.status is JobStatus.HELD
            and (job.attempts < 1 or job.result_json is not None or job.error_code is not None)
        ):
            raise QueueConflict("stored queue state is unavailable")
        return job

    @staticmethod
    def _expected(
        job: Job,
        worker_id: str | None = None,
        token: str | None = None,
        expires_at: datetime | None = None,
    ) -> tuple[object, ...]:
        return (
            job.tenant,
            job.mission,
            job.job_id,
            job.payload_json,
            job.max_attempts,
            job.attempts,
            job.status.value,
            job.result_json,
            job.error_code,
            worker_id,
            token,
            expires_at,
        )

    def _confirmed(self, db: Any, expected: tuple[object, ...]) -> Job:
        db.execute("SET CONSTRAINTS ALL IMMEDIATE")
        row = self._row(db, str(expected[0]), str(expected[1]), str(expected[2]))
        if row != expected:
            raise QueueConflict("queue write was not confirmed")
        return _job(row)

    @staticmethod
    def _written(cursor: Any) -> None:
        if cursor.rowcount != 1:
            raise QueueConflict("queue write was not confirmed")

    def enqueue(
        self, tenant: str, mission: str, job_id: str, payload: dict[str, Any], max_attempts: int = 1
    ) -> Job:
        _scope(tenant, mission, job_id)
        encoded = _payload(payload)
        if type(max_attempts) is not int or not 1 <= max_attempts <= 3:
            raise ValueError("max_attempts must be 1..3")
        with self._db() as db:
            # Serialize absence as well as existing rows. Identical enqueue does
            # not fire INSERT triggers or change an already-delivered job.
            key = int.from_bytes(
                hashlib.sha256(
                    canonical(["queue-enqueue", self.schema, tenant, mission, job_id]).encode()
                ).digest()[:8],
                "big",
                signed=True,
            )
            db.execute("SELECT pg_advisory_xact_lock(%s)", (key,))
            existing = self._row(db, tenant, mission, job_id)
            if existing is not None:
                job = _job(existing)
                if job.payload_json != encoded or job.max_attempts != max_attempts:
                    raise QueueConflict("enqueue identity has different input")
                return job
            expected = Job(
                tenant, mission, job_id, encoded, max_attempts, 0, JobStatus.QUEUED, None, None
            )
            self._written(
                db.execute(
                    self._sql(
                        "INSERT INTO {} (tenant,mission,job_id,payload,max_attempts,status) "
                        "VALUES (%s,%s,%s,%s,%s,'QUEUED')"
                    ),
                    (tenant, mission, job_id, encoded, max_attempts),
                )
            )
            return self._confirmed(db, self._expected(expected))

    def _recover(self, db: Any, tenant: str, mission: str, now: datetime) -> int:
        # Retain at most one excess row so a large expired set fails closed
        # before DML. Mask oversized stored bodies in SQL before the TEMP
        # snapshot; exact text confirmation remains available for valid rows.
        # The bounded sort key preserves the prior order for valid identifiers.
        # This is a per-call bound, not a production disk quota.
        db.execute(
            self._sql(
                "CREATE TEMP TABLE genesis_recovery_targets ON COMMIT DROP AS "
                "SELECT CASE WHEN octet_length(job_id) BETWEEN 1 AND 64 "
                "THEN job_id ELSE '' END AS job_id,"
                "CASE WHEN octet_length(payload) BETWEEN 1 AND 65536 "
                "THEN payload ELSE '' END AS payload,max_attempts,attempts,"
                "CASE WHEN result IS NULL OR octet_length(result) BETWEEN 1 AND 65536 "
                "THEN result ELSE '' END AS result,"
                "CASE WHEN error_code IS NULL OR octet_length(error_code) BETWEEN 1 AND 64 "
                "THEN error_code ELSE '' END AS error_code,"
                "(octet_length(job_id) BETWEEN 1 AND 64 AND "
                "octet_length(payload) BETWEEN 1 AND 65536 AND "
                "(result IS NULL OR octet_length(result) BETWEEN 1 AND 65536) AND "
                "(error_code IS NULL OR octet_length(error_code) BETWEEN 1 AND 64)) "
                "AS target_shape_ok FROM {} "
                "WHERE tenant=%s AND mission=%s AND status='RUNNING' AND expires_at<=%s "
                "ORDER BY left(job_id,64) COLLATE \"C\",ctid LIMIT %s FOR UPDATE"
            ),
            (tenant, mission, now, MAX_RECOVERY_TARGETS + 1),
        )
        targets = db.execute(
            "SELECT job_id,error_code,target_shape_ok "
            "FROM pg_temp.genesis_recovery_targets"
        ).fetchall()
        target_count = len(targets)
        if target_count == 0:
            return 0
        if target_count > MAX_RECOVERY_TARGETS or any(not row[2] for row in targets):
            raise QueueConflict("queue recovery target set is unavailable")
        try:
            for job_id, error_code, _ in targets:
                _identifier(job_id)
                if error_code is not None:
                    _identifier(error_code)
        except ValueError:
            raise QueueConflict("queue recovery target set is unavailable") from None
        written = db.execute(
            self._sql(
                "UPDATE {} SET status='HELD',token=NULL,worker_id=NULL,"
                "expires_at=NULL WHERE tenant=%s AND mission=%s "
                "AND status='RUNNING' AND expires_at<=%s "
                "AND job_id IN (SELECT job_id FROM pg_temp.genesis_recovery_targets)"
            ),
            (tenant, mission, now),
        )
        if written.rowcount != target_count:
            raise QueueConflict("queue recovery was not confirmed")
        self._confirm_recovery(db, tenant, mission)
        return int(target_count)

    def _confirm_recovery(self, db: Any, tenant: str, mission: str) -> None:
        """Recheck the retained snapshot after every DML phase in its transaction."""
        db.execute("SET CONSTRAINTS ALL IMMEDIATE")
        mismatches = db.execute(
            self._sql(
                "SELECT count(*) FROM pg_temp.genesis_recovery_targets AS target "
                "LEFT JOIN {} AS current ON current.tenant=%s AND current.mission=%s "
                "AND current.job_id=target.job_id WHERE current.job_id IS NULL "
                "OR current.status!='HELD' OR current.token IS NOT NULL "
                "OR current.worker_id IS NOT NULL OR current.expires_at IS NOT NULL "
                "OR current.payload IS DISTINCT FROM target.payload "
                "OR current.max_attempts IS DISTINCT FROM target.max_attempts "
                "OR current.attempts IS DISTINCT FROM target.attempts "
                "OR current.result IS DISTINCT FROM target.result "
                "OR current.error_code IS DISTINCT FROM target.error_code"
            ),
            (tenant, mission),
        ).fetchone()
        if mismatches != (0,):
            raise QueueConflict("queue recovery state was not confirmed")

    def recover(self, tenant: str, mission: str, *, now: datetime) -> int:
        _scope(tenant, mission)
        now = _time(now)
        with self._db() as db:
            return self._recover(db, tenant, mission, now)

    def claim(
        self,
        tenant: str,
        mission: str,
        worker_id: str,
        *,
        now: datetime,
        lease_seconds: int = 30,
        job_id: str | None = None,
    ) -> JobLease | None:
        _scope(tenant, mission)
        _identifier(worker_id)
        if job_id is not None:
            _identifier(job_id)
        now = _time(now)
        if type(lease_seconds) is not int or not 1 <= lease_seconds <= 120:
            raise ValueError("lease_seconds must be 1..120")
        try:
            expires = now + timedelta(seconds=lease_seconds)
        except OverflowError:
            raise ValueError("lease expiration overflow") from None
        with self._db() as db:
            self._recover(db, tenant, mission, now)
            query = (
                self._sql(
                    "SELECT @columns FROM {} WHERE tenant=%s AND mission=%s "
                    "AND job_id=%s AND status='QUEUED' AND attempts<max_attempts "
                    "ORDER BY job_id FOR UPDATE SKIP LOCKED LIMIT 1"
                )
                if job_id is not None
                else self._sql(
                    "SELECT @columns FROM {} WHERE tenant=%s AND mission=%s "
                    "AND status='QUEUED' AND attempts<max_attempts ORDER BY job_id "
                    "FOR UPDATE SKIP LOCKED LIMIT 1"
                )
            )
            row = db.execute(
                query,
                (tenant, mission, job_id) if job_id is not None else (tenant, mission),
            ).fetchone()
            if row is None:
                return None
            prior = _job(row)
            expected = replace(
                prior,
                status=JobStatus.RUNNING,
                attempts=prior.attempts + 1,
                result_json=None,
                error_code=None,
            )
            token = secrets.token_hex(32)
            written = db.execute(
                self._sql(
                    "UPDATE {} SET status='RUNNING',attempts=attempts+1,"
                    "worker_id=%s,token=%s,expires_at=%s,result=NULL,error_code=NULL "
                    "WHERE tenant=%s AND mission=%s AND job_id=%s RETURNING @columns"
                ),
                (worker_id, token, expires, tenant, mission, prior.job_id),
            )
            self._written(written)
            returned = _job(written.fetchone())
            if returned != expected:
                raise QueueConflict("queue claim was not confirmed")
            job = self._confirmed(db, self._expected(expected, worker_id, token, expires))
            # Claim triggers can alter rows checked by the earlier recovery.
            # Confirm the whole compound operation after its last DML/flush.
            self._confirm_recovery(db, tenant, mission)
            return JobLease(job, worker_id, token, job.attempts, expires)

    def retry(self, tenant: str, mission: str, job_id: str) -> Job:
        _scope(tenant, mission, job_id)
        with self._db() as db:
            before = self._row(db, tenant, mission, job_id)
            if before is None:
                raise QueueConflict("job cannot retry")
            expected = replace(_job(before), status=JobStatus.QUEUED)
            written = db.execute(
                self._sql(
                    "UPDATE {} SET status='QUEUED',token=NULL,worker_id=NULL,"
                    "expires_at=NULL WHERE tenant=%s AND mission=%s AND job_id=%s "
                    "AND status IN ('FAILED','HELD') AND attempts<max_attempts RETURNING @columns"
                ),
                (tenant, mission, job_id),
            )
            self._written(written)
            if _job(written.fetchone()) != expected:
                raise QueueConflict("queue retry was not confirmed")
            return self._confirmed(db, self._expected(expected))

    def _ack(
        self,
        lease: JobLease,
        now: datetime,
        status: str,
        result: str | None,
        error_code: str | None,
    ) -> Job:
        if not isinstance(lease, JobLease):
            raise QueueConflict("invalid lease")
        job = lease.job
        _scope(job.tenant, job.mission, job.job_id)
        now = _time(now)
        expected = replace(job, status=JobStatus(status), result_json=result, error_code=error_code)
        with self._db() as db:
            written = db.execute(
                self._sql(
                    "UPDATE {} SET status=%s,result=%s,error_code=%s,token=NULL,"
                    "worker_id=NULL,expires_at=NULL WHERE tenant=%s AND mission=%s AND job_id=%s "
                    "AND status='RUNNING' AND worker_id=%s AND token=%s AND attempts=%s "
                    "AND expires_at>%s AND expires_at=%s RETURNING @columns"
                ),
                (
                    status,
                    result,
                    error_code,
                    job.tenant,
                    job.mission,
                    job.job_id,
                    lease.worker_id,
                    lease.token,
                    lease.attempt,
                    now,
                    _time(lease.expires_at),
                ),
            )
            self._written(written)
            row = written.fetchone()
            if row is None or _job(row) != expected:
                raise QueueConflict("stale, expired or mismatched lease")
            return self._confirmed(db, self._expected(expected))

    def complete(self, lease: JobLease, *, result: dict[str, Any], now: datetime) -> Job:
        return self._ack(lease, now, "SUCCEEDED", _payload(result), None)

    def fail(self, lease: JobLease, *, error_code: str, now: datetime) -> Job:
        _identifier(error_code)
        return self._ack(lease, now, "FAILED", None, error_code)
