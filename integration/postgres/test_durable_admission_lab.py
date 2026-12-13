"""Opt-in synthetic sidecar exercises owned PostgreSQL without live sources."""

import hashlib
import sys
from pathlib import Path
from uuid import uuid4

from zero_day.ledger import canonical

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from run_durable_admission_lab import _sports_source, exercise  # noqa: E402


def test_synthetic_admission_sidecar_is_held_and_bound_to_owner(pg_config):
    identity = ("a" * 40, "b" * 40)
    schema = "genesis_" + uuid4().hex
    payload = exercise(pg_config, identity, schema=schema)
    assert set(payload) == {
        "format_version", "synthetic", "source_commit", "source_tree", "lab_id",
        "schema", "tenant_id", "mission_id", "source_sha256", "sample_sha256",
        "manifest_sha256", "forecast_sha256", "admission_sha256",
        "evidence_head_sha256", "evidence_head_seq", "disposition", "qualification",
        "certification", "current_use_checked_in_live_session",
    }
    assert payload["source_commit"] == identity[0]
    assert payload["source_tree"] == identity[1]
    assert payload["lab_id"] == pg_config.lab_id
    assert payload["schema"] == schema
    assert payload["synthetic"] is True
    assert payload["disposition"] == payload["certification"] == "HELD"
    assert payload["qualification"] == "UNQUALIFIED_LABORATORY"
    assert payload["current_use_checked_in_live_session"] is True
    assert payload["source_sha256"] == hashlib.sha256(_sports_source(0)).hexdigest()
    assert payload["sample_sha256"] != payload["manifest_sha256"]
    assert len(canonical(payload).encode()) < 4096
