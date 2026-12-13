"""Local claim overlap reads current tenant-scoped PostgreSQL evidence."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from zero_day.contracts import EvidenceState
from zero_day.evidence import EvidenceAuthority, SourceSpan
from zero_day.local_claim_overlap import LocalClaimOverlap, OverlapDenied
from zero_day.postgres_evidence import PostgresEvidenceLedger


def _reported(ledger: PostgresEvidenceLedger, authority: EvidenceAuthority,
              record_id: str, tenant_id: str, claim: str):
    source = f"Source says: {claim}".encode()
    raw = ledger.add_raw(record_id, tenant_id, source, authority=authority)
    ledger.transition(
        record_id, tenant_id, EvidenceState.PROVENANCE_RESOLVED, authority=authority,
    )
    quote = claim.encode()
    start = source.index(quote)
    span = SourceSpan(
        source_sha256=raw.source_sha256, start=start, end=start + len(quote), quote=claim,
    )
    return ledger.transition(
        record_id, tenant_id, EvidenceState.SOURCE_REPORTED, authority=authority,
        supporting_spans=(span,),
    )


def test_postgres_overlap_rechecks_stale_and_retracted_sources(pg_config):
    authority = EvidenceAuthority()
    now = datetime(2026, 12, 12, 12, tzinfo=UTC)
    ledger = PostgresEvidenceLedger(
        pg_config, schema="genesis_" + uuid4().hex, authority=authority,
        clock=lambda: now,
    )
    claim = "The measured effect is reproducible."
    stale_source = _reported(ledger, authority, "stale", "tenant", claim)
    retracted_source = _reported(ledger, authority, "retracted", "tenant", claim)
    index = LocalClaimOverlap(ledger, "tenant", (stale_source, retracted_source))

    hit = index.query(claim)
    assert hit.status == "EXACT_TEXT_OVERLAP" and hit.novelty == "HELD"
    assert {match.record_id for match in hit.matches} == {"stale", "retracted"}
    assert all(match.record_version == 3 for match in hit.matches)
    assert index.query("No matching claim.").status == "UNKNOWN"

    ledger.expire("stale", "tenant", now, authority=authority)
    after_expiry = index.query(claim)
    assert {match.record_id for match in after_expiry.matches} == {"retracted"}
    ledger.retract("retracted", "tenant", authority=authority)
    final = index.query(claim)
    assert final.status == "UNKNOWN" and final.novelty == "HELD" and not final.matches


def test_postgres_overlap_rejects_cross_tenant_and_forged_version(pg_config):
    authority = EvidenceAuthority()
    ledger = PostgresEvidenceLedger(
        pg_config, schema="genesis_" + uuid4().hex, authority=authority,
    )
    reported = _reported(ledger, authority, "one", "first", "Tenant one claim.")
    with pytest.raises(OverlapDenied):
        LocalClaimOverlap(ledger, "second", (reported,))
    forged = reported.model_copy(update={"version": reported.version + 1})
    with pytest.raises(OverlapDenied):
        LocalClaimOverlap(ledger, "first", (forged,))


def test_postgres_overlap_reader_failure_is_held(pg_config):
    authority = EvidenceAuthority()
    ledger = PostgresEvidenceLedger(
        pg_config, schema="genesis_" + uuid4().hex, authority=authority,
    )
    reported = _reported(ledger, authority, "one", "tenant", "Known claim.")
    index = LocalClaimOverlap(ledger, "tenant", (reported,))

    def unavailable(_record_id: str, _tenant_id: str):
        raise RuntimeError("database unavailable")

    ledger.get = unavailable  # type: ignore[method-assign]
    with pytest.raises(OverlapDenied):
        index.query("Known claim.")
