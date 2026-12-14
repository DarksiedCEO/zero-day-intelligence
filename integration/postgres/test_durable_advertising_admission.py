"""Owner-guarded local advertising forecast and later outcome persistence."""

import hashlib
import sys
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from run_integrated_lab import _ad_source, _fixture  # noqa: E402

from zero_day.advertising_lab import SyntheticAdOutcomes, SyntheticAdResult  # noqa: E402
from zero_day.contracts import Mission  # noqa: E402
from zero_day.durable_advertising_admission import (  # noqa: E402
    AdvertisingAdmissionDenied,
    DurableAdvertisingGate,
)
from zero_day.evidence import EvidenceAuthority  # noqa: E402
from zero_day.forecast_book import (  # noqa: E402
    ForecastBookDenied,
    ResolutionAuthority,
    ScoringAuthority,
    SubmissionAuthority,
    forecast_digest,
)
from zero_day.ledger import canonical  # noqa: E402
from zero_day.policy import Capability, Principal  # noqa: E402
from zero_day.postgres import PostgresUnavailable  # noqa: E402
from zero_day.postgres_advertising_admission import (  # noqa: E402
    AdvertisingAdmissionWriteAuthority,
    AdvertisingRecordDenied,
    HeldAdvertisingAdmissionReceipt,
    PostgresAdvertisingAdmissionLedger,
)
from zero_day.postgres_evidence import PostgresEvidenceLedger  # noqa: E402
from zero_day.postgres_forecast_book import PostgresForecastBook  # noqa: E402
from zero_day.postgres_mission_grant import (  # noqa: E402
    GrantIssueAuthority,
    GrantRevokeAuthority,
    MissionGrant,
    PostgresMissionGrantLedger,
)
from zero_day.source_import import SourceImporter  # noqa: E402


def _owners(pg_config):
    plan, _ = _fixture()
    sample = plan.transfer.target_sample
    frozen = plan.transfer.target_forecast
    now = [sample.forecast_at + timedelta(minutes=5)]
    schema = "genesis_" + uuid4().hex
    evidence_authority = EvidenceAuthority()
    submit_auth = SubmissionAuthority()
    resolve_auth = ResolutionAuthority()
    score_auth = ScoringAuthority()
    grant_auth = GrantIssueAuthority()
    evidence = PostgresEvidenceLedger(pg_config, schema=schema, authority=evidence_authority)
    book = PostgresForecastBook(
        pg_config, schema=schema, submission_authority=submit_auth,
        resolution_authority=resolve_auth, scoring_authority=score_auth,
    )
    grants = PostgresMissionGrantLedger(
        pg_config, schema=schema, issue_authority=grant_auth,
        revoke_authority=GrantRevokeAuthority(),
    )
    source = _ad_source()
    binding = SourceImporter(
        evidence, clock=lambda: sample.forecast_at - timedelta(minutes=1)
    ).import_bound_domain_bytes(
        "synthetic_ad_0", sample.tenant_id, "advertising", source,
        hashlib.sha256(source).hexdigest(), authority=evidence_authority,
    )
    mission = Mission(tenant_id=sample.tenant_id, mission_id=sample.mission_id,
                      cutoff=sample.cutoff)
    principal = Principal(
        principal_id="local_ad_controller", tenant_id=sample.tenant_id,
        mission_id=sample.mission_id, capabilities=frozenset({Capability.EXPERIMENT}),
        expires_at=sample.cutoff + timedelta(days=1),
    )
    grants.issue(MissionGrant(
        mission=mission, principal=principal, issuer_id="local_ad_owner",
        issued_at=sample.forecast_at - timedelta(hours=1),
    ), authority=grant_auth)
    admission_auth = AdvertisingAdmissionWriteAuthority()
    admissions = PostgresAdvertisingAdmissionLedger(
        pg_config, schema=schema, write_authority=admission_auth,
    )
    gate = DurableAdvertisingGate(
        evidence, book, grants, admissions,
        admission_write_authority=admission_auth,
        evidence_authority=evidence_authority,
        submission_authority=submit_auth, resolution_authority=resolve_auth,
        scoring_authority=score_auth, mission=mission, principal=principal,
        clock=lambda: now[0],
    )
    results = SyntheticAdOutcomes(
        forecast_sha256=forecast_digest(frozen),
        outcomes=(SyntheticAdResult(
            case_id=sample.cases[0].case_id, outcome=1,
            resolved_at=sample.cases[0].exposure_at + timedelta(hours=2),
        ),),
    )
    return (
        gate, evidence, evidence_authority, book, submit_auth,
        now, sample, frozen, binding, results,
    )


def test_advertising_forecast_and_outcome_are_owner_guarded_and_held(pg_config):
    gate, _, _, book, submit_auth, now, sample, frozen, binding, results = _owners(pg_config)
    submitted = gate.submit(sample, (binding,), frozen)
    assert submitted.certification == "HELD"
    assert submitted.qualification == "UNQUALIFIED_LABORATORY"
    assert submitted.forecast_sha256 == forecast_digest(frozen)
    assert book.frozen(sample.tenant_id, sample.mission_id, authority=submit_auth) == frozen
    historical = gate._admissions.historical(sample.tenant_id, sample.mission_id)
    assert historical is not None
    assert historical[0].submission == submitted
    assert historical[0].sha256() == historical[1]
    with pytest.raises(AdvertisingAdmissionDenied):
        gate.submit(sample, (binding,), frozen)
    now[0] = results.outcomes[0].resolved_at + timedelta(hours=1)
    scored = gate.resolve(submitted, results)
    assert scored.certification == "HELD"
    assert scored.causal_lift == "NOT_ESTIMATED"
    assert book.score(sample.tenant_id, sample.mission_id,
                      authority=gate._scoring_authority) == scored.score
    with pytest.raises(AdvertisingAdmissionDenied):
        gate.resolve(submitted, results)


def test_advertising_submission_rejects_retraction_and_swapped_source(pg_config):
    gate, evidence, authority, book, submit_auth, _, sample, frozen, binding, _ = _owners(pg_config)
    wrong = binding.model_copy(update={"record_id": "wrong"})
    with pytest.raises(AdvertisingAdmissionDenied):
        gate.submit(sample, (wrong,), frozen)
    evidence.retract(binding.record_id, sample.tenant_id, authority=authority)
    with pytest.raises(AdvertisingAdmissionDenied):
        gate.submit(sample, (binding,), frozen)
    with pytest.raises(ValueError):
        book.frozen(sample.tenant_id, sample.mission_id, authority=submit_auth)


def test_advertising_submission_rejects_late_clock_and_wrong_authority(pg_config):
    gate, _, _, book, submit_auth, now, sample, frozen, binding, _ = _owners(pg_config)
    now[0] = sample.cutoff
    with pytest.raises(AdvertisingAdmissionDenied):
        gate.submit(sample, (binding,), frozen)
    now[0] = sample.forecast_at + timedelta(minutes=5)
    gate._submission_authority = SubmissionAuthority()
    with pytest.raises(AdvertisingAdmissionDenied):
        gate.submit(sample, (binding,), frozen)
    with pytest.raises(ValueError):
        book.frozen(sample.tenant_id, sample.mission_id, authority=submit_auth)


def test_advertising_resolution_rejects_early_or_conflicting_outcome(pg_config):
    gate, _, _, _, _, now, sample, frozen, binding, results = _owners(pg_config)
    submitted = gate.submit(sample, (binding,), frozen)
    now[0] = sample.cases[0].exposure_at
    with pytest.raises(AdvertisingAdmissionDenied):
        gate.resolve(submitted, results)
    now[0] = results.outcomes[0].resolved_at + timedelta(minutes=1)
    wrong = results.model_copy(update={"forecast_sha256": "0" * 64})
    with pytest.raises(AdvertisingAdmissionDenied):
        gate.resolve(submitted, wrong)
    assert gate.resolve(submitted, results).certification == "HELD"


def test_advertising_resolution_denies_retracted_source(pg_config):
    gate, evidence, authority, _, _, now, sample, frozen, binding, results = _owners(pg_config)
    submitted = gate.submit(sample, (binding,), frozen)
    evidence.retract(binding.record_id, sample.tenant_id, authority=authority)
    now[0] = results.outcomes[0].resolved_at + timedelta(minutes=1)
    with pytest.raises(AdvertisingAdmissionDenied):
        gate.resolve(submitted, results)


def test_advertising_final_readback_failure_rolls_back_forecast(pg_config, monkeypatch):
    gate, _, _, book, submit_auth, _, sample, frozen, binding, _ = _owners(pg_config)
    original = book._confirm_fresh
    count = 0

    def fail_second_confirmation(*args):
        nonlocal count
        count += 1
        if count == 2:
            raise ForecastBookDenied("injected final readback failure")
        return original(*args)

    monkeypatch.setattr(book, "_confirm_fresh", fail_second_confirmation)
    with pytest.raises(AdvertisingAdmissionDenied):
        gate.submit(sample, (binding,), frozen)
    assert count == 2
    with pytest.raises(ValueError):
        book.frozen(sample.tenant_id, sample.mission_id, authority=submit_auth)


def test_advertising_lost_submission_ack_is_uncertain_and_not_retried(
    pg_config, monkeypatch
):
    gate, _, _, book, submit_auth, _, sample, frozen, binding, _ = _owners(pg_config)
    connect = type(book.config).connect

    @contextmanager
    def lost(config):
        with connect(config) as db:
            yield db
        raise psycopg.OperationalError("connection lost after commit")

    with monkeypatch.context() as patch:
        patch.setattr(type(book.config), "connect", lost)
        with pytest.raises(PostgresUnavailable):
            gate.submit(sample, (binding,), frozen)
    assert book.frozen(sample.tenant_id, sample.mission_id, authority=submit_auth) == frozen
    assert gate._admissions.historical(sample.tenant_id, sample.mission_id) is not None
    with pytest.raises(AdvertisingAdmissionDenied):
        gate.submit(sample, (binding,), frozen)


@pytest.mark.parametrize("mode", ["exception", "suppressed"])
def test_admission_insertion_failure_rolls_back_forecast(pg_config, monkeypatch, mode):
    gate, _, _, book, submit_auth, _, sample, frozen, binding, _ = _owners(pg_config)

    def fail(*args, **kwargs):
        if mode == "exception":
            raise AdvertisingRecordDenied("injected admission write failure")
        return args[1].sha256()

    monkeypatch.setattr(gate._admissions, "_insert_locked", fail)
    with pytest.raises(AdvertisingAdmissionDenied):
        gate.submit(sample, (binding,), frozen)
    assert gate._admissions.historical(sample.tenant_id, sample.mission_id) is None
    with pytest.raises(ValueError):
        book.frozen(sample.tenant_id, sample.mission_id, authority=submit_auth)


def test_admission_late_commit_check_rolls_back_both_rows(pg_config, monkeypatch):
    gate, _, _, book, submit_auth, now, sample, frozen, binding, _ = _owners(pg_config)
    insert = gate._admissions._insert_locked

    def late(*args, **kwargs):
        digest = insert(*args, **kwargs)
        now[0] = sample.cutoff + timedelta(microseconds=1)
        return digest

    monkeypatch.setattr(gate._admissions, "_insert_locked", late)
    with pytest.raises(AdvertisingAdmissionDenied):
        gate.submit(sample, (binding,), frozen)
    assert gate._admissions.historical(sample.tenant_id, sample.mission_id) is None
    with pytest.raises(ValueError):
        book.frozen(sample.tenant_id, sample.mission_id, authority=submit_auth)


def test_resolution_rejects_rehashed_submission_not_in_historical_row(pg_config):
    gate, _, _, _, _, now, sample, frozen, binding, results = _owners(pg_config)
    submitted = gate.submit(sample, (binding,), frozen)
    changed = submitted.model_copy(update={
        "checked_at": submitted.checked_at + timedelta(seconds=1),
    })
    now[0] = results.outcomes[0].resolved_at + timedelta(minutes=1)
    with pytest.raises(AdvertisingAdmissionDenied):
        gate.resolve(changed, results)
    assert gate.resolve(submitted, results).certification == "HELD"


def test_admission_trigger_tamper_denies_resolution(pg_config):
    gate, _, _, _, _, now, sample, frozen, binding, results = _owners(pg_config)
    submitted = gate.submit(sample, (binding,), frozen)
    with pg_config.connect() as db:
        db.execute(
            sql.SQL("ALTER TABLE {} DISABLE TRIGGER immutable").format(
                gate._admissions.table
            )
        )
    now[0] = results.outcomes[0].resolved_at + timedelta(minutes=1)
    with pytest.raises(AdvertisingAdmissionDenied):
        gate.resolve(submitted, results)


def test_admission_table_shape_tamper_denies_resolution(pg_config):
    gate, _, _, _, _, now, sample, frozen, binding, results = _owners(pg_config)
    submitted = gate.submit(sample, (binding,), frozen)
    with pg_config.connect() as db:
        db.execute(
            sql.SQL("ALTER TABLE {} ADD COLUMN unapproved TEXT").format(
                gate._admissions.table
            )
        )
    now[0] = results.outcomes[0].resolved_at + timedelta(minutes=1)
    with pytest.raises(AdvertisingAdmissionDenied):
        gate.resolve(submitted, results)


def test_rehashed_historical_admission_row_cannot_replace_submission(pg_config):
    gate, _, _, _, _, now, sample, frozen, binding, results = _owners(pg_config)
    submitted = gate.submit(sample, (binding,), frozen)
    historical = gate._admissions.historical(sample.tenant_id, sample.mission_id)
    assert historical is not None
    forged = HeldAdvertisingAdmissionReceipt(
        submission=submitted.model_copy(update={
            "checked_at": submitted.checked_at + timedelta(seconds=1),
        }),
        recorded_at=submitted.checked_at + timedelta(seconds=1),
    )
    with pg_config.connect() as db:
        db.execute(sql.SQL("ALTER TABLE {} DISABLE TRIGGER immutable").format(
            gate._admissions.table
        ))
        db.execute(sql.SQL(
            "UPDATE {} SET body=%s,digest=%s WHERE tenant=%s AND mission=%s"
        ).format(gate._admissions.table), (
            canonical(forged.model_dump(mode="json")), forged.sha256(),
            sample.tenant_id, sample.mission_id,
        ))
        db.execute(sql.SQL("ALTER TABLE {} ENABLE TRIGGER immutable").format(
            gate._admissions.table
        ))
    now[0] = results.outcomes[0].resolved_at + timedelta(minutes=1)
    with pytest.raises(AdvertisingAdmissionDenied):
        gate.resolve(submitted, results)


def test_advertising_lost_resolution_ack_is_uncertain_and_not_retried(
    pg_config, monkeypatch
):
    gate, _, _, book, _, now, sample, frozen, binding, results = _owners(pg_config)
    submitted = gate.submit(sample, (binding,), frozen)
    now[0] = results.outcomes[0].resolved_at + timedelta(minutes=1)
    connect = type(book.config).connect

    @contextmanager
    def lost(config):
        with connect(config) as db:
            yield db
        raise psycopg.OperationalError("connection lost after commit")

    with monkeypatch.context() as patch:
        patch.setattr(type(book.config), "connect", lost)
        with pytest.raises(PostgresUnavailable):
            gate.resolve(submitted, results)
    assert book.score(
        sample.tenant_id, sample.mission_id,
        authority=gate._scoring_authority,
    ).certification == "HELD"
    with pytest.raises(AdvertisingAdmissionDenied):
        gate.resolve(submitted, results)
