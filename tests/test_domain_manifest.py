"""A local domain mapping requires current owner-issued sports case bindings."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from zero_day.contracts import EvidenceState
from zero_day.domain_manifest import (
    DomainManifestDenied,
    SportsCaseRef,
    SportsDomainManifest,
    assemble_sports_manifest,
    verify_current_sports_manifest,
)
from zero_day.evidence import BoundDomainCaseReceipt, EvidenceAuthority, EvidenceLedger, SourceSpan
from zero_day.ledger import canonical
from zero_day.sports import SportsForecastSample, sports_sample_from_sources

START = datetime(2026, 12, 1, tzinfo=UTC)


def _source(index: int) -> bytes:
    return canonical({
        "format_version": 1,
        "synthetic": True,
        "case_id": f"case_{index}",
        "quote_at": (START - timedelta(hours=2)).isoformat(),
        "event_start": (START + timedelta(days=1, hours=index)).isoformat(),
        "baseline_probability": 0.4 + index / 10,
    }).encode()


def _owned() -> tuple[SportsForecastSample, tuple[BoundDomainCaseReceipt, ...],
                       EvidenceLedger, EvidenceAuthority]:
    auth = EvidenceAuthority()
    owner = EvidenceLedger(auth)
    sources = (_source(0), _source(1))
    sample = sports_sample_from_sources(
        sources, tenant_id="tenant", mission_id="mission",
        forecast_at=START - timedelta(hours=1), cutoff=START,
    )
    issued = []
    for index, raw in enumerate(sources):
        record_id = f"source_{index}"
        digest = hashlib.sha256(raw).hexdigest()
        owner.add_raw(record_id, "tenant", raw, authority=auth)
        owner.transition(record_id, "tenant", EvidenceState.PROVENANCE_RESOLVED,
                         authority=auth)
        owner.transition(
            record_id, "tenant", EvidenceState.SOURCE_REPORTED, authority=auth,
            supporting_spans=(SourceSpan(source_sha256=digest, start=0,
                                         end=len(raw), quote=raw.decode()),),
        )
        issued.append(owner._bind_synthetic_domain_case(
            record_id, "tenant", digest, "sports", START, authority=auth
        ))
    return sample, tuple(issued), owner, auth


def test_owner_assembled_manifest_has_separate_sample_and_manifest_digests() -> None:
    sample, issued, owner, auth = _owned()
    manifest = assemble_sports_manifest(sample, issued, owner, authority=auth)
    assert manifest.sample == sample
    assert manifest.tenant_id == sample.tenant_id
    assert manifest.mission_id == sample.mission_id
    assert manifest.sample_sha256 == sample.sha256()
    assert manifest.sha256() != sample.sha256()
    assert tuple(ref.case_id for ref in manifest.refs) == ("case_0", "case_1")
    assert verify_current_sports_manifest(manifest, owner, authority=auth) == manifest
    assert SportsDomainManifest.model_validate_json(manifest.model_dump_json()) == manifest


@pytest.mark.parametrize("change", ["missing", "reordered", "duplicate", "wrong_tenant"])
def test_missing_reordered_duplicate_or_wrong_tenant_receipts_are_denied(change: str) -> None:
    sample, issued, owner, auth = _owned()
    altered = {
        "missing": issued[:1],
        "reordered": issued[::-1],
        "duplicate": (issued[0], issued[0]),
        "wrong_tenant": (issued[0].model_copy(update={"tenant_id": "other"}), issued[1]),
    }[change]
    with pytest.raises(DomainManifestDenied):
        assemble_sports_manifest(sample, altered, owner, authority=auth)


def test_changed_case_or_source_hash_is_denied_even_with_recomputed_sample_hash() -> None:
    sample, issued, owner, auth = _owned()
    manifest = assemble_sports_manifest(sample, issued, owner, authority=auth)
    changed_case = sample.cases[0].model_copy(update={"baseline_probability": 0.9})
    changed_sample = sample.model_copy(update={"cases": (changed_case, sample.cases[1])})
    claimed = manifest.model_copy(update={
        "sample": changed_sample, "sample_sha256": changed_sample.sha256(),
    })
    with pytest.raises(DomainManifestDenied):
        verify_current_sports_manifest(claimed, owner, authority=auth)
    changed_source = sample.cases[0].model_copy(update={"source_sha256": "0" * 64})
    changed_sample = sample.model_copy(update={"cases": (changed_source, sample.cases[1])})
    with pytest.raises(DomainManifestDenied):
        assemble_sports_manifest(changed_sample, issued, owner, authority=auth)


def test_forged_ref_and_unissued_receipt_are_denied() -> None:
    sample, issued, owner, auth = _owned()
    manifest = assemble_sports_manifest(sample, issued, owner, authority=auth)
    forged_ref = manifest.refs[0].model_copy(update={"binding_sha256": "0" * 64})
    forged_manifest = manifest.model_copy(update={"refs": (forged_ref, manifest.refs[1])})
    with pytest.raises(DomainManifestDenied):
        verify_current_sports_manifest(forged_manifest, owner, authority=auth)
    unissued = issued[0].model_copy(update={"record_id": "new_record"})
    with pytest.raises(DomainManifestDenied):
        assemble_sports_manifest(sample, (unissued, issued[1]), owner, authority=auth)


def test_changed_manifest_mission_or_tenant_is_denied() -> None:
    sample, issued, owner, auth = _owned()
    manifest = assemble_sports_manifest(sample, issued, owner, authority=auth)
    for changed in (
        manifest.model_copy(update={"mission_id": "other_mission"}),
        manifest.model_copy(update={"tenant_id": "other_tenant"}),
    ):
        with pytest.raises(DomainManifestDenied):
            verify_current_sports_manifest(changed, owner, authority=auth)


@pytest.mark.parametrize("target", [EvidenceState.RETRACTED, EvidenceState.STALE])
def test_retracted_or_stale_owner_source_holds_current_manifest(target: EvidenceState) -> None:
    sample, issued, owner, auth = _owned()
    manifest = assemble_sports_manifest(sample, issued, owner, authority=auth)
    if target is EvidenceState.RETRACTED:
        owner.retract("source_0", "tenant", authority=auth)
    else:
        owner.transition("source_0", "tenant", EvidenceState.UNKNOWN, authority=auth)
    with pytest.raises(DomainManifestDenied):
        verify_current_sports_manifest(manifest, owner, authority=auth)


def test_retraction_before_a_later_reference_check_is_denied(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sample, issued, owner, auth = _owned()
    manifest = assemble_sports_manifest(sample, issued, owner, authority=auth)
    original = owner.verify_current_domain_binding
    calls = 0

    def revoke_before_next(tenant_id, candidate, *, authority):
        nonlocal calls
        result = original(tenant_id, candidate, authority=authority)
        calls += 1
        if calls == 1:
            owner.retract("source_1", "tenant", authority=auth)
        return result

    monkeypatch.setattr(owner, "verify_current_domain_binding", revoke_before_next)
    with pytest.raises(DomainManifestDenied):
        verify_current_sports_manifest(manifest, owner, authority=auth)
    assert calls == 1


def test_wrong_authority_and_constructed_reference_versions_are_denied() -> None:
    sample, issued, owner, auth = _owned()
    manifest = assemble_sports_manifest(sample, issued, owner, authority=auth)
    with pytest.raises(DomainManifestDenied):
        verify_current_sports_manifest(manifest, owner, authority=EvidenceAuthority())
    with pytest.raises(DomainManifestDenied):
        assemble_sports_manifest(sample, issued, owner, authority=EvidenceAuthority())
    for field, value in (("format_version", True), ("record_version", 3.0)):
        with pytest.raises(ValidationError):
            SportsCaseRef.model_validate(manifest.refs[0].model_dump() | {field: value})
    with pytest.raises(ValidationError):
        SportsDomainManifest.model_validate(manifest.model_dump() | {"format_version": True})
