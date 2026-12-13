"""Atomic held sports admission uses one owned PostgreSQL transaction."""

from __future__ import annotations

import hashlib
import threading
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import psycopg
import pytest

from zero_day.contracts import Mission
from zero_day.durable_domain_admission import DurableDomainAdmissionGate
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
from zero_day.postgres import PostgresUnavailable
from zero_day.postgres_domain_admission import (
    AdmissionWriteAuthority,
    DomainAdmissionDenied,
    PostgresDomainAdmissionLedger,
)
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.postgres_mission_grant import (
    GrantIssueAuthority,
    GrantRevokeAuthority,
    MissionGrant,
    PostgresMissionGrantLedger,
)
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
def lab(pg_config):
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
        sources, tenant_id="tenant", mission_id="mission", forecast_at=FORECAST, cutoff=CUTOFF
    )
    importer = SourceImporter(owner, clock=lambda: FORECAST - timedelta(minutes=1))
    bindings = tuple(
        importer.import_bound_domain_bytes(
            f"record_{index}",
            "tenant",
            "sports",
            raw,
            hashlib.sha256(raw).hexdigest(),
            authority=evidence_auth,
        )
        for index, raw in enumerate(sources)
    )
    forecast = freeze_sports(
        sample,
        (
            CandidateForecast(
                candidate_id="candidate",
                predictions=(
                    CaseProbability(case_id="a", probability=0.5),
                    CaseProbability(case_id="b", probability=0.5),
                ),
            ),
        ),
    )
    mission = Mission(tenant_id="tenant", mission_id="mission", cutoff=CUTOFF)
    principal = Principal(
        principal_id="controller",
        tenant_id="tenant",
        mission_id="mission",
        capabilities=frozenset({Capability.EXPERIMENT}),
        expires_at=CUTOFF + timedelta(days=1),
    )
    grant_issue, grant_revoke = GrantIssueAuthority(), GrantRevokeAuthority()
    grants = PostgresMissionGrantLedger(
        pg_config, schema=schema, issue_authority=grant_issue, revoke_authority=grant_revoke
    )
    grants.issue(
        MissionGrant(
            mission=mission,
            principal=principal,
            issuer_id="local_owner",
            issued_at=FORECAST - timedelta(hours=1),
        ),
        authority=grant_issue,
    )
    planner = DurableDomainGate(
        owner,
        book,
        grants,
        evidence_authority=evidence_auth,
        submission_authority=submission_auth,
        mission=mission,
        principal=principal,
        clock=lambda: NOW,
    )
    admission_auth = AdmissionWriteAuthority()
    admissions = PostgresDomainAdmissionLedger(
        pg_config, schema=schema, write_authority=admission_auth
    )
    gate = DurableDomainAdmissionGate(planner, admissions, admission_authority=admission_auth)
    return (
        gate,
        planner,
        owner,
        book,
        admissions,
        grants,
        grant_revoke,
        evidence_auth,
        sample,
        bindings,
        forecast,
    )


def _no_forecast_or_admission(lab) -> None:
    _, _, _, book, admissions, _, _, _, _, _, _ = lab
    with book.config.connect() as db:
        assert book._load(db, "tenant", "mission", include_outcomes=False) is None
    assert admissions.historical("tenant", "mission") is None


def test_atomic_submit_retains_held_grant_source_and_forecast(lab) -> None:
    gate, _, _, book, admissions, _, _, _, sample, bindings, forecast = lab
    receipt, digest = gate.submit(sample, bindings, forecast)
    assert receipt.disposition == receipt.certification == "HELD"
    assert receipt.qualification == "UNQUALIFIED_LABORATORY"
    assert receipt.plan.snapshot.sample_sha256 == forecast.dataset_sha256
    assert receipt.plan.snapshot.manifest_sha256 != forecast.dataset_sha256
    assert receipt.plan.grant_sha256 == receipt.plan.grant.sha256()
    assert receipt.plan.snapshot.evidence_head_seq == 8
    assert digest == receipt.sha256()
    assert admissions.historical("tenant", "mission") == (receipt, digest)
    assert (
        book.frozen("tenant", "mission", authority=gate._planner._submission_authority) == forecast
    )
    assert gate.current_use(receipt, digest) == (receipt, digest)


def test_current_use_denies_revoked_grant(lab) -> None:
    gate, _, _, _, _, grants, grant_revoke, _, sample, bindings, forecast = lab
    receipt, digest = gate.submit(sample, bindings, forecast)
    grants.revoke("tenant", "mission", authority=grant_revoke, at=NOW)
    with pytest.raises(DomainAdmissionDenied):
        gate.current_use(receipt, digest)


def test_current_use_denies_retracted_source(lab) -> None:
    gate, _, owner, _, _, _, _, evidence_auth, sample, bindings, forecast = lab
    receipt, digest = gate.submit(sample, bindings, forecast)
    owner.retract("record_0", "tenant", authority=evidence_auth)
    with pytest.raises(DomainAdmissionDenied):
        gate.current_use(receipt, digest)


def test_current_use_holds_evidence_lock_until_retraction_can_proceed(lab, monkeypatch) -> None:
    gate, _, owner, _, _, _, _, evidence_auth, sample, bindings, forecast = lab
    receipt, digest = gate.submit(sample, bindings, forecast)
    held = threading.Event()
    release = threading.Event()
    retract_entered = threading.Event()
    results: list[object] = []
    failures: list[BaseException] = []
    load = owner._load
    lock_tenant = owner._lock_tenant

    def pause_after_evidence_load(db, tenant):
        loaded = load(db, tenant)
        if threading.current_thread().name == "current-use":
            held.set()
            if not release.wait(timeout=5):
                raise AssertionError("current-use evidence barrier timed out")
        return loaded

    def signal_retract(db, tenant):
        if threading.current_thread().name == "retract-source":
            retract_entered.set()
        return lock_tenant(db, tenant)

    def current_use() -> None:
        try:
            results.append(gate.current_use(receipt, digest))
        except BaseException as exc:
            failures.append(exc)

    def retract() -> None:
        try:
            results.append(owner.retract("record_0", "tenant", authority=evidence_auth))
        except BaseException as exc:
            failures.append(exc)

    monkeypatch.setattr(owner, "_load", pause_after_evidence_load)
    monkeypatch.setattr(owner, "_lock_tenant", signal_retract)
    reading = threading.Thread(target=current_use, name="current-use")
    retracting = threading.Thread(target=retract, name="retract-source")
    reading.start()
    try:
        assert held.wait(timeout=5), "current-use did not reach held evidence read"
        with owner.config.connect() as db:
            assert not db.execute(
                "SELECT pg_try_advisory_xact_lock(%s)", (owner._lock_key("tenant"),)
            ).fetchone()[0]
        retracting.start()
        assert retract_entered.wait(timeout=5), "retraction did not attempt its tenant lock"
        assert results == []
    finally:
        release.set()
        reading.join(timeout=5)
        if retracting.ident is not None:
            retracting.join(timeout=5)
    assert not reading.is_alive() and not retracting.is_alive()
    assert failures == []
    assert len(results) == 2 and results[0] == (receipt, digest)
    with pytest.raises(DomainAdmissionDenied):
        gate.current_use(receipt, digest)


def test_current_use_denies_wrong_digest_and_scope(lab) -> None:
    gate, _, _, _, _, _, _, _, sample, bindings, forecast = lab
    receipt, digest = gate.submit(sample, bindings, forecast)
    with pytest.raises(DomainAdmissionDenied):
        gate.current_use(receipt, "0" * 64)
    forged = receipt.model_copy(deep=True)
    object.__setattr__(forged.plan.snapshot.scope, "schema_name", "genesis_other_schema")
    with pytest.raises(DomainAdmissionDenied):
        gate.current_use(forged, forged.sha256())
    assert gate.current_use(receipt, digest) == (receipt, digest)


def test_duplicate_submit_never_replaces_frozen_forecast_or_receipt(lab) -> None:
    gate, _, _, book, admissions, _, _, _, sample, bindings, forecast = lab
    saved = gate.submit(sample, bindings, forecast)
    with pytest.raises(DomainAdmissionDenied):
        gate.submit(sample, bindings, forecast)
    assert admissions.historical("tenant", "mission") == saved
    assert (
        book.frozen("tenant", "mission", authority=gate._planner._submission_authority) == forecast
    )


def test_wrong_admission_authority_denied_before_forecast_write(lab) -> None:
    _, planner, _, _, admissions, _, _, _, _, _, _ = lab
    with pytest.raises(DomainAdmissionDenied):
        DurableDomainAdmissionGate(
            planner, admissions, admission_authority=AdmissionWriteAuthority()
        )
    _no_forecast_or_admission(lab)


def test_admission_write_failure_rolls_back_prior_forecast(lab, monkeypatch) -> None:
    gate, _, _, book, admissions, _, _, _, sample, bindings, forecast = lab
    reached = []

    def fail(db, receipt, *, authority):
        persisted = book._load(db, "tenant", "mission", include_outcomes=False)
        assert persisted is not None and persisted[0] == forecast
        reached.append(True)
        raise DomainAdmissionDenied("injected admission write failure")

    monkeypatch.setattr(admissions, "_insert_locked", fail)
    with pytest.raises(DomainAdmissionDenied):
        gate.submit(sample, bindings, forecast)
    assert reached == [True]
    _no_forecast_or_admission(lab)


def test_cutoff_passed_before_commit_rolls_back_both_rows(lab, monkeypatch) -> None:
    gate, planner, _, _, admissions, _, _, _, sample, bindings, forecast = lab
    ticks = iter((NOW, NOW, CUTOFF + timedelta(microseconds=1)))
    monkeypatch.setattr(planner, "_clock", lambda: next(ticks))
    reached = []
    original_insert = admissions._insert_locked

    def record_insert(db, receipt, *, authority):
        reached.append(True)
        return original_insert(db, receipt, authority=authority)

    monkeypatch.setattr(admissions, "_insert_locked", record_insert)
    with pytest.raises(DomainAdmissionDenied):
        gate.submit(sample, bindings, forecast)
    assert reached == [True]
    _no_forecast_or_admission(lab)


def test_backwards_clock_before_commit_rolls_back_both_rows(lab, monkeypatch) -> None:
    gate, planner, _, _, admissions, _, _, _, sample, bindings, forecast = lab
    ticks = iter((NOW, NOW, NOW - timedelta(microseconds=1)))
    monkeypatch.setattr(planner, "_clock", lambda: next(ticks))
    reached = []
    original_insert = admissions._insert_locked

    def record_insert(db, receipt, *, authority):
        reached.append(True)
        return original_insert(db, receipt, authority=authority)

    monkeypatch.setattr(admissions, "_insert_locked", record_insert)
    with pytest.raises(DomainAdmissionDenied):
        gate.submit(sample, bindings, forecast)
    assert reached == [True]
    _no_forecast_or_admission(lab)


def test_revoked_grant_denies_without_forecast_write(lab) -> None:
    gate, _, _, _, _, grants, grant_revoke, _, sample, bindings, forecast = lab
    grants.revoke("tenant", "mission", authority=grant_revoke, at=NOW)
    with pytest.raises(DomainAdmissionDenied):
        gate.submit(sample, bindings, forecast)
    _no_forecast_or_admission(lab)


def test_retracted_source_denies_without_forecast_write(lab) -> None:
    gate, _, owner, _, _, _, _, evidence_auth, sample, bindings, forecast = lab
    owner.retract("record_0", "tenant", authority=evidence_auth)
    with pytest.raises(DomainAdmissionDenied):
        gate.submit(sample, bindings, forecast)
    _no_forecast_or_admission(lab)


def test_revoke_waits_for_admission_lock_then_invalidates_fresh_plan(lab, monkeypatch) -> None:
    gate, planner, _, book, admissions, grants, grant_revoke, _, sample, bindings, forecast = lab
    paused = threading.Event()
    release = threading.Event()
    revoke_entered = threading.Event()
    results: list[object] = []
    failures: list[BaseException] = []
    insert = admissions._insert_locked
    load_grant = grants._load

    def pause_insert(db, receipt, *, authority):
        paused.set()
        if not release.wait(timeout=5):
            raise AssertionError("admission lock barrier timed out")
        return insert(db, receipt, authority=authority)

    def signal_revoke(db, tenant, mission):
        if threading.current_thread().name == "revoke-grant":
            revoke_entered.set()
        return load_grant(db, tenant, mission)

    def submit() -> None:
        try:
            results.append(gate.submit(sample, bindings, forecast))
        except BaseException as exc:
            failures.append(exc)

    def revoke() -> None:
        try:
            grants.revoke("tenant", "mission", authority=grant_revoke, at=NOW)
            results.append("revoked")
        except BaseException as exc:
            failures.append(exc)

    monkeypatch.setattr(admissions, "_insert_locked", pause_insert)
    monkeypatch.setattr(grants, "_load", signal_revoke)
    admitting = threading.Thread(target=submit, name="admit")
    revoking = threading.Thread(target=revoke, name="revoke-grant")
    admitting.start()
    try:
        assert paused.wait(timeout=5), "admission did not reach locked insert"
        with book.config.connect() as db:
            # The held admission already owns the same mission grant lock needed by revoke.
            assert not db.execute(
                "SELECT pg_try_advisory_xact_lock(%s)",
                (grants._key("tenant", "mission"),),
            ).fetchone()[0]
        revoking.start()
        assert revoke_entered.wait(timeout=5), "revoke did not attempt its locked read"
        assert "revoked" not in results
    finally:
        release.set()
        admitting.join(timeout=5)
        if revoking.ident is not None:
            revoking.join(timeout=5)
    assert not admitting.is_alive() and not revoking.is_alive()
    assert failures == []
    assert len(results) == 2 and results[1] == "revoked"
    assert admissions.historical("tenant", "mission") == results[0]
    with pytest.raises(DomainGateDenied):
        planner.plan(sample, bindings, forecast)


def test_lost_commit_ack_reports_uncertain_but_exact_rows_can_be_reconciled(
    lab, monkeypatch
) -> None:
    gate, _, _, book, admissions, _, _, _, sample, bindings, forecast = lab
    connect = type(book.config).connect

    @contextmanager
    def lost(config):
        with connect(config) as db:
            yield db
        raise psycopg.OperationalError("connection lost after commit")

    with monkeypatch.context() as patch:
        patch.setattr(type(book.config), "connect", lost)
        with pytest.raises(PostgresUnavailable):
            gate.submit(sample, bindings, forecast)
    saved = admissions.historical("tenant", "mission")
    assert saved is not None and saved[1] == saved[0].sha256()
    assert (
        book.frozen("tenant", "mission", authority=gate._planner._submission_authority) == forecast
    )
    with pytest.raises(DomainAdmissionDenied):
        gate.submit(sample, bindings, forecast)
