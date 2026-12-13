"""Owned PostgreSQL eligibility planner is held, scoped and read-only."""

from __future__ import annotations

import hashlib
import threading
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from zero_day.contracts import Mission
from zero_day.durable_domain_gate import DomainGateDenied, DurableDomainGate
from zero_day.evidence import EvidenceAuthority
from zero_day.forecast_book import (
    CandidateForecast,
    CaseProbability,
    ResolutionAuthority,
    ScoringAuthority,
    SubmissionAuthority,
)
from zero_day.ledger import canonical
from zero_day.policy import Capability, Principal
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.source_import import SourceImporter
from zero_day.sports import freeze_sports, sports_sample_from_sources

FORECAST = datetime(2026, 12, 1, 12, tzinfo=UTC)
CUTOFF = FORECAST + timedelta(hours=1)
NOW = FORECAST + timedelta(minutes=10)


def _source(case_id: str, probability: float) -> bytes:
    return canonical(
        {
            "format_version": 1,
            "synthetic": True,
            "case_id": case_id,
            "quote_at": (FORECAST - timedelta(minutes=10)).isoformat(),
            "event_start": (CUTOFF + timedelta(days=1)).isoformat(),
            "baseline_probability": probability,
        }
    ).encode()


@pytest.fixture
def setup_gate(pg_config):
    schema = "genesis_" + uuid4().hex
    evidence_auth, submission_auth = EvidenceAuthority(), SubmissionAuthority()
    owner = PostgresEvidenceLedger(pg_config, schema=schema, authority=evidence_auth)
    book = PostgresForecastBook(
        pg_config,
        schema=schema,
        submission_authority=submission_auth,
        resolution_authority=ResolutionAuthority(),
        scoring_authority=ScoringAuthority(),
    )
    sources = (_source("a", 0.4), _source("b", 0.6))
    sample = sports_sample_from_sources(
        sources,
        tenant_id="tenant",
        mission_id="mission",
        forecast_at=FORECAST,
        cutoff=CUTOFF,
    )
    bindings = tuple(
        SourceImporter(
            owner, clock=lambda: FORECAST - timedelta(minutes=1)
        ).import_bound_domain_bytes(
            f"record_{index}",
            "tenant",
            "sports",
            raw,
            hashlib.sha256(raw).hexdigest(),
            authority=evidence_auth,
        )
        for index, raw in enumerate(sources)
    )
    candidate = CandidateForecast(
        candidate_id="candidate",
        predictions=(
            CaseProbability(case_id="a", probability=0.5),
            CaseProbability(case_id="b", probability=0.5),
        ),
    )
    frozen = freeze_sports(sample, (candidate,))
    mission = Mission(tenant_id="tenant", mission_id="mission", cutoff=CUTOFF)
    principal = Principal(
        principal_id="controller",
        tenant_id="tenant",
        mission_id="mission",
        capabilities=frozenset({Capability.EXPERIMENT}),
        expires_at=CUTOFF + timedelta(days=1),
    )
    gate = DurableDomainGate(
        owner,
        book,
        evidence_authority=evidence_auth,
        submission_authority=submission_auth,
        mission=mission,
        principal=principal,
        clock=lambda: NOW,
    )
    return (
        gate,
        owner,
        book,
        evidence_auth,
        submission_auth,
        mission,
        principal,
        sample,
        bindings,
        frozen,
    )


def test_held_plan_binds_owner_head_without_writing_forecast(setup_gate):
    gate, owner, book, _, _, _, _, sample, bindings, frozen = setup_gate
    plan = gate.plan(sample, bindings, frozen)
    assert plan.disposition == plan.certification == "HELD"
    assert plan.snapshot.evidence_head_seq == 8
    assert plan.snapshot.manifest.mission_id == sample.mission_id
    assert plan.snapshot.sample_sha256 == frozen.dataset_sha256
    assert plan.snapshot.manifest_sha256 != frozen.dataset_sha256
    assert plan.forecast_sha256 != plan.sha256()
    with book.config.connect() as db:
        assert book._load(db, "tenant", "mission", include_outcomes=False) is None
    assert (
        owner.verify_current_domain_binding(
            "tenant", bindings[0], authority=gate._evidence_authority
        )
        == bindings[0]
    )


@pytest.mark.parametrize(
    "fault", ["mission", "tenant", "cutoff", "baseline", "dataset", "reorder", "forgery"]
)
def test_scope_data_and_mapping_faults_hold(setup_gate, fault):
    gate, _, _, _, _, _, _, sample, bindings, frozen = setup_gate
    if fault == "mission":
        sample = sample.model_copy(update={"mission_id": "other"})
        frozen = freeze_sports(sample, frozen.candidates)
    elif fault == "tenant":
        sample = sample.model_copy(update={"tenant_id": "other"})
        frozen = freeze_sports(sample, frozen.candidates)
    elif fault == "cutoff":
        sample = sample.model_copy(update={"cutoff": CUTOFF + timedelta(minutes=1)})
        frozen = freeze_sports(sample, frozen.candidates)
    elif fault == "baseline":
        frozen = frozen.model_copy(
            update={
                "baseline": (
                    CaseProbability(case_id="a", probability=0.9),
                    frozen.baseline[1],
                )
            }
        )
    elif fault == "dataset":
        frozen = frozen.model_copy(update={"dataset_sha256": "0" * 64})
    elif fault == "reorder":
        bindings = bindings[::-1]
    else:
        bindings = (bindings[0].model_copy(update={"case_sha256": "0" * 64}), bindings[1])
    with pytest.raises(DomainGateDenied):
        gate.plan(sample, bindings, frozen)


def test_retraction_denies_later_plan_and_prior_plan_stays_held(setup_gate):
    gate, owner, _, authority, _, _, _, sample, bindings, frozen = setup_gate
    prior = gate.plan(sample, bindings, frozen)
    owner.retract("record_1", "tenant", authority=authority)
    with pytest.raises(DomainGateDenied):
        gate.plan(sample, bindings, frozen)
    assert prior.disposition == "HELD"


def test_controller_clock_and_authority_fail_before_database(setup_gate, monkeypatch):
    gate, owner, _, _, _, _, _, sample, bindings, frozen = setup_gate
    monkeypatch.setattr(gate, "_clock", lambda: CUTOFF + timedelta(seconds=1))
    with monkeypatch.context() as patch:
        patch.setattr(
            owner.config.__class__, "connect", lambda _self: pytest.fail("database reached")
        )
        with pytest.raises(DomainGateDenied):
            gate.plan(sample, bindings, frozen)


def test_missing_controller_experiment_permission_denies_plan(setup_gate):
    (
        _, owner, book, evidence_auth, submission_auth, mission, principal,
        sample, bindings, frozen,
    ) = setup_gate
    denied = DurableDomainGate(
        owner,
        book,
        evidence_authority=evidence_auth,
        submission_authority=submission_auth,
        mission=mission,
        principal=principal.model_copy(update={"capabilities": frozenset()}),
        clock=lambda: NOW,
    )
    with pytest.raises(DomainGateDenied):
        denied.plan(sample, bindings, frozen)
    with book.config.connect() as db:
        assert book._load(db, "tenant", "mission", include_outcomes=False) is None


def test_retraction_waits_for_locked_plan_then_invalidates_later_plan(setup_gate, monkeypatch):
    gate, owner, _, authority, _, _, _, sample, bindings, frozen = setup_gate
    loaded = threading.Event()
    release = threading.Event()
    retract_started = threading.Event()
    original = owner._load

    def pause_after_load(db, tenant):
        replayed = original(db, tenant)
        if threading.current_thread().name.startswith("domain-plan"):
            loaded.set()
            if not release.wait(timeout=10):
                raise RuntimeError("test did not release held evidence transaction")
        return replayed

    monkeypatch.setattr(owner, "_load", pause_after_load)

    def retract():
        retract_started.set()
        owner.retract("record_1", "tenant", authority=authority)

    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="domain-plan") as plan_pool:
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="domain-retract") as retract_pool:
            pending_plan = plan_pool.submit(gate.plan, sample, bindings, frozen)
            try:
                assert loaded.wait(timeout=5)
                pending_retract = retract_pool.submit(retract)
                assert retract_started.wait(timeout=5)
                with pytest.raises(FutureTimeout):
                    pending_retract.result(timeout=0.2)
            finally:
                release.set()
            prior = pending_plan.result(timeout=5)
            pending_retract.result(timeout=5)
    assert prior.snapshot.evidence_head_seq == 8
    assert prior.disposition == "HELD"
    with pytest.raises(DomainGateDenied):
        gate.plan(sample, bindings, frozen)
