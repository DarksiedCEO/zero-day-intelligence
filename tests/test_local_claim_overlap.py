"""Lexical duplicate signals must stay tenant-bound and non-certifying."""

import hashlib
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from zero_day.contracts import EvidenceState
from zero_day.evidence import EvidenceAuthority, EvidenceLedger, EvidenceRecord, SourceSpan
from zero_day.local_claim_overlap import (
    ClaimReference,
    LocalClaimOverlap,
    OverlapDenied,
    OverlapResult,
)


def reported(
    ledger: EvidenceLedger,
    authority: EvidenceAuthority,
    record_id: str,
    tenant: str,
    quote: str,
) -> EvidenceRecord:
    source = quote.encode("utf-8")
    raw = ledger.add_raw(record_id, tenant, source, authority=authority)
    ledger.transition(
        record_id, tenant, EvidenceState.PROVENANCE_RESOLVED, authority=authority
    )
    span = SourceSpan(
        source_sha256=raw.source_sha256, start=0, end=len(source), quote=quote
    )
    return ledger.transition(
        record_id, tenant, EvidenceState.SOURCE_REPORTED,
        supporting_spans=(span,), authority=authority,
    )


def test_known_duplicate_reports_only_exact_lexical_overlap() -> None:
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority)
    record = reported(ledger, authority, "source", "tenant", "A  bounded\n claim")
    index = LocalClaimOverlap(ledger, "tenant", (record,))
    result = index.query("A bounded claim")
    assert result.status == "EXACT_TEXT_OVERLAP"
    assert result.novelty == "HELD"
    assert result.query_sha256 == hashlib.sha256(b"A bounded claim").hexdigest()
    assert result.matches == (
        ClaimReference(
            tenant_id="tenant", record_id="source", record_version=3,
            source_sha256=record.source_sha256, span=record.supporting_spans[0],
        ),
    )
    assert index.query("A different claim").status == "UNKNOWN"
    assert index.query("A different claim").novelty == "HELD"


def test_unicode_nfc_and_whitespace_only_no_semantic_substitution() -> None:
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority)
    record = reported(ledger, authority, "source", "tenant", "Cafe\u0301\t signal")
    index = LocalClaimOverlap(ledger, "tenant", (record,))
    assert index.query("Caf\u00e9 signal").status == "EXACT_TEXT_OVERLAP"
    assert index.query("coffee signal").status == "UNKNOWN"
    assert index.query("caf\u00e9 signal").status == "UNKNOWN"


def test_stale_and_retracted_sources_are_excluded_on_current_read() -> None:
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority, clock=lambda: datetime(2026, 12, 1, tzinfo=UTC))
    stale = reported(ledger, authority, "stale", "tenant", "same claim")
    retracted = reported(ledger, authority, "retracted", "tenant", "same claim")
    index = LocalClaimOverlap(ledger, "tenant", (stale, retracted))
    ledger.expire(
        "stale", "tenant", datetime(2026, 12, 1, tzinfo=UTC), authority=authority
    )
    ledger.transition(
        "retracted", "tenant", EvidenceState.RETRACTED, authority=authority
    )
    result = index.query("same claim")
    assert result.status == "UNKNOWN"
    assert result.matches == ()
    assert result.novelty == "HELD"


def test_cross_tenant_or_forged_reference_is_denied() -> None:
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority)
    local = reported(ledger, authority, "local", "tenant-a", "one claim")
    foreign = reported(ledger, authority, "foreign", "tenant-b", "one claim")
    with pytest.raises(OverlapDenied, match="cross-tenant"):
        LocalClaimOverlap(ledger, "tenant-a", (foreign,))
    with pytest.raises(OverlapDenied, match="changed before indexing"):
        LocalClaimOverlap(ledger, "tenant-a", (local.model_copy(update={"version": 4}),))
    wrong_span = local.supporting_spans[0].model_copy(update={"quote": "forged"})
    with pytest.raises(OverlapDenied, match="changed before indexing"):
        LocalClaimOverlap(
            ledger, "tenant-a",
            (local.model_copy(update={"supporting_spans": (wrong_span,)}),),
        )
    with pytest.raises(ValidationError):
        ClaimReference.model_validate({
            "tenant_id": "tenant-a", "record_id": "local", "record_version": True,
            "source_sha256": local.source_sha256, "span": local.supporting_spans[0],
        })


def test_disputed_record_cannot_be_indexed_or_reused() -> None:
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority)
    record = reported(ledger, authority, "source", "tenant", "claim")
    index = LocalClaimOverlap(ledger, "tenant", (record,))
    ledger.transition("source", "tenant", EvidenceState.CONTESTED, authority=authority)
    assert index.query("claim").status == "UNKNOWN"
    with pytest.raises(OverlapDenied, match="reported source spans"):
        LocalClaimOverlap(ledger, "tenant", (ledger.get("source", "tenant"),))


def test_corpus_query_and_match_caps_fail_closed() -> None:
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority)
    record = reported(ledger, authority, "source", "tenant", "claim")
    with pytest.raises(OverlapDenied, match="bounded tuple"):
        LocalClaimOverlap(ledger, "tenant", (record,) * 129)
    index = LocalClaimOverlap(ledger, "tenant", (record,))
    with pytest.raises(OverlapDenied, match="bounds"):
        index.query("x" * 4097)
    with pytest.raises(OverlapDenied, match="empty"):
        index.query(" \t\n")
    records = tuple(
        reported(ledger, authority, f"copy_{number}", "tenant", "same claim")
        for number in range(33)
    )
    crowded = LocalClaimOverlap(ledger, "tenant", records)
    with pytest.raises(OverlapDenied, match="match budget"):
        crowded.query("same claim")


def test_unknown_and_match_contract_cannot_be_mislabeled() -> None:
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority)
    index = LocalClaimOverlap(ledger, "tenant", ())
    empty = index.query("question")
    assert empty.status == "UNKNOWN" and empty.matches == ()
    with pytest.raises(ValidationError):
        OverlapResult(
            status="EXACT_TEXT_OVERLAP", query_sha256=empty.query_sha256, matches=()
        )
    with pytest.raises(ValidationError):
        OverlapResult(
            status="UNKNOWN", novelty="CERTIFIED",
            query_sha256=empty.query_sha256, matches=(),
        )


def test_malformed_current_reader_record_denies_instead_of_reporting_unknown() -> None:
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority)
    record = reported(ledger, authority, "source", "tenant", "claim")

    class Reader:
        def __init__(self) -> None:
            self.current = record

        def get(self, record_id: str, tenant_id: str) -> EvidenceRecord:
            assert (record_id, tenant_id) == ("source", "tenant")
            return self.current

    reader = Reader()
    index = LocalClaimOverlap(reader, "tenant", (record,))
    reader.current = record.model_copy(update={"supporting_spans": None})
    with pytest.raises(OverlapDenied, match="invalid current source"):
        index.query("claim")
