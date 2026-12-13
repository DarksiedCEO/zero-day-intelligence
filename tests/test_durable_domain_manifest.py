"""Closed durable snapshot envelope and pre-I/O input checks."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from zero_day.domain_manifest import SportsCaseRef, SportsDomainManifest
from zero_day.durable_domain_manifest import (
    DurableDomainManifestDenied,
    DurableSportsManifestSnapshot,
    snapshot_current_sports_manifest,
)
from zero_day.evidence import EvidenceAuthority
from zero_day.source_gate import EvidenceScope
from zero_day.sports import SportsForecastCase, SportsForecastSample


def _snapshot() -> DurableSportsManifestSnapshot:
    forecast = datetime(2026, 12, 1, 12, tzinfo=UTC)
    case = SportsForecastCase(
        case_id="a", event_start=forecast + timedelta(days=1),
        quote_at=forecast - timedelta(minutes=10), baseline_probability=0.4,
        source_sha256="a" * 64,
    )
    sample = SportsForecastSample(
        tenant_id="tenant", mission_id="mission", forecast_at=forecast,
        cutoff=forecast + timedelta(hours=1), cases=(case,),
    )
    from zero_day.evidence import domain_case_digest

    ref = SportsCaseRef(
        tenant_id="tenant", record_id="record", record_version=3,
        case_id="a", source_sha256=case.source_sha256,
        case_sha256=domain_case_digest("sports", case), binding_sha256="b" * 64,
    )
    manifest = SportsDomainManifest(
        tenant_id="tenant", mission_id="mission", sample=sample,
        sample_sha256=sample.sha256(), refs=(ref,),
    )
    return DurableSportsManifestSnapshot(
        scope=EvidenceScope(lab_id="lab", database="db", schema_name="genesis_test"),
        manifest=manifest, sample_sha256=sample.sha256(),
        manifest_sha256=manifest.sha256(), evidence_head_seq=4,
        evidence_head_sha256="c" * 64,
    )


def test_snapshot_envelope_is_closed_and_hashes_are_separate() -> None:
    snapshot = _snapshot()
    assert snapshot.sample_sha256 != snapshot.manifest_sha256
    assert snapshot.sha256() not in {snapshot.sample_sha256, snapshot.manifest_sha256}
    assert snapshot.certification == "HELD"
    assert DurableSportsManifestSnapshot.model_validate_json(snapshot.model_dump_json()) == snapshot
    for change in (
        {"sample_sha256": "0" * 64},
        {"manifest_sha256": "0" * 64},
        {"evidence_head_seq": 3},
        {"evidence_head_seq": True},
        {"format_version": 1.0},
        {"certification": "CERTIFIED"},
        {"scope": snapshot.scope.model_dump() | {"schema_name": "public"}},
    ):
        with pytest.raises(ValidationError):
            DurableSportsManifestSnapshot.model_validate(snapshot.model_dump() | change)


def test_untyped_owner_or_receipts_are_denied_without_io() -> None:
    sample = _snapshot().manifest.sample
    with pytest.raises(DurableDomainManifestDenied):
        snapshot_current_sports_manifest(sample, (), object(), authority=EvidenceAuthority())  # type: ignore[arg-type]
    with pytest.raises(DurableDomainManifestDenied):
        snapshot_current_sports_manifest(
            sample, (object(),), object(), authority=EvidenceAuthority()  # type: ignore[arg-type]
        )
