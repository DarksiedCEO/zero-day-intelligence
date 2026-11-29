"""Trusted controller-only PostgreSQL queue; claiming never proves execution."""

from __future__ import annotations

import hashlib
import json
import secrets
from dataclasses import dataclass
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


def _payload(value: dict[str, Any]) -> str:
    if not isinstance(value, dict):
        raise ValueError("payload must be an object")

    def validate(item: Any) -> None:
        if type(item) is dict:
            for key, child in item.items():
                if type(key) is not str:
                    raise ValueError("JSON keys must be strings")
                validate(child)
        elif type(item) is list:
            for child in item:
                validate(child)
        elif item is not None and type(item) not in (str, bool, int, float):
            raise ValueError("non-JSON value")

    try:
        validate(value)
        encoded = canonical(value)
        if len(encoded.encode()) > 65536:
            raise ValueError("payload exceeds 64 KiB")
        return encoded
    except (TypeError, OverflowError, RecursionError) as exc:
        raise ValueError("invalid JSON payload") from exc


def _time(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("aware timestamp required")
    try:
        return value.astimezone(UTC)
    except (OverflowError, ValueError) as exc:
        raise ValueError("timestamp outside supported range") from exc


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
                if not isinstance(encoded, str) or _payload(json.loads(encoded)) != encoded:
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


_COLUMNS = "tenant,mission,job_id,payload,max_attempts,attempts,status,result,error_code"


def _job(row: Any) -> Job:
    return Job(row[0], row[1], row[2], row[3], row[4], row[5], JobStatus(row[6]), row[7], row[8])


def _scope(tenant: str, mission: str, job_id: str | None = None) -> None:
    for value in (tenant, mission) if job_id is None else (tenant, mission, job_id):
        _identifier(value)


class JobQueue:
    def __init__(self, config: PostgresConfig, *, schema: str):
        ensure_lab_schema(config, schema)
        self.config = config
        self.table = sql.Identifier(schema, "jobs")
        try:
            with config.connect() as db:
                lock_key = int.from_bytes(
                    hashlib.sha256((schema + ":jobs").encode()).digest()[:8], "big", signed=True
                )
                db.execute("SELECT pg_advisory_xact_lock(%s)", (lock_key,))
                db.execute(
                    sql.SQL(
                        "CREATE TABLE IF NOT EXISTS {} ("
                        "tenant TEXT NOT NULL, mission TEXT NOT NULL, job_id TEXT NOT NULL, "
                        "payload TEXT NOT NULL, max_attempts INTEGER NOT NULL "
                        "CHECK(max_attempts BETWEEN 1 AND 3), "
                        "attempts INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL, "
                        "result TEXT, error_code TEXT, "
                        "worker_id TEXT, token TEXT, expires_at TIMESTAMPTZ, "
                        "PRIMARY KEY(tenant,mission,job_id), "
                        "CHECK(attempts BETWEEN 0 AND max_attempts), "
                        "CHECK(status IN ('QUEUED','RUNNING','SUCCEEDED','FAILED','HELD')))"
                    ).format(self.table)
                )
        except psycopg.Error:
            raise PostgresUnavailable("queue initialization failed") from None

    def _sql(self, text: str) -> sql.Composed:
        return sql.SQL(text.replace("@columns", _COLUMNS)).format(self.table)

    def enqueue(
        self, tenant: str, mission: str, job_id: str, payload: dict[str, Any], max_attempts: int = 1
    ) -> Job:
        _scope(tenant, mission, job_id)
        encoded = _payload(payload)
        if type(max_attempts) is not int or not 1 <= max_attempts <= 3:
            raise ValueError("max_attempts must be 1..3")
        with self.config.connect() as db:
            db.execute(
                self._sql(
                    "INSERT INTO {} (tenant,mission,job_id,payload,max_attempts,status) "
                    "VALUES (%s,%s,%s,%s,%s,'QUEUED') ON CONFLICT DO NOTHING"
                ),
                (tenant, mission, job_id, encoded, max_attempts),
            )
            row = db.execute(
                self._sql(
                    "SELECT @columns FROM {} WHERE tenant=%s AND mission=%s "
                    "AND job_id=%s FOR UPDATE"
                ),
                (tenant, mission, job_id),
            ).fetchone()
            job = _job(row)
            if job.payload_json != encoded or job.max_attempts != max_attempts:
                raise QueueConflict("enqueue identity has different input")
            return job

    def _recover(self, db: Any, tenant: str, mission: str, now: datetime) -> int:
        return int(
            db.execute(
                self._sql(
                    "UPDATE {} SET status='HELD',token=NULL,worker_id=NULL,"
                    "expires_at=NULL WHERE tenant=%s AND mission=%s "
                    "AND status='RUNNING' AND expires_at<=%s"
                ),
                (tenant, mission, now),
            ).rowcount
        )

    def recover(self, tenant: str, mission: str, *, now: datetime) -> int:
        _scope(tenant, mission)
        now = _time(now)
        with self.config.connect() as db:
            return self._recover(db, tenant, mission, now)

    def claim(
        self, tenant: str, mission: str, worker_id: str, *, now: datetime, lease_seconds: int = 30
    ) -> JobLease | None:
        _scope(tenant, mission)
        _identifier(worker_id)
        now = _time(now)
        if type(lease_seconds) is not int or not 1 <= lease_seconds <= 120:
            raise ValueError("lease_seconds must be 1..120")
        try:
            expires = now + timedelta(seconds=lease_seconds)
        except OverflowError:
            raise ValueError("lease expiration overflow") from None
        with self.config.connect() as db:
            self._recover(db, tenant, mission, now)
            row = db.execute(
                self._sql(
                    "SELECT @columns FROM {} WHERE tenant=%s AND mission=%s "
                    "AND status='QUEUED' AND attempts<max_attempts ORDER BY job_id "
                    "FOR UPDATE SKIP LOCKED LIMIT 1"
                ),
                (tenant, mission),
            ).fetchone()
            if row is None:
                return None
            token = secrets.token_hex(32)
            row = db.execute(
                self._sql(
                    "UPDATE {} SET status='RUNNING',attempts=attempts+1,"
                    "worker_id=%s,token=%s,expires_at=%s,result=NULL,error_code=NULL "
                    "WHERE tenant=%s AND mission=%s AND job_id=%s RETURNING @columns"
                ),
                (worker_id, token, expires, tenant, mission, row[2]),
            ).fetchone()
            job = _job(row)
            return JobLease(job, worker_id, token, job.attempts, expires)

    def retry(self, tenant: str, mission: str, job_id: str) -> Job:
        _scope(tenant, mission, job_id)
        with self.config.connect() as db:
            row = db.execute(
                self._sql(
                    "UPDATE {} SET status='QUEUED',token=NULL,worker_id=NULL,"
                    "expires_at=NULL WHERE tenant=%s AND mission=%s AND job_id=%s "
                    "AND status IN ('FAILED','HELD') AND attempts<max_attempts RETURNING @columns"
                ),
                (tenant, mission, job_id),
            ).fetchone()
            if row is None:
                raise QueueConflict("job cannot retry")
            return _job(row)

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
        with self.config.connect() as db:
            row = db.execute(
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
            ).fetchone()
            if row is None:
                raise QueueConflict("stale, expired or mismatched lease")
            return _job(row)

    def complete(self, lease: JobLease, *, result: dict[str, Any], now: datetime) -> Job:
        return self._ack(lease, now, "SUCCEEDED", _payload(result), None)

    def fail(self, lease: JobLease, *, error_code: str, now: datetime) -> Job:
        _identifier(error_code)
        return self._ack(lease, now, "FAILED", None, error_code)
