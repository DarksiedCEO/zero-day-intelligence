"""Guarded resolution of previously admitted public-synthetic sports rounds."""

import sys
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from run_durable_admission_lab import _admit_synthetic_round, _v2_owners  # noqa: E402

from zero_day.durable_sports_resolution import (  # noqa: E402
    DurableSportsResolutionGate,
    SportsResolutionDenied,
)
from zero_day.forecast_book import ResolutionAuthority, outcome_digest  # noqa: E402
from zero_day.postgres import PostgresUnavailable  # noqa: E402


def _lab(pg_config):
    owners = _v2_owners(pg_config, "genesis_" + uuid4().hex)
    admitted = _admit_synthetic_round(0, owners)
    now = [max(item.resolved_at for item in admitted.round.results.outcomes) + timedelta(minutes=1)]
    gate = DurableSportsResolutionGate(
        owners.evidence, owners.book, owners.admissions,
        evidence_authority=owners.evidence_authority,
        submission_authority=owners.submission_authority,
        resolution_authority=owners.resolution_authority,
        scoring_authority=owners.scoring_authority,
        clock=lambda: now[0],
    )
    return owners, admitted, gate, now


def test_sports_resolution_binds_admission_and_owner_rows(pg_config):
    owners, admitted, gate, _ = _lab(pg_config)
    receipt = gate.resolve(admitted.receipt, admitted.digest, admitted.round.results)
    assert receipt.certification == "HELD"
    assert receipt.qualification == "UNQUALIFIED_LABORATORY"
    assert receipt.admission_sha256 == admitted.digest
    assert receipt.score == owners.book.score(
        admitted.round.sample.tenant_id, admitted.round.sample.mission_id,
        authority=owners.scoring_authority,
    )
    assert receipt.outcomes_sha256 == outcome_digest(receipt.outcomes)
    assert len(receipt.sha256()) == 64
    with pytest.raises(SportsResolutionDenied):
        gate.resolve(admitted.receipt, admitted.digest, admitted.round.results)


def test_sports_resolution_allows_later_tenant_source_without_old_head_equality(pg_config):
    owners, admitted, gate, _ = _lab(pg_config)
    later = _admit_synthetic_round(1, owners)
    assert (
        later.receipt.plan.snapshot.evidence_head_seq
        > admitted.receipt.plan.snapshot.evidence_head_seq
    )
    with pytest.raises(SportsResolutionDenied):
        gate.resolve(later.receipt, later.digest, admitted.round.results)
    receipt = gate.resolve(admitted.receipt, admitted.digest, admitted.round.results)
    assert receipt.admission_sha256 == admitted.digest


def test_sports_resolution_denies_retracted_source_and_wrong_admission(pg_config):
    owners, admitted, gate, _ = _lab(pg_config)
    with pytest.raises(SportsResolutionDenied):
        gate.resolve(admitted.receipt, "0" * 64, admitted.round.results)
    ref = admitted.receipt.plan.snapshot.manifest.refs[0]
    owners.evidence.retract(
        ref.record_id, admitted.round.sample.tenant_id,
        authority=owners.evidence_authority,
    )
    with pytest.raises(SportsResolutionDenied):
        gate.resolve(admitted.receipt, admitted.digest, admitted.round.results)
    with pytest.raises(ValueError):
        owners.book.score(
            admitted.round.sample.tenant_id, admitted.round.sample.mission_id,
            authority=owners.scoring_authority,
        )


def test_sports_resolution_denies_early_or_wrong_outcome(pg_config):
    _, admitted, gate, now = _lab(pg_config)
    now[0] = admitted.round.sample.cases[0].event_start
    with pytest.raises(SportsResolutionDenied):
        gate.resolve(admitted.receipt, admitted.digest, admitted.round.results)
    now[0] = (
        max(item.resolved_at for item in admitted.round.results.outcomes)
        + timedelta(minutes=1)
    )
    wrong = admitted.round.results.model_copy(update={"forecast_sha256": "0" * 64})
    with pytest.raises(SportsResolutionDenied):
        gate.resolve(admitted.receipt, admitted.digest, wrong)
    result = gate.resolve(admitted.receipt, admitted.digest, admitted.round.results)
    assert result.certification == "HELD"


def test_sports_resolution_denies_wrong_authority(pg_config):
    _, admitted, gate, _ = _lab(pg_config)
    gate._resolution_authority = ResolutionAuthority()
    with pytest.raises(SportsResolutionDenied):
        gate.resolve(admitted.receipt, admitted.digest, admitted.round.results)


def test_sports_resolution_lost_commit_ack_is_uncertain_and_retry_denied(pg_config, monkeypatch):
    owners, admitted, gate, _ = _lab(pg_config)
    connect = type(owners.book.config).connect

    @contextmanager
    def lost(config):
        with connect(config) as db:
            yield db
        raise psycopg.OperationalError("connection lost after commit")

    with monkeypatch.context() as patch:
        patch.setattr(type(owners.book.config), "connect", lost)
        with pytest.raises(PostgresUnavailable):
            gate.resolve(admitted.receipt, admitted.digest, admitted.round.results)
    assert owners.book.score(
        admitted.round.sample.tenant_id, admitted.round.sample.mission_id,
        authority=owners.scoring_authority,
    ).certification == "HELD"
    with pytest.raises(SportsResolutionDenied):
        gate.resolve(admitted.receipt, admitted.digest, admitted.round.results)
