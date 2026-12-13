"""Closed held-admission record and bounded historical read tests."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
from psycopg import sql
from pydantic import ValidationError

from zero_day.contracts import Mission
from zero_day.domain_manifest import SportsCaseRef, SportsDomainManifest
from zero_day.durable_domain_gate import DomainEligibilityPlan
from zero_day.durable_domain_manifest import DurableSportsManifestSnapshot
from zero_day.evidence import domain_case_digest
from zero_day.forecast_book import CandidateForecast, CaseProbability, forecast_digest
from zero_day.ledger import canonical
from zero_day.policy import Capability, Principal
from zero_day.postgres_domain_admission import (
    MAX_ADMISSION_BYTES,
    AdmissionWriteAuthority,
    DomainAdmissionDenied,
    HeldDomainAdmissionReceipt,
    PostgresDomainAdmissionLedger,
)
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


def test_held_record_is_closed_and_digest_bound() -> None:
    receipt = _receipt()
    assert receipt.certification == receipt.disposition == "HELD"
    assert len(receipt.sha256()) == 64
    assert HeldDomainAdmissionReceipt.model_validate_json(receipt.model_dump_json()) == receipt
    for changed in (
        {"format_version": True},
        {"recorded_at": receipt.plan.checked_at - timedelta(microseconds=1)},
        {"recorded_at": receipt.plan.grant.principal.expires_at},
        {"certification": "CERTIFIED"},
        {"extra": "value"},
    ):
        with pytest.raises(ValidationError):
            HeldDomainAdmissionReceipt.model_validate(receipt.model_dump() | changed)


def test_constructor_rejects_unowned_config_before_io() -> None:
    with pytest.raises(DomainAdmissionDenied):
        PostgresDomainAdmissionLedger(
            object(), schema="genesis_test", write_authority=AdmissionWriteAuthority()
        )  # type: ignore[arg-type]


def test_retained_write_authority_is_exact_and_checked_before_io() -> None:
    ledger = object.__new__(PostgresDomainAdmissionLedger)
    retained = AdmissionWriteAuthority()
    ledger._PostgresDomainAdmissionLedger__write_authority = retained
    ledger._validate_write_authority(retained)
    with pytest.raises(DomainAdmissionDenied):
        ledger._validate_write_authority(AdmissionWriteAuthority())
    with pytest.raises(DomainAdmissionDenied):
        ledger._validate_write_authority(object())  # type: ignore[arg-type]

    class NoDatabase:
        def execute(self, *args: object, **kwargs: object) -> None:
            pytest.fail("wrong authority reached database")

    with pytest.raises(DomainAdmissionDenied):
        ledger._insert_locked(NoDatabase(), _receipt(), authority=AdmissionWriteAuthority())


class _FakeDatabase:
    def __init__(self, metadata: tuple[int, int] | None, body: tuple[str, str] | None):
        self.metadata, self.body = metadata, body
        self.calls = 0

    def execute(self, statement: object, parameters: object):
        self.calls += 1
        if self.calls > 3:
            pytest.fail("unexpected database access")
        return self

    def fetchone(self):
        return self.metadata if self.calls == 2 else self.body


def _ledger() -> PostgresDomainAdmissionLedger:
    ledger = object.__new__(PostgresDomainAdmissionLedger)
    ledger.schema = "genesis_test"
    ledger.table = sql.Identifier("genesis_test", "domain_admissions_v2")

    class Config:
        lab_id = "lab"
        database = "db"

    ledger.config = Config()  # type: ignore[assignment]
    return ledger


@pytest.mark.parametrize("metadata", [(MAX_ADMISSION_BYTES + 1, 64), (20, 63), (0, 64)])
def test_invalid_bounds_rejected_before_body_transfer(metadata: tuple[int, int]) -> None:
    db = _FakeDatabase(metadata, None)
    with pytest.raises(DomainAdmissionDenied):
        _ledger()._load_locked(db, "tenant", "mission")
    assert db.calls == 2


def test_historical_row_requires_exact_scope_body_and_digest() -> None:
    receipt = _receipt()
    body = canonical(receipt.model_dump(mode="json"))
    metadata = (len(body.encode()), 64)
    assert _ledger()._load_locked(
        _FakeDatabase(metadata, (body, receipt.sha256())), "tenant", "mission"
    ) == (receipt, receipt.sha256())
    for tenant, mission, encoded, digest in (
        ("other", "mission", body, receipt.sha256()),
        ("tenant", "other", body, receipt.sha256()),
        ("tenant", "mission", body, "0" * 64),
        ("tenant", "mission", body + " ", receipt.sha256()),
    ):
        with pytest.raises(DomainAdmissionDenied):
            _ledger()._load_locked(
                _FakeDatabase((len(encoded.encode()), 64), (encoded, digest)),
                tenant,
                mission,
            )


def test_correctly_rehashed_row_with_foreign_laboratory_scope_is_denied() -> None:
    payload = _receipt().model_dump(mode="json")
    payload["plan"]["snapshot"]["scope"]["lab_id"] = "other_lab"
    forged = HeldDomainAdmissionReceipt.model_validate_json(json.dumps(payload))
    body = canonical(forged.model_dump(mode="json"))
    with pytest.raises(DomainAdmissionDenied):
        _ledger()._load_locked(
            _FakeDatabase((len(body.encode()), 64), (body, forged.sha256())),
            "tenant",
            "mission",
        )
