"""Owned immutable storage boundary for held advertising admission evidence.

This module deliberately exposes no insertion or forecast-submission API.
A held submission is an observation of a completed owner transaction; the
controller must recheck current authority and source before an outcome write.
"""

from __future__ import annotations

import hashlib
from typing import Any, Literal, Self

import psycopg
from psycopg import sql
from pydantic import ConfigDict, field_validator, model_validator

from zero_day.contracts import StrictModel
from zero_day.durable_advertising_admission import HeldAdvertisingSubmission
from zero_day.durable_source_gate import _shape as _owned_shape
from zero_day.evidence import Digest
from zero_day.ledger import _identifier, canonical
from zero_day.postgres import (
    PostgresConfig,
    PostgresScopeError,
    PostgresUnavailable,
    ensure_lab_schema,
)
from zero_day.source_gate import EvidenceScope
from zero_day.temporal import LosslessAwareDatetime, instant_microseconds

MAX_ADMISSION_BYTES = 131_072
_TABLE = "advertising_admissions_v1"
_GUARD = "advertising_admissions_v1_immutable"
_GUARD_BODY = "BEGIN RAISE EXCEPTION 'immutable advertising admission'; END;"
_DEFINITION = sql.SQL(
    "tenant TEXT NOT NULL, mission TEXT NOT NULL, body TEXT NOT NULL, "
    "digest TEXT NOT NULL, PRIMARY KEY(tenant,mission), "
    "CHECK(tenant ~ '^[A-Za-z0-9_-]{1,64}$'), "
    "CHECK(mission ~ '^[A-Za-z0-9_-]{1,64}$'), "
    "CHECK(octet_length(body) BETWEEN 1 AND 131072), "
    "CHECK(digest ~ '^[a-f0-9]{64}$')"
)
_FK = sql.SQL(
    ", FOREIGN KEY (tenant,mission) REFERENCES {} (tenant,mission) "
    "ON UPDATE RESTRICT ON DELETE RESTRICT"
)


class AdvertisingRecordDenied(ValueError):
    """A held record or owned relation did not satisfy the local contract."""


class AdvertisingAdmissionWriteAuthority:
    """Retained controller-only identity for a future guarded writer."""


class HeldAdvertisingAdmissionReceipt(StrictModel):
    """Typed future write payload; construction alone never admits a forecast."""

    model_config = ConfigDict(revalidate_instances="always", hide_input_in_errors=True)

    format_version: Literal[1] = 1
    submission: HeldAdvertisingSubmission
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
            instant_microseconds(self.submission.grant.issued_at)
            > instant_microseconds(self.submission.checked_at)
            or instant_microseconds(self.recorded_at)
            < instant_microseconds(self.submission.checked_at)
            or instant_microseconds(self.recorded_at)
            >= instant_microseconds(self.submission.grant.mission.cutoff)
            or instant_microseconds(self.recorded_at)
            >= instant_microseconds(self.submission.grant.principal.expires_at)
        ):
            raise ValueError("admission record time outside checked mission")
        return self

    def sha256(self) -> str:
        checked = HeldAdvertisingAdmissionReceipt.model_validate(self.model_dump(warnings="error"))
        return hashlib.sha256(
            canonical(
                {
                    "domain": "zero-day.held-advertising-admission-record.v1",
                    "receipt": checked.model_dump(mode="json"),
                }
            ).encode()
        ).hexdigest()


class PostgresAdvertisingAdmissionLedger:
    """Validate owned immutable table shape and read exact, bounded held records.

    There is no public write method. The controller gate must freshly establish
    admission conditions before calling the private transaction helper.
    """

    def __init__(
        self, config: PostgresConfig, *, schema: str,
        write_authority: AdvertisingAdmissionWriteAuthority,
    ) -> None:
        if (
            type(config) is not PostgresConfig
            or type(write_authority) is not AdvertisingAdmissionWriteAuthority
        ):
            raise AdvertisingRecordDenied(
                "owned configuration and retained write authority required"
            )
        ensure_lab_schema(config, schema)
        self.config, self.schema = config, schema
        self.table = sql.Identifier(schema, _TABLE)
        self.__write_authority = write_authority
        try:
            with config.connect() as db:
                db.execute("SET LOCAL search_path TO pg_catalog")
                key = self._key("schema", "ddl")
                db.execute("SELECT pg_advisory_xact_lock(%s)", (key,))
                row = db.execute("SELECT to_regclass(%s)::oid", (schema + "." + _TABLE,)).fetchone()
                if row is None:
                    raise AdvertisingRecordDenied("admission relation lookup unavailable")
                if row[0] is None:
                    forecast = db.execute(
                        "SELECT to_regclass(%s)::oid", (schema + ".forecast_books",)
                    ).fetchone()
                    if forecast is None or forecast[0] is None:
                        raise AdvertisingRecordDenied(
                            "forecast owner must precede admission storage"
                        )
                    db.execute(
                        sql.SQL("CREATE TABLE {} ({}{})").format(
                            self.table,
                            _DEFINITION,
                            _FK.format(sql.Identifier(schema, "forecast_books")),
                        )
                    )
                    guard = sql.Identifier(schema, _GUARD)
                    db.execute(
                        sql.SQL(
                            "CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql AS {}"
                        ).format(guard, sql.Literal(_GUARD_BODY))
                    )
                    db.execute(
                        sql.SQL(
                            "CREATE TRIGGER immutable BEFORE UPDATE OR DELETE OR TRUNCATE "
                            "ON {} FOR EACH STATEMENT EXECUTE FUNCTION {}()"
                        ).format(self.table, guard)
                    )
                self._validate_installation(db)
        except psycopg.Error as exc:
            raise PostgresUnavailable("admission relation initialization unavailable") from exc

    def _key(self, tenant: str, mission: str) -> int:
        body = canonical(["advertising-admission-v1", self.schema, tenant, mission]).encode()
        return int.from_bytes(hashlib.sha256(body).digest()[:8], "big", signed=True)

    def _validate_write_authority(self, authority: AdvertisingAdmissionWriteAuthority) -> None:
        """Fail before database use unless the gate holds this exact identity."""
        if (
            type(authority) is not AdvertisingAdmissionWriteAuthority
            or authority is not self.__write_authority
        ):
            raise AdvertisingRecordDenied("retained admission write authority required")

    def _validate_installation(self, db: Any) -> None:
        row = db.execute(
            """SELECT c.oid FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
               WHERE n.nspname=%s AND c.relname='advertising_admissions_v1' AND c.relkind='r'
                 AND c.relpersistence='p' AND c.relowner=current_user::regrole
                 AND NOT c.relrowsecurity AND NOT c.relforcerowsecurity
                 AND NOT c.relhasrules AND c.relacl IS NULL
                 AND NOT EXISTS(SELECT 1 FROM pg_inherits WHERE c.oid IN (inhrelid,inhparent))""",
            (self.schema,),
        ).fetchone()
        if row is None:
            raise AdvertisingRecordDenied("unexpected admission relation")
        db.execute(
            sql.SQL("CREATE TEMP TABLE advertising_admission_shape ({}) ON COMMIT DROP").format(
                _DEFINITION
            )
        )
        template = db.execute(
            "SELECT to_regclass('pg_temp.advertising_admission_shape')::oid"
        ).fetchone()
        if template is None or template[0] is None:
            raise AdvertisingRecordDenied("admission shape template unavailable")
        shape = _owned_shape(db, template[0])
        extra_constraints = db.execute(
            "SELECT 1 FROM (SELECT 1 FROM pg_constraint WHERE conrelid=%s "
            "AND contype<>'f' LIMIT 10) x OFFSET 9",
            (row[0],),
        ).fetchone()
        if (
            len(shape[0]) != 4
            or len(shape[1]) != 9
            or len(shape[2]) != 1
            or extra_constraints is not None
            or _owned_shape(db, row[0]) != shape
        ):
            raise AdvertisingRecordDenied("unexpected admission table shape")
        keys = db.execute(
            """SELECT conkey,confkey,confrelid=to_regclass(%s),confupdtype::text,
                      confdeltype::text,confmatchtype::text,convalidated,
                      condeferrable,condeferred,conenforced
               FROM pg_constraint WHERE conrelid=%s AND contype='f' LIMIT 2""",
            (self.schema + ".forecast_books", row[0]),
        ).fetchall()
        if keys != [([1, 2], [1, 2], True, "r", "r", "s", True, False, False, True)]:
            raise AdvertisingRecordDenied("unexpected admission forecast link")
        internal = db.execute(
            """SELECT count(*),bool_and(tgenabled='O') FROM (
                 SELECT t.tgenabled FROM pg_trigger t
                 JOIN pg_constraint c ON c.oid=t.tgconstraint
                 WHERE c.conrelid=%s AND c.contype='f' AND t.tgisinternal LIMIT 5
               ) bounded""",
            (row[0],),
        ).fetchone()
        if internal != (4, True):
            raise AdvertisingRecordDenied("unexpected admission foreign key guards")
        guards = db.execute(
            """SELECT t.tgname,t.tgtype,t.tgenabled::text,t.tgnargs,
                      t.tgqual IS NULL,t.tgconstraint,
                      cardinality(t.tgattr::smallint[])=0,
                      n.nspname,p.proname,l.lanname,
                      CASE WHEN octet_length(p.prosrc)<=8192 THEN p.prosrc END,
                      p.proowner=current_user::regrole,p.pronargs,
                      p.prorettype='trigger'::regtype,p.prosecdef,p.proconfig IS NULL
               FROM pg_trigger t JOIN pg_proc p ON p.oid=t.tgfoid
               JOIN pg_namespace n ON n.oid=p.pronamespace
               JOIN pg_language l ON l.oid=p.prolang
               WHERE t.tgrelid=%s AND NOT t.tgisinternal LIMIT 2""",
            (row[0],),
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
                self.schema,
                _GUARD,
                "plpgsql",
                _GUARD_BODY,
                True,
                0,
                True,
                False,
                True,
            )
        ]:
            raise AdvertisingRecordDenied("unexpected admission immutability guard")

    def _insert_locked(
        self, db: Any, receipt: HeldAdvertisingAdmissionReceipt, *,
        authority: AdvertisingAdmissionWriteAuthority,
    ) -> Digest:
        """Write only inside the gate's already guarded transaction.

        This helper does not establish grant, evidence, forecast or clock
        freshness. Calling it alone cannot establish admission.
        """
        self._validate_write_authority(authority)
        if type(receipt) is not HeldAdvertisingAdmissionReceipt:
            raise AdvertisingRecordDenied("typed held receipt required")
        try:
            checked = HeldAdvertisingAdmissionReceipt.model_validate(
                receipt.model_dump(warnings="error")
            )
            sample = checked.submission.sample
            scope = EvidenceScope(
                lab_id=self.config.lab_id,
                database=self.config.database,
                schema_name=self.schema,
            )
            if checked.submission.scope != scope:
                raise AdvertisingRecordDenied("admission scope differs from owner")
            body = canonical(checked.model_dump(mode="json"))
            if not 0 < len(body.encode()) <= MAX_ADMISSION_BYTES:
                raise AdvertisingRecordDenied("admission body exceeds capacity")
            tenant, mission = sample.tenant_id, sample.mission_id
            if self._load_locked(db, tenant, mission) is not None:
                raise AdvertisingRecordDenied("admission identity already occupied")
            digest = checked.sha256()
            written = db.execute(
                sql.SQL("INSERT INTO {} (tenant,mission,body,digest) VALUES (%s,%s,%s,%s)").format(
                    self.table
                ),
                (tenant, mission, body, digest),
            )
            if written.rowcount != 1:
                raise AdvertisingRecordDenied("admission insertion unconfirmed")
            db.execute("SET CONSTRAINTS ALL IMMEDIATE")
            if self._load_locked(db, tenant, mission) != (checked, digest):
                raise AdvertisingRecordDenied("admission readback differs")
            return digest
        except PostgresScopeError:
            raise
        except psycopg.Error as exc:
            raise PostgresUnavailable("admission insertion unavailable or uncertain") from exc
        except (ValueError, TypeError, AttributeError, OverflowError) as exc:
            raise AdvertisingRecordDenied("admission insertion denied") from exc

    def _load_locked(
        self, db: Any, tenant: str, mission: str
    ) -> tuple[HeldAdvertisingAdmissionReceipt, Digest] | None:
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
            raise AdvertisingRecordDenied("invalid admission row bounds")
        row = db.execute(
            sql.SQL("SELECT body,digest FROM {} WHERE tenant=%s AND mission=%s").format(self.table),
            (tenant, mission),
        ).fetchone()
        if row is None or type(row[0]) is not str or len(row[0].encode()) != meta[0]:
            raise AdvertisingRecordDenied("admission row changed during read")
        receipt = HeldAdvertisingAdmissionReceipt.model_validate_json(row[0])
        sample = receipt.submission.sample
        if (
            receipt.submission.scope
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
            raise AdvertisingRecordDenied("admission row identity differs")
        return receipt, row[1]

    def historical(
        self, tenant: str, mission: str
    ) -> tuple[HeldAdvertisingAdmissionReceipt, Digest] | None:
        """Read a row for audit only; no current-use authority follows."""
        try:
            with self.config.connect() as db:
                return self._load_locked(db, tenant, mission)
        except PostgresScopeError:
            raise
        except psycopg.Error as exc:
            raise PostgresUnavailable("admission historical read unavailable") from exc
        except (ValueError, TypeError, AttributeError, OverflowError) as exc:
            raise AdvertisingRecordDenied("admission historical read denied") from exc
