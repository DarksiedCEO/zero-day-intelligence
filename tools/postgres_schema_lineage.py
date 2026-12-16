"""Versioned laboratory catalog baseline for the current owned PostgreSQL schema.

This is a drift detector, not a migration executor or production schema claim.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

from zero_day.durable_source_gate import DurableSourceGate
from zero_day.evidence import EvidenceAuthority
from zero_day.forecast_book import ResolutionAuthority, ScoringAuthority, SubmissionAuthority
from zero_day.job_queue import JobQueue
from zero_day.postgres import PostgresConfig, PostgresLedger
from zero_day.postgres_advertising_admission import (
    AdvertisingAdmissionWriteAuthority,
    PostgresAdvertisingAdmissionLedger,
)
from zero_day.postgres_domain_admission import (
    AdmissionWriteAuthority,
    PostgresDomainAdmissionLedger,
)
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.postgres_mission_grant import (
    GrantIssueAuthority,
    GrantRevokeAuthority,
    PostgresMissionGrantLedger,
)

BASELINE_VERSION = 1
SCHEMA = "genesis_lineage_v1"
EXPECTED_TABLES = frozenset(
    {
        "_genesis_owner",
        "missions",
        "events",
        "pending",
        "evidence_journal",
        "evidence_heads",
        "forecast_books",
        "source_admissions_v1",
        "domain_admissions_v2",
        "advertising_admissions_v1",
        "mission_grants",
        "jobs",
    }
)


def install_current_lab_schema(config: PostgresConfig) -> None:
    """Exercise each current runtime initializer in dependency order."""
    PostgresLedger(config, schema=SCHEMA)
    submission = SubmissionAuthority()
    book = PostgresForecastBook(
        config,
        schema=SCHEMA,
        submission_authority=submission,
        resolution_authority=ResolutionAuthority(),
        scoring_authority=ScoringAuthority(),
    )
    evidence_authority = EvidenceAuthority()
    evidence = PostgresEvidenceLedger(
        config,
        schema=SCHEMA,
        authority=evidence_authority,
        clock=lambda: datetime(2026, 1, 1, tzinfo=UTC),
    )
    DurableSourceGate(
        evidence,
        book,
        evidence_authority=evidence_authority,
        submission_authority=submission,
        clock=lambda: datetime(2026, 1, 1, tzinfo=UTC),
    )
    PostgresDomainAdmissionLedger(config, schema=SCHEMA, write_authority=AdmissionWriteAuthority())
    PostgresAdvertisingAdmissionLedger(
        config, schema=SCHEMA, write_authority=AdvertisingAdmissionWriteAuthority()
    )
    PostgresMissionGrantLedger(
        config,
        schema=SCHEMA,
        issue_authority=GrantIssueAuthority(),
        revoke_authority=GrantRevokeAuthority(),
    )
    JobQueue(config, schema=SCHEMA)


def catalog(config: PostgresConfig) -> dict[str, object]:
    """Capture named definitions and fail if novel object kinds evade this baseline."""
    with config.connect() as db:
        namespace = db.execute(
            "SELECT n.nspname,pg_get_userbyid(n.nspowner),n.nspacl "
            "FROM pg_namespace n WHERE n.nspname=%s",
            (SCHEMA,),
        ).fetchall()
        relations = db.execute(
            "SELECT c.relname,c.relkind,c.relpersistence,c.relrowsecurity,"
            "c.relforcerowsecurity,c.relhasrules,pg_get_userbyid(c.relowner),c.relacl "
            "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
            "WHERE n.nspname=%s ORDER BY c.relname,c.relkind",
            (SCHEMA,),
        ).fetchall()
        columns = db.execute(
            "SELECT table_name,ordinal_position,column_name,data_type,udt_name,"
            "character_maximum_length,numeric_precision,numeric_scale,"
            "collation_name,is_nullable,column_default,is_generated,"
            "generation_expression,is_identity "
            "FROM information_schema.columns WHERE table_schema=%s "
            "ORDER BY table_name,ordinal_position",
            (SCHEMA,),
        ).fetchall()
        indexes = db.execute(
            "SELECT c.relname,pg_get_indexdef(c.oid) FROM pg_class c "
            "JOIN pg_namespace n ON n.oid=c.relnamespace "
            "WHERE n.nspname=%s AND c.relkind IN ('i','I') ORDER BY c.relname",
            (SCHEMA,),
        ).fetchall()
        constraints = db.execute(
            "SELECT t.relname,c.conname,c.contype,pg_get_constraintdef(c.oid) "
            "FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid "
            "JOIN pg_namespace n ON n.oid=t.relnamespace "
            "WHERE n.nspname=%s ORDER BY t.relname,c.conname",
            (SCHEMA,),
        ).fetchall()
        triggers = db.execute(
            "SELECT t.relname,g.tgname,g.tgenabled,pg_get_triggerdef(g.oid) "
            "FROM pg_trigger g JOIN pg_class t ON t.oid=g.tgrelid "
            "JOIN pg_namespace n ON n.oid=t.relnamespace "
            "WHERE n.nspname=%s AND NOT g.tgisinternal ORDER BY t.relname,g.tgname",
            (SCHEMA,),
        ).fetchall()
        functions = db.execute(
            "SELECT p.proname,pg_get_userbyid(p.proowner),p.proacl,"
            "pg_get_functiondef(p.oid) FROM pg_proc p "
            "JOIN pg_namespace n ON n.oid=p.pronamespace "
            "WHERE n.nspname=%s ORDER BY p.proname",
            (SCHEMA,),
        ).fetchall()
        policies = db.execute(
            "SELECT c.relname,p.polname,p.polcmd,p.polpermissive,p.polroles,"
            "pg_get_expr(p.polqual,p.polrelid),pg_get_expr(p.polwithcheck,p.polrelid) "
            "FROM pg_policy p JOIN pg_class c ON c.oid=p.polrelid "
            "JOIN pg_namespace n ON n.oid=c.relnamespace "
            "WHERE n.nspname=%s ORDER BY c.relname,p.polname",
            (SCHEMA,),
        ).fetchall()
        default_acls = db.execute(
            "SELECT pg_get_userbyid(d.defaclrole),d.defaclobjtype,d.defaclacl "
            "FROM pg_default_acl d JOIN pg_namespace n ON n.oid=d.defaclnamespace "
            "WHERE n.nspname=%s ORDER BY d.defaclrole,d.defaclobjtype",
            (SCHEMA,),
        ).fetchall()
    if len(namespace) != 1:
        raise ValueError("laboratory namespace missing")
    if any(row[1] not in {"r", "i", "I"} for row in relations):
        raise ValueError("unsupported relation kind in laboratory baseline")
    tables = {row[0] for row in relations if row[1] == "r"}
    if tables != EXPECTED_TABLES:
        raise ValueError("laboratory table set differs from versioned baseline")
    return {
        "version": BASELINE_VERSION,
        "namespace": namespace,
        "relations": relations,
        "columns": columns,
        "indexes": indexes,
        "constraints": constraints,
        "triggers": triggers,
        "functions": functions,
        "policies": policies,
        "default_acls": default_acls,
    }


def fingerprint(snapshot: dict[str, object]) -> str:
    return hashlib.sha256(
        json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
