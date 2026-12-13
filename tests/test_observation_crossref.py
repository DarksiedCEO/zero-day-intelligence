"""Block 22 local source cross-reference contracts."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from zero_day.contracts import EvidenceState, Observation
from zero_day.evidence import (
    EvidenceAuthority,
    EvidenceLedger,
    ObservationBinding,
    SourceSpan,
    observation_digest,
)
from zero_day.observation_crossref import (
    CrossReferenceDenied,
    ObservationCrossReference,
    ObservationCrossReferenceReceipt,
)
from zero_day.source_gate import EvidenceScope, ObservationRef, SourceManifest

NOW = datetime(2026, 12, 12, tzinfo=UTC)
SCOPE = EvidenceScope(lab_id="lab", database="genesis_lab", schema_name="genesis_lab")


def _source(ledger, authority, record_id, tenant, quote):
    raw = ledger.add_raw(record_id, tenant, quote.encode(), authority=authority)
    ledger.transition(record_id, tenant, EvidenceState.PROVENANCE_RESOLVED, authority=authority)
    span = SourceSpan(
        source_sha256=raw.source_sha256, start=0, end=len(quote.encode()), quote=quote
    )
    return ledger.transition(
        record_id,
        tenant,
        EvidenceState.SOURCE_REPORTED,
        supporting_spans=(span,),
        authority=authority,
    )


def _observation_and_ref(record, observation_id, statement):
    observation = Observation(
        observation_id=observation_id,
        source_sha256=record.source_sha256,
        observed_at=NOW,
        statement=statement,
        value=0.5,
        baseline_probability=0.5,
    )
    binding = ObservationBinding(
        tenant_id=record.tenant_id,
        record_id=record.record_id,
        record_version=3,
        source_format=1,
        source_sha256=record.source_sha256,
        observation_id=observation_id,
        imported_at=NOW,
        binding_format=1,
        observation_sha256=observation_digest(observation),
    )
    return observation, ObservationRef.from_binding(SCOPE, binding)


def test_self_only_other_source_and_unknown_are_distinct_and_held():
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority)
    own = _source(ledger, authority, "own", "tenant", "same claim")
    same_bytes = _source(ledger, authority, "same_bytes", "tenant", "same claim")
    other = _source(ledger, authority, "other", "tenant", "same claim extra")
    observation, ref = _observation_and_ref(own, "o", "same claim")
    manifest = SourceManifest(refs=(ref,))
    self_only = ObservationCrossReference(
        ledger, "tenant", manifest, (observation,), (own, same_bytes)
    ).evaluate()[0]
    assert self_only.status == "SELF_ONLY"
    assert {r.record_id for r in self_only.self_matches} == {"own", "same_bytes"}
    assert self_only.other_source_matches == ()
    assert self_only.novelty == "HELD"
    # A distinct digest can independently contain the exact statement span.
    distinct = _source(ledger, authority, "distinct", "tenant", "same claim")
    # The ledger's exact source digest is the same for identical bytes; use a
    # second source with a supporting span over a larger document.
    assert distinct.source_sha256 == own.source_sha256
    raw = ledger.add_raw("larger", "tenant", b"same claim; more", authority=authority)
    ledger.transition("larger", "tenant", EvidenceState.PROVENANCE_RESOLVED, authority=authority)
    different = ledger.transition(
        "larger",
        "tenant",
        EvidenceState.SOURCE_REPORTED,
        supporting_spans=(
            SourceSpan(
                source_sha256=raw.source_sha256, start=0, end=len(b"same claim"), quote="same claim"
            ),
        ),
        authority=authority,
    )
    receipt = ObservationCrossReference(
        ledger, "tenant", manifest, (observation,), (own, different)
    ).evaluate()[0]
    assert receipt.status == "OTHER_SOURCE_EXACT_TEXT_OVERLAP"
    assert tuple(r.record_id for r in receipt.other_source_matches) == ("larger",)
    assert receipt.novelty == "HELD"
    unknown = ObservationCrossReference(
        ledger, "tenant", manifest, (observation,), (other,)
    ).evaluate()[0]
    assert unknown.status == "UNKNOWN" and unknown.novelty == "HELD"


def test_manifest_observation_mismatch_and_duplicate_inputs_denied():
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority)
    record = _source(ledger, authority, "source", "tenant", "claim")
    observation, ref = _observation_and_ref(record, "o", "claim")
    manifest = SourceManifest(refs=(ref,))
    for bad in (
        observation.model_copy(update={"observation_id": "other"}),
        observation.model_copy(update={"source_sha256": "0" * 64}),
        observation.model_copy(update={"statement": "forged"}),
    ):
        with pytest.raises(CrossReferenceDenied):
            ObservationCrossReference(ledger, "tenant", manifest, (bad,), (record,))
    for supplied in ((), (observation, observation), (observation,) * 65):
        with pytest.raises(CrossReferenceDenied):
            ObservationCrossReference(ledger, "tenant", manifest, supplied, (record,))
    with pytest.raises(CrossReferenceDenied):
        ObservationCrossReference(ledger, "other", manifest, (observation,), (record,))


def test_stale_source_and_cross_tenant_corpus_denied_or_excluded():
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority)
    record = _source(ledger, authority, "source", "tenant", "claim")
    foreign = _source(ledger, authority, "foreign", "other", "claim")
    observation, ref = _observation_and_ref(record, "o", "claim")
    manifest = SourceManifest(refs=(ref,))
    with pytest.raises(CrossReferenceDenied):
        ObservationCrossReference(ledger, "tenant", manifest, (observation,), (foreign,))
    checker = ObservationCrossReference(ledger, "tenant", manifest, (observation,), (record,))
    ledger.transition("source", "tenant", EvidenceState.RETRACTED, authority=authority)
    with pytest.raises(CrossReferenceDenied, match="current source comparison"):
        checker.evaluate()
    with pytest.raises(CrossReferenceDenied):
        ObservationCrossReference(ledger, "tenant", manifest, (observation,), (record,))


def test_receipt_rejects_status_and_source_relabeling():
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority)
    record = _source(ledger, authority, "source", "tenant", "claim")
    observation, ref = _observation_and_ref(record, "o", "claim")
    receipt = ObservationCrossReference(
        ledger, "tenant", SourceManifest(refs=(ref,)), (observation,), (record,)
    ).evaluate()[0]
    for change in (
        {"status": "UNKNOWN"},
        {"novelty": "CERTIFIED"},
        {"other_source_matches": receipt.self_matches},
    ):
        with pytest.raises(ValidationError):
            ObservationCrossReferenceReceipt.model_validate(receipt.model_dump() | change)


def test_64_observation_bound_and_manifest_order():
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority)
    pairs = tuple(
        _observation_and_ref(
            _source(ledger, authority, f"source_{i:02d}", "tenant", f"claim {i:02d}"),
            f"o_{i:02d}",
            f"claim {i:02d}",
        )
        for i in range(64)
    )
    observations = tuple(pair[0] for pair in reversed(pairs))
    manifest = SourceManifest(refs=tuple(pair[1] for pair in pairs))
    receipts = ObservationCrossReference(ledger, "tenant", manifest, observations, ()).evaluate()
    assert len(receipts) == 64
    assert tuple(receipt.observation_id for receipt in receipts) == tuple(
        f"o_{i:02d}" for i in range(64)
    )
    assert all(receipt.status == "UNKNOWN" and receipt.novelty == "HELD" for receipt in receipts)


def test_changed_other_source_does_not_reuse_prior_overlap():
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority)
    own = _source(ledger, authority, "own", "tenant", "claim")
    raw = ledger.add_raw("other", "tenant", b"claim beyond", authority=authority)
    ledger.transition("other", "tenant", EvidenceState.PROVENANCE_RESOLVED, authority=authority)
    other = ledger.transition(
        "other",
        "tenant",
        EvidenceState.SOURCE_REPORTED,
        supporting_spans=(
            SourceSpan(source_sha256=raw.source_sha256, start=0, end=5, quote="claim"),
        ),
        authority=authority,
    )
    observation, ref = _observation_and_ref(own, "o", "claim")
    checker = ObservationCrossReference(
        ledger, "tenant", SourceManifest(refs=(ref,)), (observation,), (other,)
    )
    assert checker.evaluate()[0].status == "OTHER_SOURCE_EXACT_TEXT_OVERLAP"
    ledger.transition("other", "tenant", EvidenceState.RETRACTED, authority=authority)
    assert checker.evaluate()[0].status == "UNKNOWN"
