"""Bounded local controller grants for an owned PostgreSQL laboratory.

A grant is a retained controller assertion, not an authenticated external issuer
or a forecast admission. Future admission code must call current_locked inside
its own transaction and must not trust a serialized grant as authority.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Any, Literal, Self

import psycopg
from psycopg import sql
from pydantic import ConfigDict, field_validator, model_validator

from zero_day.contracts import Identifier, Mission, StrictModel
from zero_day.ledger import _identifier, canonical
from zero_day.policy import Capability, PolicyDenied, Principal, authorize
from zero_day.postgres import PostgresConfig, PostgresUnavailable, ensure_lab_schema
from zero_day.postgres_forecast_book import _forecast_shape
from zero_day.temporal import LosslessAwareDatetime, instant_microseconds

MAX_GRANT_BYTES = 16_384
MAX_GRANTS_PER_TENANT = 256
_DEFINITION = sql.SQL(
    "tenant TEXT NOT NULL, mission TEXT NOT NULL, body TEXT NOT NULL, "
    "digest TEXT NOT NULL, revoked_at TEXT, revocation_sha256 TEXT, "
    "PRIMARY KEY(tenant,mission), "
    "CHECK((revoked_at IS NULL)=(revocation_sha256 IS NULL))"
)


def _revocation_digest(grant_sha256: str, stamp: str) -> str:
    body = canonical(
        {
            "domain": "zero-day.local-mission-grant-revocation.v1",
            "grant_sha256": grant_sha256,
            "revoked_at": stamp,
        }
    ).encode()
    return hashlib.sha256(body).hexdigest()


class GrantDenied(ValueError):
    """The local grant is invalid, stale, corrupted or unauthorized."""


class GrantConflict(GrantDenied):
    """An immutable grant identity already exists."""


class GrantIssueAuthority:
    """Retained controller-only identity for grant issuance."""


class GrantRevokeAuthority:
    """Retained controller-only identity for explicit revocation."""


class MissionGrant(StrictModel):
    """Closed, immutable issued assertion scoped to one mission and principal."""

    model_config = ConfigDict(revalidate_instances="always", hide_input_in_errors=True)
    format_version: Literal[1] = 1
    mission: Mission
    principal: Principal
    issuer_id: Identifier
    issued_at: LosslessAwareDatetime
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"
    certification: Literal["HELD"] = "HELD"

    @field_validator("format_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("grant version 1 required")
        return value

    @model_validator(mode="after")
    def scope_and_time(self) -> Self:
        if (
            self.principal.tenant_id != self.mission.tenant_id
            or self.principal.mission_id != self.mission.mission_id
            or instant_microseconds(self.issued_at)
            >= instant_microseconds(self.principal.expires_at)
            or instant_microseconds(self.issued_at) >= instant_microseconds(self.mission.cutoff)
        ):
            raise ValueError("grant scope or issuance time differs")
        return self

    def sha256(self) -> str:
        checked = MissionGrant.model_validate(self.model_dump(warnings="error"))
        return hashlib.sha256(
            canonical(
                {
                    "domain": "zero-day.local-mission-grant.v1",
                    "grant": checked.model_dump(mode="json"),
                }
            ).encode()
        ).hexdigest()


class PostgresMissionGrantLedger:
    """One immutable issued row and optional irrevocable revocation per scope."""

    def __init__(
        self,
        config: PostgresConfig,
        *,
        schema: str,
        issue_authority: GrantIssueAuthority,
        revoke_authority: GrantRevokeAuthority,
    ) -> None:
        if (
            type(config) is not PostgresConfig
            or type(issue_authority) is not GrantIssueAuthority
            or type(revoke_authority) is not GrantRevokeAuthority
        ):
            raise GrantDenied("owned config and separated controller authorities required")
        ensure_lab_schema(config, schema)
        self.config, self.schema = config, schema
        self.table = sql.Identifier(schema, "mission_grants")
        self.__issue, self.__revoke = issue_authority, revoke_authority
        try:
            with config.connect() as db:
                db.execute("SET LOCAL search_path TO pg_catalog")
                db.execute("SELECT pg_advisory_xact_lock(%s)", (self._key("schema", "ddl"),))
                row = db.execute(
                    "SELECT to_regclass(%s)::oid", (schema + ".mission_grants",)
                ).fetchone()
                if row is None:
                    raise GrantDenied("grant relation lookup unavailable")
                if row[0] is None:
                    db.execute(sql.SQL("CREATE TABLE {} ({})").format(self.table, _DEFINITION))
                self._validate_installation(db)
        except psycopg.Error as exc:
            raise PostgresUnavailable("grant ledger initialization unavailable") from exc

    def _key(self, tenant: str, mission: str) -> int:
        body = canonical(["mission-grant", self.schema, tenant, mission]).encode()
        return int.from_bytes(hashlib.sha256(body).digest()[:8], "big", signed=True)

    def _tenant_key(self, tenant: str) -> int:
        body = canonical(["mission-grant-capacity", self.schema, tenant]).encode()
        return int.from_bytes(hashlib.sha256(body).digest()[:8], "big", signed=True)

    def _validate_installation(self, db: Any) -> None:
        row = db.execute(
            """SELECT c.oid FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
               WHERE n.nspname=%s AND c.relname='mission_grants' AND c.relkind='r'
                 AND c.relpersistence='p' AND c.relowner=current_user::regrole
                 AND NOT c.relrowsecurity AND NOT c.relforcerowsecurity
                 AND NOT c.relhasrules AND c.relacl IS NULL
                 AND NOT EXISTS(SELECT 1 FROM pg_inherits WHERE c.oid IN (inhrelid,inhparent))
                 AND NOT EXISTS(SELECT 1 FROM pg_trigger WHERE tgrelid=c.oid)""",
            (self.schema,),
        ).fetchone()
        if row is None:
            raise GrantDenied("unexpected grant relation")
        db.execute(
            sql.SQL("CREATE TEMP TABLE mission_grant_shape ({}) ON COMMIT DROP").format(_DEFINITION)
        )
        template = db.execute("SELECT to_regclass('pg_temp.mission_grant_shape')::oid").fetchone()
        if template is None or template[0] is None:
            raise GrantDenied("grant shape template unavailable")
        shape = _forecast_shape(db, template[0])
        if (
            len(shape[0]) != 6
            or len(shape[1]) > 8
            or len(shape[2]) != 1
            or _forecast_shape(db, row[0]) != shape
        ):
            raise GrantDenied("unexpected grant table shape")
        # The relacl/attacl-null shape checks above reject any explicit table
        # or column grants, including PUBLIC UPDATE/INSERT/REFERENCES.

    def _issue_auth(self, authority: GrantIssueAuthority) -> None:
        if type(authority) is not GrantIssueAuthority or authority is not self.__issue:
            raise GrantDenied("issue authority required")

    def _revoke_auth(self, authority: GrantRevokeAuthority) -> None:
        if type(authority) is not GrantRevokeAuthority or authority is not self.__revoke:
            raise GrantDenied("revoke authority required")

    def _load(self, db: Any, tenant: str, mission: str) -> tuple[MissionGrant, str | None] | None:
        _identifier(tenant)
        _identifier(mission)
        db.execute("SELECT pg_advisory_xact_lock(%s)", (self._key(tenant, mission),))
        meta = db.execute(
            sql.SQL(
                "SELECT octet_length(body),octet_length(digest),octet_length(revoked_at),"
                "octet_length(revocation_sha256) "
                "FROM {} WHERE tenant=%s AND mission=%s FOR UPDATE"
            ).format(self.table),
            (tenant, mission),
        ).fetchone()
        if meta is None:
            return None
        if (
            type(meta[0]) is not int
            or not 0 < meta[0] <= MAX_GRANT_BYTES
            or meta[1] != 64
            or (meta[2] is not None and not 19 <= meta[2] <= 35)
            or (meta[2] is None) != (meta[3] is None)
            or (meta[3] is not None and meta[3] != 64)
        ):
            raise GrantDenied("invalid grant row bounds")
        row = db.execute(
            sql.SQL(
                "SELECT body,digest,revoked_at,revocation_sha256 FROM {} "
                "WHERE tenant=%s AND mission=%s"
            ).format(self.table),
            (tenant, mission),
        ).fetchone()
        if row is None or type(row[0]) is not str or len(row[0].encode()) != meta[0]:
            raise GrantDenied("grant changed during read")
        grant = MissionGrant.model_validate_json(row[0])
        if (
            grant.mission.tenant_id != tenant
            or grant.mission.mission_id != mission
            or canonical(grant.model_dump(mode="json")) != row[0]
            or grant.sha256() != row[1]
        ):
            raise GrantDenied("grant digest or scope mismatch")
        revoked = row[2]
        if revoked is not None:
            if type(revoked) is not str or len(revoked.encode()) != meta[2]:
                raise GrantDenied("invalid grant revocation")
            stamp = datetime.fromisoformat(revoked)
            if (
                stamp.utcoffset() is None
                or stamp.isoformat() != revoked
                or instant_microseconds(stamp) < instant_microseconds(grant.issued_at)
            ):
                raise GrantDenied("invalid grant revocation time")
            if _revocation_digest(row[1], revoked) != row[3]:
                raise GrantDenied("grant revocation digest mismatch")
        elif row[3] is not None:
            raise GrantDenied("unexpected grant revocation digest")
        return grant, revoked

    def issue(self, grant: MissionGrant, *, authority: GrantIssueAuthority) -> str:
        self._issue_auth(authority)
        if type(grant) is not MissionGrant:
            raise GrantDenied("typed grant required")
        try:
            checked = MissionGrant.model_validate(grant.model_dump(warnings="error"))
            body = canonical(checked.model_dump(mode="json"))
            if not 0 < len(body.encode()) <= MAX_GRANT_BYTES:
                raise GrantDenied("grant body too large")
            digest = checked.sha256()
            tenant, mission = checked.mission.tenant_id, checked.mission.mission_id
            with self.config.connect() as db:
                db.execute("SELECT pg_advisory_xact_lock(%s)", (self._tenant_key(tenant),))
                if self._load(db, tenant, mission) is not None:
                    raise GrantConflict("grant identity occupied")
                count = db.execute(
                    sql.SQL(
                        "SELECT count(*) FROM (SELECT 1 FROM {} WHERE tenant=%s LIMIT %s) x"
                    ).format(self.table),
                    (tenant, MAX_GRANTS_PER_TENANT),
                ).fetchone()
                if count is None or count[0] >= MAX_GRANTS_PER_TENANT:
                    raise GrantDenied("tenant grant capacity exceeded")
                written = db.execute(
                    sql.SQL(
                        "INSERT INTO {} (tenant,mission,body,digest) VALUES (%s,%s,%s,%s)"
                    ).format(self.table),
                    (tenant, mission, body, digest),
                )
                if written.rowcount != 1:
                    raise GrantDenied("grant insertion unconfirmed")
                db.execute("SET CONSTRAINTS ALL IMMEDIATE")
                if self._load(db, tenant, mission) != (checked, None):
                    raise GrantDenied("grant persisted result differs")
            return digest
        except psycopg.Error:
            raise PostgresUnavailable("grant issuance unavailable or uncertain") from None
        except GrantConflict:
            raise
        except (ValueError, TypeError, AttributeError, OverflowError) as exc:
            raise GrantDenied("grant issuance denied") from exc

    def revoke(
        self, tenant: str, mission: str, *, authority: GrantRevokeAuthority, at: datetime
    ) -> None:
        self._revoke_auth(authority)
        _identifier(tenant)
        _identifier(mission)
        try:
            if not isinstance(at, datetime) or at.utcoffset() is None:
                raise GrantDenied("aware revocation time required")
            stamp = at.isoformat()
            with self.config.connect() as db:
                current = self._load(db, tenant, mission)
                if current is None or current[1] is not None:
                    raise GrantDenied("active grant required for revocation")
                if instant_microseconds(at) < instant_microseconds(current[0].issued_at):
                    raise GrantDenied("revocation precedes issuance")
                revocation_digest = _revocation_digest(current[0].sha256(), stamp)
                written = db.execute(
                    sql.SQL(
                        "UPDATE {} SET revoked_at=%s,revocation_sha256=%s "
                        "WHERE tenant=%s AND mission=%s AND revoked_at IS NULL "
                        "AND revocation_sha256 IS NULL"
                    ).format(self.table),
                    (stamp, revocation_digest, tenant, mission),
                )
                if written.rowcount != 1:
                    raise GrantDenied("grant revocation unconfirmed")
                db.execute("SET CONSTRAINTS ALL IMMEDIATE")
                if self._load(db, tenant, mission) != (current[0], stamp):
                    raise GrantDenied("revocation persisted result differs")
        except psycopg.Error:
            raise PostgresUnavailable("grant revocation unavailable or uncertain") from None
        except (ValueError, TypeError, AttributeError, OverflowError) as exc:
            raise GrantDenied("grant revocation denied") from exc

    def current_locked(
        self,
        db: Any,
        tenant: str,
        mission: str,
        *,
        principal: Principal,
        capability: Capability,
        now: datetime,
    ) -> MissionGrant:
        """Check a current row under caller's transaction; never issue a write grant."""
        try:
            checked_principal = self._checked_principal(principal)
            if type(capability) is not Capability:
                raise GrantDenied("typed capability required")
            decision_time = instant_microseconds(now)
            current = self._load(db, tenant, mission)
            if current is None or current[1] is not None:
                raise GrantDenied("current grant unavailable")
            grant = current[0]
            if (
                canonical(checked_principal.model_dump(mode="json"))
                != canonical(grant.principal.model_dump(mode="json"))
                or decision_time < instant_microseconds(grant.issued_at)
                or decision_time >= instant_microseconds(grant.mission.cutoff)
            ):
                raise GrantDenied("principal or decision time differs")
            authorize(grant.principal, grant.mission, capability, now)
            return grant
        except (ValueError, TypeError, AttributeError, OverflowError, PolicyDenied) as exc:
            raise GrantDenied("current grant denied") from exc

    @staticmethod
    def _checked_principal(principal: Principal) -> Principal:
        if type(principal) is not Principal:
            raise GrantDenied("exact controller principal required")
        return Principal.model_validate(
            {name: getattr(principal, name) for name in Principal.model_fields}
        )

    def current(
        self,
        tenant: str,
        mission: str,
        *,
        principal: Principal,
        capability: Capability,
        now: datetime,
    ) -> MissionGrant:
        try:
            self._checked_principal(principal)
        except (ValueError, TypeError, AttributeError) as exc:
            raise GrantDenied("current grant principal denied") from exc
        try:
            with self.config.connect() as db:
                return self.current_locked(
                    db, tenant, mission, principal=principal, capability=capability, now=now
                )
        except psycopg.Error:
            raise PostgresUnavailable("current grant read unavailable") from None
