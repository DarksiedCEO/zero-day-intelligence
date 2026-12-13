"""Owned preparatory domain-admission table refuses malformed installation and rows."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql

from zero_day.contracts import Mission
from zero_day.domain_manifest import SportsCaseRef, SportsDomainManifest
from zero_day.durable_domain_gate import DomainEligibilityPlan
from zero_day.durable_domain_manifest import DurableSportsManifestSnapshot
from zero_day.evidence import domain_case_digest
from zero_day.forecast_book import (
    CandidateForecast,
    CaseProbability,
    ResolutionAuthority,
    ScoringAuthority,
    SubmissionAuthority,
    forecast_digest,
)
from zero_day.ledger import canonical
from zero_day.policy import Capability, Principal
from zero_day.postgres import PostgresUnavailable
from zero_day.postgres_domain_admission import (
    AdmissionWriteAuthority,
    DomainAdmissionDenied,
    HeldDomainAdmissionReceipt,
    PostgresDomainAdmissionLedger,
)
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.postgres_mission_grant import MissionGrant
from zero_day.source_gate import EvidenceScope
from zero_day.sports import SportsForecastCase, SportsForecastSample, freeze_sports


def _receipt() -> HeldDomainAdmissionReceipt:
    forecast_at = datetime(2026, 12, 1, 12, tzinfo=UTC)
    cutoff = forecast_at + timedelta(hours=1)
    case = SportsForecastCase(
        case_id="a",
        event_start=forecast_at + timedelta(days=1),
        quote_at=forecast_at - timedelta(minutes=10),
        baseline_probability=0.4,
        source_sha256="a" * 64,
    )
    sample = SportsForecastSample(
        tenant_id="tenant",
        mission_id="mission",
        forecast_at=forecast_at,
        cutoff=cutoff,
        cases=(case,),
    )
    ref = SportsCaseRef(
        tenant_id="tenant",
        record_id="record",
        record_version=3,
        case_id="a",
        source_sha256=case.source_sha256,
        case_sha256=domain_case_digest("sports", case),
        binding_sha256="b" * 64,
    )
    manifest = SportsDomainManifest(
        tenant_id="tenant",
        mission_id="mission",
        sample=sample,
        sample_sha256=sample.sha256(),
        refs=(ref,),
    )
    snapshot = DurableSportsManifestSnapshot(
        scope=EvidenceScope(lab_id="lab", database="db", schema_name="genesis_test"),
        manifest=manifest,
        sample_sha256=sample.sha256(),
        manifest_sha256=manifest.sha256(),
        evidence_head_seq=4,
        evidence_head_sha256="c" * 64,
    )
    mission = Mission(tenant_id="tenant", mission_id="mission", cutoff=cutoff)
    principal = Principal(
        principal_id="controller",
        tenant_id="tenant",
        mission_id="mission",
        capabilities=frozenset({Capability.EXPERIMENT}),
        expires_at=forecast_at + timedelta(minutes=40),
    )
    grant = MissionGrant(
        mission=mission,
        principal=principal,
        issuer_id="local_owner",
        issued_at=forecast_at - timedelta(minutes=30),
    )
    candidates = (
        CandidateForecast(
            candidate_id="candidate",
            predictions=(CaseProbability(case_id="a", probability=0.6),),
        ),
    )
    forecast = freeze_sports(sample, candidates)
    plan = DomainEligibilityPlan(
        snapshot=snapshot,
        grant=grant,
        grant_sha256=grant.sha256(),
        forecast=forecast,
        forecast_sha256=forecast_digest(forecast),
        checked_at=forecast_at + timedelta(minutes=5),
    )
    return HeldDomainAdmissionReceipt(
        plan=plan,
        recorded_at=forecast_at + timedelta(minutes=6),
    )


@pytest.fixture
def owner(pg_config):
    schema = "genesis_" + uuid4().hex
    PostgresForecastBook(
        pg_config,
        schema=schema,
        submission_authority=SubmissionAuthority(),
        resolution_authority=ResolutionAuthority(),
        scoring_authority=ScoringAuthority(),
    )
    authority = AdmissionWriteAuthority()
    return PostgresDomainAdmissionLedger(pg_config, schema=schema, write_authority=authority)


def test_owned_table_reopens_and_rejects_malformed_sql_rows(owner):
    assert (
        PostgresDomainAdmissionLedger(
            owner.config, schema=owner.schema, write_authority=AdmissionWriteAuthority()
        ).schema
        == owner.schema
    )
    assert owner.historical("tenant", "mission") is None
    with owner.config.connect() as db:
        # Give the body-bound probe a valid parent so the FK cannot mask it.
        db.execute(
            sql.SQL(
                "INSERT INTO {} (tenant,mission,forecast,forecast_sha256) "
                "VALUES (%s,%s,%s,%s)"
            ).format(sql.Identifier(owner.schema, "forecast_books")),
            ("tenant", "mission", "{}", "a" * 64),
        )
        for tenant, mission, body, digest in (
            ("invalid scope", "mission", "{}", "a" * 64),
            ("tenant", "invalid scope", "{}", "a" * 64),
            ("tenant", "mission", "", "a" * 64),
            ("tenant", "mission", "{}", "g" * 64),
        ):
            with pytest.raises(psycopg.errors.CheckViolation):
                with db.transaction():
                    db.execute(
                        sql.SQL(
                            "INSERT INTO {} (tenant,mission,body,digest) VALUES (%s,%s,%s,%s)"
                        ).format(owner.table),
                        (tenant, mission, body, digest),
                    )


def test_forecast_book_reopens_after_admission_fk_install(owner):
    book = PostgresForecastBook(
        owner.config, schema=owner.schema,
        submission_authority=SubmissionAuthority(),
        resolution_authority=ResolutionAuthority(),
        scoring_authority=ScoringAuthority(),
    )
    assert book.schema == owner.schema


def test_forecast_foreign_key_refuses_unmatched_admission(owner):
    with owner.config.connect() as db:
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            with db.transaction():
                db.execute(
                    sql.SQL(
                        "INSERT INTO {} (tenant,mission,body,digest) VALUES (%s,%s,%s,%s)"
                    ).format(owner.table),
                    ("tenant", "mission", "{}", "a" * 64),
                )


def test_extra_column_rejected_on_reopen(owner):
    with owner.config.connect() as db:
        db.execute(sql.SQL("ALTER TABLE {} ADD COLUMN extra TEXT").format(owner.table))
    with pytest.raises(DomainAdmissionDenied):
        PostgresDomainAdmissionLedger(
            owner.config, schema=owner.schema, write_authority=AdmissionWriteAuthority()
        )


def test_immutable_guard_blocks_update_delete_and_truncate(owner):
    with owner.config.connect() as db:
        db.execute(
            sql.SQL(
                "INSERT INTO {} (tenant,mission,forecast,forecast_sha256) VALUES (%s,%s,%s,%s)"
            ).format(sql.Identifier(owner.schema, "forecast_books")),
            ("tenant", "mission", "{}", "a" * 64),
        )
        db.execute(
            sql.SQL("INSERT INTO {} (tenant,mission,body,digest) VALUES (%s,%s,%s,%s)").format(
                owner.table
            ),
            ("tenant", "mission", "{}", "a" * 64),
        )
    with owner.config.connect() as db:
        for statement in (
            sql.SQL("UPDATE {} SET body='changed' WHERE tenant='tenant'").format(owner.table),
            sql.SQL("DELETE FROM {} WHERE tenant='tenant'").format(owner.table),
            sql.SQL("TRUNCATE {}").format(owner.table),
        ):
            with pytest.raises(psycopg.errors.RaiseException):
                with db.transaction():
                    db.execute(statement)
    with pytest.raises(DomainAdmissionDenied):
        owner.historical("tenant", "mission")


def test_disabled_immutable_guard_rejected_on_reopen(owner):
    with owner.config.connect() as db:
        db.execute(sql.SQL("ALTER TABLE {} DISABLE TRIGGER immutable").format(owner.table))
    with pytest.raises(DomainAdmissionDenied):
        PostgresDomainAdmissionLedger(
            owner.config, schema=owner.schema, write_authority=AdmissionWriteAuthority()
        )


def test_replaced_immutable_guard_body_rejected_on_reopen(owner):
    with owner.config.connect() as db:
        db.execute(
            sql.SQL(
                "CREATE OR REPLACE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql AS {}"
            ).format(
                sql.Identifier(owner.schema, "domain_admissions_v2_immutable"),
                sql.Literal("BEGIN RETURN NULL; END;"),
            )
        )
    with pytest.raises(DomainAdmissionDenied):
        PostgresDomainAdmissionLedger(
            owner.config, schema=owner.schema, write_authority=AdmissionWriteAuthority()
        )


def test_existing_preparatory_v1_is_not_silently_upgraded(pg_config):
    schema = "genesis_" + uuid4().hex
    PostgresForecastBook(
        pg_config,
        schema=schema,
        submission_authority=SubmissionAuthority(),
        resolution_authority=ResolutionAuthority(),
        scoring_authority=ScoringAuthority(),
    )
    old = sql.Identifier(schema, "domain_admissions_v1")
    with pg_config.connect() as db:
        db.execute(sql.SQL("CREATE TABLE {} (marker TEXT NOT NULL)").format(old))
        db.execute(sql.SQL("INSERT INTO {} (marker) VALUES ('old')").format(old))
    new = PostgresDomainAdmissionLedger(
        pg_config, schema=schema, write_authority=AdmissionWriteAuthority()
    )
    assert new.historical("tenant", "mission") is None
    with pg_config.connect() as db:
        assert db.execute(sql.SQL("SELECT marker FROM {}").format(old)).fetchall() == [("old",)]


def test_private_insert_requires_forecast_and_confirms_exact_readback(owner):
    payload = _receipt().model_dump(mode="json")
    payload["plan"]["snapshot"]["scope"] = {
        "lab_id": owner.config.lab_id,
        "database": owner.config.database,
        "schema_name": owner.schema,
    }
    receipt = HeldDomainAdmissionReceipt.model_validate_json(json.dumps(payload))
    authority = AdmissionWriteAuthority()
    writer = PostgresDomainAdmissionLedger(
        owner.config, schema=owner.schema, write_authority=authority
    )
    with owner.config.connect() as db:
        with pytest.raises(PostgresUnavailable):
            with db.transaction():
                writer._insert_locked(db, receipt, authority=authority)
        assert writer._load_locked(db, "tenant", "mission") is None
        db.execute(
            sql.SQL(
                "INSERT INTO {} (tenant,mission,forecast,forecast_sha256) VALUES (%s,%s,%s,%s)"
            ).format(sql.Identifier(owner.schema, "forecast_books")),
            (
                "tenant",
                "mission",
                canonical(receipt.plan.forecast.model_dump(mode="json")),
                receipt.plan.forecast_sha256,
            ),
        )
        digest = writer._insert_locked(db, receipt, authority=authority)
        assert digest == receipt.sha256()
        assert writer._load_locked(db, "tenant", "mission") == (receipt, digest)
        with pytest.raises(DomainAdmissionDenied):
            writer._insert_locked(db, receipt, authority=authority)
    assert writer.historical("tenant", "mission") == (receipt, receipt.sha256())
