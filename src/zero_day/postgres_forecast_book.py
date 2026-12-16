"""Immutable, bounded private-laboratory forecast storage; not public API authority."""

from __future__ import annotations

import hashlib
from contextlib import nullcontext
from datetime import datetime
from typing import Any

import psycopg
from psycopg import sql

from zero_day.forecast_book import (
    MAX_BUNDLE_BYTES as MAX_BUNDLE_BYTES,
)
from zero_day.forecast_book import (
    ForecastBookConflict,
    ForecastBookDenied,
    ForecastBookMissing,
    FrozenForecastBundle,
    LaboratoryScoreReceipt,
    OutcomeBundle,
    ResolutionAuthority,
    ScoringAuthority,
    SubmissionAuthority,
    forecast_digest,
    outcome_digest,
    score_frozen,
    validate_freeze,
    validate_resolution,
)
from zero_day.ledger import _identifier, canonical
from zero_day.postgres import (
    PostgresConfig,
    PostgresScopeError,
    PostgresUnavailable,
    ensure_lab_schema,
)
from zero_day.temporal import instant_microseconds

_FORECAST_DEFINITION = sql.SQL(
    "tenant TEXT NOT NULL, mission TEXT NOT NULL, "
    "forecast TEXT NOT NULL, forecast_sha256 TEXT NOT NULL, outcomes TEXT, "
    "outcomes_sha256 TEXT, PRIMARY KEY(tenant,mission), "
    "CHECK((outcomes IS NULL)=(outcomes_sha256 IS NULL))"
)


def _forecast_shape(db: Any, relation: int) -> tuple[Any, Any, Any]:
    """Compare only bounded catalog rows and bounded rendered expressions."""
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
            SELECT contype,conkey,conbin,conrelid,condeferrable,condeferred,
                   convalidated,connoinherit,conenforced
            FROM pg_constraint WHERE conrelid=%s LIMIT 9
        )
        SELECT contype,conkey,CASE WHEN pg_column_size(conbin)<=8192
                   THEN left(pg_get_expr(conbin,conrelid),8193) END,
               condeferrable,condeferred,convalidated,connoinherit,conenforced
        FROM bounded ORDER BY 1,2,3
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


class PostgresForecastBook:
    """One immutable forecast and resolution per trusted tenant/mission scope.

    Capabilities are retained object identities, not authenticated workload
    credentials. Generating workers must not receive this object or its config.
    The database/host owner remains trusted; hashes detect accidental corruption,
    not a malicious owner replacing both the content and digest.
    """

    def __init__(
        self,
        config: PostgresConfig,
        *,
        schema: str,
        submission_authority: SubmissionAuthority,
        resolution_authority: ResolutionAuthority,
        scoring_authority: ScoringAuthority,
    ) -> None:
        if (
            type(submission_authority) is not SubmissionAuthority
            or type(resolution_authority) is not ResolutionAuthority
            or type(scoring_authority) is not ScoringAuthority
        ):
            raise ForecastBookDenied("explicit separated controller authorities required")
        if not isinstance(config, PostgresConfig):
            raise ForecastBookDenied("owned laboratory configuration required")
        self.__submission = submission_authority
        self.__resolution = resolution_authority
        self.__scoring = scoring_authority
        ensure_lab_schema(config, schema)
        self.config = config
        self.schema = schema
        self.table = sql.Identifier(schema, "forecast_books")
        try:
            with config.connect() as db:
                db.execute("SET LOCAL search_path TO pg_catalog")
                db.execute("SELECT pg_advisory_xact_lock(%s)", (self._key("schema", "ddl"),))
                found = db.execute(
                    "SELECT to_regclass(%s)::oid", (schema + ".forecast_books",)
                ).fetchone()
                if found is None:
                    raise ForecastBookDenied("forecast relation lookup unavailable")
                if found[0] is None:
                    db.execute(
                        sql.SQL("CREATE TABLE {} ({})").format(self.table, _FORECAST_DEFINITION)
                    )
                self._validate_installation(db)
        except psycopg.Error:
            raise PostgresUnavailable("forecast book initialization unavailable") from None

    def _validate_installation(self, db: Any) -> None:
        row = db.execute(
            """
            SELECT c.oid FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname=%s AND c.relname='forecast_books' AND c.relkind='r'
              AND c.relpersistence='p' AND c.relowner=current_user::regrole
              AND NOT c.relrowsecurity AND NOT c.relforcerowsecurity
              AND NOT c.relhasrules AND c.relacl IS NULL
              AND NOT EXISTS(SELECT 1 FROM pg_inherits
                             WHERE c.oid IN (inhrelid,inhparent))
            """,
            (self.schema,),
        ).fetchone()
        if row is None:
            raise ForecastBookDenied("unexpected forecast relation")
        linked = db.execute(
            "SELECT to_regclass(%s)::oid,to_regclass(%s)::oid,to_regclass(%s)::oid",
            (
                self.schema + ".source_admissions_v1",
                self.schema + ".domain_admissions_v2",
                self.schema + ".advertising_admissions_v1",
            ),
        ).fetchone()
        if linked is None:
            raise ForecastBookDenied("admission relation lookup unavailable")
        triggers = db.execute(
            """SELECT c.conrelid,t.tgtype,t.tgenabled::text,t.tgisinternal,
                      c.contype,c.confrelid=%s,c.convalidated,
                      c.condeferrable,c.condeferred
               FROM pg_trigger t LEFT JOIN pg_constraint c ON c.oid=t.tgconstraint
               WHERE t.tgrelid=%s LIMIT 7""",
            (row[0], row[0]),
        ).fetchall()
        expected = {
            (owner_oid, trigger_type, "O", True, "f", True, True, False, False)
            for owner_oid in linked if owner_oid is not None
            for trigger_type in (9, 17)
        }
        if len(triggers) != len(expected) or set(triggers) != expected:
            raise ForecastBookDenied("unexpected forecast relation triggers")
        db.execute(
            sql.SQL("CREATE TEMP TABLE forecast_shape ({}) ON COMMIT DROP").format(
                _FORECAST_DEFINITION
            )
        )
        template = db.execute("SELECT to_regclass('pg_temp.forecast_shape')::oid").fetchone()
        if template is None or template[0] is None:
            raise ForecastBookDenied("forecast shape template unavailable")
        shape = _forecast_shape(db, template[0])
        if len(shape[0]) != 6 or len(shape[1]) > 8 or len(shape[2]) != 1:
            raise ForecastBookDenied("unsupported forecast shape template")
        if _forecast_shape(db, row[0]) != shape:
            raise ForecastBookDenied("unexpected forecast table shape")

    def _sql(self, statement: str) -> sql.Composed:
        return sql.SQL(statement).format(self.table)

    def _key(self, tenant: str, mission: str) -> int:
        content = canonical(["forecast-book", self.schema, tenant, mission]).encode()
        return int.from_bytes(
            hashlib.sha256(content).digest()[:8],
            "big",
            signed=True,
        )

    def _submission(self, authority: SubmissionAuthority) -> None:
        if type(authority) is not SubmissionAuthority or authority is not self.__submission:
            raise ForecastBookDenied("submission authority required")

    def _resolution(self, authority: ResolutionAuthority) -> None:
        if type(authority) is not ResolutionAuthority or authority is not self.__resolution:
            raise ForecastBookDenied("resolution authority required")

    def _scoring(self, authority: ScoringAuthority) -> None:
        if type(authority) is not ScoringAuthority or authority is not self.__scoring:
            raise ForecastBookDenied("scoring authority required")

    def validate_authorities(
        self,
        *,
        submission_authority: SubmissionAuthority,
        resolution_authority: ResolutionAuthority,
        scoring_authority: ScoringAuthority,
    ) -> None:
        """Check retained role identities without database access or mutations."""
        self._submission(submission_authority)
        self._resolution(resolution_authority)
        self._scoring(scoring_authority)

    @staticmethod
    def _encoded(bundle: FrozenForecastBundle | OutcomeBundle) -> str:
        encoded = canonical(bundle.model_dump(mode="json"))
        if not 0 < len(encoded.encode()) <= MAX_BUNDLE_BYTES:
            raise ForecastBookDenied("forecast book payload capacity exceeded")
        return encoded

    def _load(
        self, db: Any, tenant: str, mission: str, *, include_outcomes: bool = True
    ) -> tuple[FrozenForecastBundle, str, OutcomeBundle | None, str | None] | None:
        _identifier(tenant)
        _identifier(mission)
        db.execute("SELECT pg_advisory_xact_lock(%s)", (self._key(tenant, mission),))
        metadata_statement = (
            "SELECT octet_length(forecast),octet_length(forecast_sha256),"
            "octet_length(outcomes),octet_length(outcomes_sha256) FROM {} "
            "WHERE tenant=%s AND mission=%s FOR UPDATE"
            if include_outcomes
            else "SELECT octet_length(forecast),octet_length(forecast_sha256) FROM {} "
            "WHERE tenant=%s AND mission=%s FOR UPDATE"
        )
        metadata = db.execute(
            self._sql(metadata_statement),
            (tenant, mission),
        ).fetchone()
        if metadata is None:
            return None
        forecast_size, forecast_hash_size = metadata[:2]
        outcome_size, outcome_hash_size = metadata[2:] if include_outcomes else (None, None)
        if (
            type(forecast_size) is not int
            or not 0 < forecast_size <= MAX_BUNDLE_BYTES
            or forecast_hash_size != 64
            or (outcome_size is None) != (outcome_hash_size is None)
            or (
                outcome_size is not None
                and (
                    type(outcome_size) is not int
                    or not 0 < outcome_size <= MAX_BUNDLE_BYTES
                    or outcome_hash_size != 64
                )
            )
        ):
            raise ForecastBookDenied("invalid forecast book bounds")
        body_statement = (
            "SELECT forecast,forecast_sha256,outcomes,outcomes_sha256 FROM {} "
            "WHERE tenant=%s AND mission=%s"
            if include_outcomes
            else "SELECT forecast,forecast_sha256 FROM {} WHERE tenant=%s AND mission=%s"
        )
        row = db.execute(
            self._sql(body_statement),
            (tenant, mission),
        ).fetchone()
        if row is None:
            raise ForecastBookDenied("forecast book changed during validation")
        encoded, digest = row[:2]
        outcome_encoded, resolved_digest = row[2:] if include_outcomes else (None, None)
        if type(encoded) is not str or len(encoded.encode()) != forecast_size:
            raise ForecastBookDenied("invalid stored forecast")
        frozen = FrozenForecastBundle.model_validate_json(encoded)
        validate_freeze(frozen, now=frozen.forecast_at)
        if (
            frozen.tenant_id != tenant
            or frozen.mission_id != mission
            or self._encoded(frozen) != encoded
            or forecast_digest(frozen) != digest
        ):
            raise ForecastBookDenied("stored forecast integrity unavailable")
        outcomes = None
        if outcome_encoded is not None:
            if type(outcome_encoded) is not str or len(outcome_encoded.encode()) != outcome_size:
                raise ForecastBookDenied("invalid stored resolution")
            outcomes = OutcomeBundle.model_validate_json(outcome_encoded)
            if (
                self._encoded(outcomes) != outcome_encoded
                or outcome_digest(outcomes) != resolved_digest
            ):
                raise ForecastBookDenied("stored resolution integrity unavailable")
            # Latest resolution time supplies only a static chronology check.
            # Authentic ingestion times remain trusted controller assertions.
            validate_resolution(
                frozen,
                outcomes,
                now=max((o.resolved_at for o in outcomes.outcomes), key=instant_microseconds),
            )
        return frozen, digest, outcomes, resolved_digest

    def submit(
        self, bundle: FrozenForecastBundle, *, authority: SubmissionAuthority, now: datetime
    ) -> str:
        return self._submit(bundle, authority=authority, now=now, connection=None)

    def _submit(
        self,
        bundle: FrozenForecastBundle,
        *,
        authority: SubmissionAuthority,
        now: datetime,
        connection: psycopg.Connection[Any] | None,
        require_fresh: bool = False,
    ) -> str:
        """Submit on this owner's fresh connection or a trusted, already locked transaction."""
        self._submission(authority)
        try:
            frozen = FrozenForecastBundle.model_validate(bundle)
            validate_freeze(frozen, now=now)
            encoded = self._encoded(frozen)
            digest = forecast_digest(frozen)
            with self.config.connect() if connection is None else nullcontext(connection) as db:
                existing = self._load(
                    db, frozen.tenant_id, frozen.mission_id, include_outcomes=False
                )
                if existing is not None:
                    if require_fresh:
                        raise ForecastBookConflict(
                            "guarded submission requires a fresh forecast identity"
                        )
                    if existing[1] != digest or self._encoded(existing[0]) != encoded:
                        raise ForecastBookConflict("forecast identity contains different data")
                    return digest
                written = db.execute(
                    self._sql(
                        "INSERT INTO {} (tenant,mission,forecast,forecast_sha256) "
                        "VALUES (%s,%s,%s,%s)"
                    ),
                    (frozen.tenant_id, frozen.mission_id, encoded, digest),
                )
                if written.rowcount != 1:
                    raise ForecastBookDenied("forecast submission was not confirmed")
                # Flush deferred constraint triggers before confirming persistence;
                # success is not the mere absence of a driver exception.
                db.execute("SET CONSTRAINTS ALL IMMEDIATE")
                self._confirm_fresh(db, frozen, encoded, digest)
                return digest
        except PostgresScopeError:
            raise
        except ForecastBookConflict:
            raise
        except psycopg.Error:
            raise PostgresUnavailable("forecast submission unavailable") from None
        except (ValueError, TypeError, AttributeError, UnicodeError, RecursionError):
            raise ForecastBookDenied("forecast submission denied") from None

    def _confirm_fresh(
        self, db: Any, frozen: FrozenForecastBundle, encoded: str, digest: str
    ) -> FrozenForecastBundle:
        persisted = self._load(db, frozen.tenant_id, frozen.mission_id, include_outcomes=False)
        if persisted is None or persisted[1] != digest or self._encoded(persisted[0]) != encoded:
            raise ForecastBookDenied("forecast submission was not confirmed")
        # Inspect only an absence flag, never outcome bodies, when a
        # trigger could have injected a resolution during the insert.
        if not self._unresolved(db, frozen.tenant_id, frozen.mission_id):
            raise ForecastBookDenied("forecast submission was not confirmed")
        return persisted[0]

    def _unresolved(self, db: Any, tenant: str, mission: str) -> bool:
        unresolved = db.execute(
            self._sql(
                "SELECT outcomes IS NULL AND outcomes_sha256 IS NULL FROM {} "
                "WHERE tenant=%s AND mission=%s"
            ),
            (tenant, mission),
        ).fetchone()
        return isinstance(unresolved, tuple) and len(unresolved) == 1 and unresolved[0] is True

    def resolve(
        self, outcomes: OutcomeBundle, *, authority: ResolutionAuthority, now: datetime
    ) -> str:
        return self._resolve(outcomes, authority=authority, now=now, connection=None)

    def _resolve(
        self,
        outcomes: OutcomeBundle,
        *,
        authority: ResolutionAuthority,
        now: datetime,
        connection: psycopg.Connection[Any] | None,
        require_fresh: bool = False,
    ) -> str:
        self._resolution(authority)
        try:
            outcome_bundle = OutcomeBundle.model_validate(outcomes)
            encoded = self._encoded(outcome_bundle)
            digest = outcome_digest(outcome_bundle)
            with self.config.connect() if connection is None else nullcontext(connection) as db:
                existing = self._load(db, outcome_bundle.tenant_id, outcome_bundle.mission_id)
                if existing is None:
                    raise ForecastBookDenied("frozen forecast unavailable")
                frozen, _, current, current_digest = existing
                validate_resolution(frozen, outcome_bundle, now=now)
                if require_fresh and current is not None:
                    raise ForecastBookConflict("guarded evaluation requires fresh resolution")
                if current is not None:
                    if current_digest != digest or self._encoded(current) != encoded:
                        raise ForecastBookConflict("resolution identity contains different data")
                    return digest
                written = db.execute(
                    self._sql(
                        "UPDATE {} SET outcomes=%s,outcomes_sha256=%s "
                        "WHERE tenant=%s AND mission=%s "
                        "AND outcomes IS NULL AND outcomes_sha256 IS NULL"
                    ),
                    (encoded, digest, outcome_bundle.tenant_id, outcome_bundle.mission_id),
                )
                if written.rowcount != 1:
                    raise ForecastBookDenied("forecast resolution was not confirmed")
                db.execute("SET CONSTRAINTS ALL IMMEDIATE")
                persisted = self._load(db, outcome_bundle.tenant_id, outcome_bundle.mission_id)
                if (
                    persisted is None
                    or persisted[1] != existing[1]
                    or self._encoded(persisted[0]) != self._encoded(frozen)
                    or persisted[2] is None
                    or persisted[3] != digest
                    or self._encoded(persisted[2]) != encoded
                ):
                    raise ForecastBookDenied("forecast resolution was not confirmed")
                return digest
        except PostgresScopeError:
            raise
        except ForecastBookConflict:
            raise
        except psycopg.Error:
            raise PostgresUnavailable("forecast resolution unavailable") from None
        except (ValueError, TypeError, AttributeError, UnicodeError, RecursionError):
            raise ForecastBookDenied("forecast resolution denied") from None

    def frozen(
        self, tenant_id: str, mission_id: str, *, authority: SubmissionAuthority
    ) -> FrozenForecastBundle:
        self._submission(authority)
        try:
            _identifier(tenant_id)
            _identifier(mission_id)
            with self.config.connect() as db:
                existing = self._load(db, tenant_id, mission_id, include_outcomes=False)
                if existing is None:
                    raise ForecastBookMissing("frozen forecast unavailable")
                return existing[0]
        except PostgresScopeError:
            raise
        except ForecastBookMissing:
            raise
        except psycopg.Error:
            raise PostgresUnavailable("forecast read unavailable") from None
        except (ValueError, TypeError, AttributeError, UnicodeError, RecursionError):
            raise ForecastBookDenied("forecast read denied") from None

    def score(
        self, tenant_id: str, mission_id: str, *, authority: ScoringAuthority
    ) -> LaboratoryScoreReceipt:
        return self._score(tenant_id, mission_id, authority=authority, connection=None)

    def _score(
        self,
        tenant_id: str,
        mission_id: str,
        *,
        authority: ScoringAuthority,
        connection: psycopg.Connection[Any] | None,
        expected: tuple[FrozenForecastBundle, OutcomeBundle] | None = None,
    ) -> LaboratoryScoreReceipt:
        self._scoring(authority)
        try:
            _identifier(tenant_id)
            _identifier(mission_id)
            with self.config.connect() if connection is None else nullcontext(connection) as db:
                existing = self._load(db, tenant_id, mission_id)
                if existing is None or existing[2] is None:
                    raise ForecastBookDenied("complete frozen resolution required")
                if expected is not None and (
                    self._encoded(existing[0]) != self._encoded(expected[0])
                    or self._encoded(existing[2]) != self._encoded(expected[1])
                ):
                    raise ForecastBookDenied("stored scoring inputs differ from admitted inputs")
                return score_frozen(existing[0], existing[2])
        except PostgresScopeError:
            raise
        except psycopg.Error:
            raise PostgresUnavailable("forecast scoring unavailable") from None
        except (ValueError, TypeError, AttributeError, UnicodeError, RecursionError):
            raise ForecastBookDenied("forecast scoring denied") from None
