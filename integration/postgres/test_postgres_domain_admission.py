"""Owned preparatory domain-admission table refuses malformed installation and rows."""

from __future__ import annotations

from uuid import uuid4

import psycopg
import pytest
from psycopg import sql

from zero_day.postgres_domain_admission import (
    DomainAdmissionDenied,
    PostgresDomainAdmissionLedger,
)


@pytest.fixture
def owner(pg_config):
    return PostgresDomainAdmissionLedger(pg_config, schema="genesis_" + uuid4().hex)


def test_owned_table_reopens_and_rejects_malformed_sql_rows(owner):
    assert PostgresDomainAdmissionLedger(owner.config, schema=owner.schema).schema == owner.schema
    assert owner.historical("tenant", "mission") is None
    with owner.config.connect() as db:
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


def test_well_shaped_but_invalid_body_is_denied_on_audit_read(owner):
    with owner.config.connect() as db:
        db.execute(
            sql.SQL("INSERT INTO {} (tenant,mission,body,digest) VALUES (%s,%s,%s,%s)").format(
                owner.table
            ),
            ("tenant", "mission", "{}", "a" * 64),
        )
    with pytest.raises(DomainAdmissionDenied):
        owner.historical("tenant", "mission")


def test_extra_column_rejected_on_reopen(owner):
    with owner.config.connect() as db:
        db.execute(sql.SQL("ALTER TABLE {} ADD COLUMN extra TEXT").format(owner.table))
    with pytest.raises(DomainAdmissionDenied):
        PostgresDomainAdmissionLedger(owner.config, schema=owner.schema)
