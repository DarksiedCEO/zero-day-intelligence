"""Owned storage scaffold for held domain admission evidence.

This module deliberately exposes no insertion or forecast-submission API.
An eligibility plan is a stale observation once its transaction ends; a
future controller must recheck all authorities and inputs in its own atomic
transaction before writing either a forecast or this record.
"""

from __future__ import annotations

import hashlib
from typing import Any, Literal, Self

import psycopg
from psycopg import sql
from pydantic import ConfigDict, field_validator, model_validator

from zero_day.contracts import StrictModel
from zero_day.durable_domain_gate import DomainEligibilityPlan
from zero_day.evidence import Digest
from zero_day.ledger import _identifier, canonical
from zero_day.postgres import (
    PostgresConfig,
    PostgresScopeError,
    PostgresUnavailable,
    ensure_lab_schema,
)
from zero_day.postgres_forecast_book import _forecast_shape
from zero_day.source_gate import EvidenceScope
from zero_day.temporal import LosslessAwareDatetime, instant_microseconds

MAX_ADMISSION_BYTES = 131_072
_DEFINITION = sql.SQL(
    "tenant TEXT NOT NULL, mission TEXT NOT NULL, body TEXT NOT NULL, "
    "digest TEXT NOT NULL, PRIMARY KEY(tenant,mission), "
    "CHECK(tenant ~ '^[A-Za-z0-9_-]{1,64}$'), "
    "CHECK(mission ~ '^[A-Za-z0-9_-]{1,64}$'), "
    "CHECK(octet_length(body) BETWEEN 1 AND 131072), "
    "CHECK(digest ~ '^[a-f0-9]{64}$')"
)


class DomainAdmissionDenied(ValueError):
    """A held record or owned relation did not satisfy the local contract."""


class HeldDomainAdmissionReceipt(StrictModel):
    """Typed future write payload; construction alone never admits a forecast."""

    model_config = ConfigDict(revalidate_instances="always", hide_input_in_errors=True)

    format_version: Literal[1] = 1
    plan: DomainEligibilityPlan
    recorded_at: LosslessAwareDatetime
    disposition: Literal["HELD"] = "HELD"
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"
    certification: Literal["HELD"] = "HELD"

    @field_validator("format_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("admission record version 1 required")
        return value

    @model_validator(mode="after")
    def consistent_time(self) -> Self:
        if (
            instant_microseconds(self.plan.grant.issued_at)
            > instant_microseconds(self.plan.checked_at)
            or instant_microseconds(self.recorded_at) < instant_microseconds(self.plan.checked_at)
            or instant_microseconds(self.recorded_at)
            >= instant_microseconds(self.plan.grant.mission.cutoff)
            or instant_microseconds(self.recorded_at)
            >= instant_microseconds(self.plan.grant.principal.expires_at)
        ):
            raise ValueError("admission record time outside checked mission")
        return self

    def sha256(self) -> str:
        checked = HeldDomainAdmissionReceipt.model_validate(self.model_dump(warnings="error"))
        return hashlib.sha256(
            canonical(
                {
                    "domain": "zero-day.held-domain-admission-record.v1",
                    "receipt": checked.model_dump(mode="json"),
                }
            ).encode()
        ).hexdigest()


class PostgresDomainAdmissionLedger:
    """Validate owned table shape and read exact, bounded held records.

    There is intentionally no write method. Neither this object nor a loaded
    record confers authority. Database owner/host identity remains trusted.
    """

    def __init__(self, config: PostgresConfig, *, schema: str) -> None:
        if type(config) is not PostgresConfig:
            raise DomainAdmissionDenied("owned laboratory configuration required")
        ensure_lab_schema(config, schema)
        self.config, self.schema = config, schema
        self.table = sql.Identifier(schema, "domain_admissions_v1")
        try:
            with config.connect() as db:
                db.execute("SET LOCAL search_path TO pg_catalog")
                key = self._key("schema", "ddl")
                db.execute("SELECT pg_advisory_xact_lock(%s)", (key,))
                row = db.execute(
                    "SELECT to_regclass(%s)::oid", (schema + ".domain_admissions_v1",)
                ).fetchone()
                if row is None:
                    raise DomainAdmissionDenied("admission relation lookup unavailable")
                if row[0] is None:
                    db.execute(sql.SQL("CREATE TABLE {} ({})").format(self.table, _DEFINITION))
                self._validate_installation(db)
        except psycopg.Error as exc:
            raise PostgresUnavailable("admission relation initialization unavailable") from exc

    def _key(self, tenant: str, mission: str) -> int:
        body = canonical(["domain-admission", self.schema, tenant, mission]).encode()
        return int.from_bytes(hashlib.sha256(body).digest()[:8], "big", signed=True)

    def _validate_installation(self, db: Any) -> None:
        row = db.execute(
            """SELECT c.oid FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
               WHERE n.nspname=%s AND c.relname='domain_admissions_v1' AND c.relkind='r'
                 AND c.relpersistence='p' AND c.relowner=current_user::regrole
                 AND NOT c.relrowsecurity AND NOT c.relforcerowsecurity
                 AND NOT c.relhasrules AND c.relacl IS NULL
                 AND NOT EXISTS(SELECT 1 FROM pg_inherits WHERE c.oid IN (inhrelid,inhparent))
                 AND NOT EXISTS(SELECT 1 FROM pg_trigger WHERE tgrelid=c.oid)""",
            (self.schema,),
        ).fetchone()
        if row is None:
            raise DomainAdmissionDenied("unexpected admission relation")
        db.execute(
            sql.SQL("CREATE TEMP TABLE domain_admission_shape ({}) ON COMMIT DROP").format(
                _DEFINITION
            )
        )
        template = db.execute(
            "SELECT to_regclass('pg_temp.domain_admission_shape')::oid"
        ).fetchone()
        if template is None or template[0] is None:
            raise DomainAdmissionDenied("admission shape template unavailable")
        shape = _forecast_shape(db, template[0])
        extra_constraints = db.execute(
            "SELECT 1 FROM (SELECT 1 FROM pg_constraint WHERE conrelid=%s LIMIT 10) x OFFSET 9",
            (row[0],),
        ).fetchone()
        if (
            len(shape[0]) != 4
            or len(shape[1]) != 9
            or len(shape[2]) != 1
            or extra_constraints is not None
            or _forecast_shape(db, row[0]) != shape
        ):
            raise DomainAdmissionDenied("unexpected admission table shape")

    def _load_locked(
        self, db: Any, tenant: str, mission: str
    ) -> tuple[HeldDomainAdmissionReceipt, Digest] | None:
        """Read exact historical row under caller's transaction and owner lock."""
        _identifier(tenant)
        _identifier(mission)
        db.execute("SELECT pg_advisory_xact_lock(%s)", (self._key(tenant, mission),))
        meta = db.execute(
            sql.SQL(
                "SELECT octet_length(body),octet_length(digest) FROM {} "
                "WHERE tenant=%s AND mission=%s FOR UPDATE"
            ).format(self.table),
            (tenant, mission),
        ).fetchone()
        if meta is None:
            return None
        if type(meta[0]) is not int or not 0 < meta[0] <= MAX_ADMISSION_BYTES or meta[1] != 64:
            raise DomainAdmissionDenied("invalid admission row bounds")
        row = db.execute(
            sql.SQL("SELECT body,digest FROM {} WHERE tenant=%s AND mission=%s").format(self.table),
            (tenant, mission),
        ).fetchone()
        if row is None or type(row[0]) is not str or len(row[0].encode()) != meta[0]:
            raise DomainAdmissionDenied("admission row changed during read")
        receipt = HeldDomainAdmissionReceipt.model_validate_json(row[0])
        sample = receipt.plan.snapshot.manifest.sample
        if (
            receipt.plan.snapshot.scope
            != EvidenceScope(
                lab_id=self.config.lab_id,
                database=self.config.database,
                schema_name=self.schema,
            )
            or sample.tenant_id != tenant
            or sample.mission_id != mission
            or canonical(receipt.model_dump(mode="json")) != row[0]
            or receipt.sha256() != row[1]
        ):
            raise DomainAdmissionDenied("admission row identity differs")
        return receipt, row[1]

    def historical(
        self, tenant: str, mission: str
    ) -> tuple[HeldDomainAdmissionReceipt, Digest] | None:
        """Read a row for audit only; no current-use authority follows."""
        try:
            with self.config.connect() as db:
                return self._load_locked(db, tenant, mission)
        except PostgresScopeError:
            raise
        except psycopg.Error as exc:
            raise PostgresUnavailable("admission historical read unavailable") from exc
        except (ValueError, TypeError, AttributeError, OverflowError) as exc:
            raise DomainAdmissionDenied("admission historical read denied") from exc
