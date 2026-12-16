"""Fresh owned PostgreSQL catalog fingerprint and hostile drift control."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

from psycopg import sql

from zero_day.postgres import PostgresConfig

ROOT = Path(__file__).resolve().parents[2]
EXPECTED_SHA256 = "5d5ce4da8bfea0c5c0c7cb8d7a4ea17dcdc73e2c4035b5ec18dc915c6095fd18"


def _module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(config: PostgresConfig) -> None:
    lineage = _module("postgres_schema_lineage", ROOT / "tools/postgres_schema_lineage.py")
    lineage.install_current_lab_schema(config)
    original = lineage.catalog(config)
    digest = lineage.fingerprint(original)
    assert digest == EXPECTED_SHA256, f"v1 catalog changed: {digest}"
    # Reopening the complete schema must accept all legitimate admission FKs.
    lineage.install_current_lab_schema(config)
    assert lineage.fingerprint(lineage.catalog(config)) == digest

    # Current initializers validate their own tables. This extra owned-cluster
    # control proves the aggregate manifest catches an otherwise unrelated DDL
    # change, even when the table name set remains unchanged.
    with config.connect() as db:
        db.execute(
            sql.SQL("ALTER TABLE {} ADD COLUMN unauthorized text").format(
                sql.Identifier(lineage.SCHEMA, "jobs")
            )
        )
    assert lineage.fingerprint(lineage.catalog(config)) != digest

    # A schema-level grant changes who may resolve objects in this namespace.
    # Catalog lineage must not report the same identity after that change.
    after_column_change = lineage.fingerprint(lineage.catalog(config))
    with config.connect() as db:
        grant = sql.SQL("GRANT USAGE ON SCHEMA {} TO PUBLIC").format(sql.Identifier(lineage.SCHEMA))
        db.execute(grant)
    assert lineage.fingerprint(lineage.catalog(config)) != after_column_change


def test_versioned_lab_catalog_detects_drift() -> None:
    lab = _module("schema_lineage_pg_lab", ROOT / "tools/postgres_lab.py")
    pg_bin = lab.validate_server_binaries(ROOT / "artifacts/postgres-lab/install/bin")
    with lab.owned_postgres_session(
        pg_bin, artifact_root=ROOT / "artifacts/postgres-lineage"
    ) as session:
        _run(session.config)
