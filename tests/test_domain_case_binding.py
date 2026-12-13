"""Owner-issued local domain bindings must not turn caller claims into evidence."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, tzinfo

import pytest
from pydantic import ValidationError

from zero_day.contracts import EvidenceState
from zero_day.evidence import (
    BoundDomainCaseReceipt,
    EvidenceAuthority,
    EvidenceDenied,
    EvidenceLedger,
    SourceSpan,
    domain_case_digest,
)
from zero_day.ledger import canonical
from zero_day.sports import parse_synthetic_sports_case

NOW = datetime(2026, 12, 13, 18, tzinfo=UTC)


def source(domain: str) -> bytes:
    common: dict[str, object] = {
        "format_version": 1, "synthetic": True,
        "case_id": "case_one", "baseline_probability": 0.4,
    }
    if domain == "sports":
        common.update(quote_at="2026-12-01T00:00:00Z", event_start="2026-12-02T00:00:00Z")
    else:
        common.update(exposure_at="2026-12-02T00:00:00Z")
    return canonical(common).encode()


def reported(
    domain: str, *, raw: bytes | None = None, full_span: bool = True,
) -> tuple[EvidenceLedger, EvidenceAuthority, str, bytes]:
    auth = EvidenceAuthority()
    ledger = EvidenceLedger(auth, clock=lambda: NOW)
    body = source(domain) if raw is None else raw
    digest = hashlib.sha256(body).hexdigest()
    ledger.add_raw("record_one", "tenant_one", body, authority=auth)
    ledger.transition("record_one", "tenant_one", EvidenceState.PROVENANCE_RESOLVED,
                      authority=auth)
    span = SourceSpan(
        source_sha256=digest, start=0 if full_span else 1,
        end=len(body), quote=body.decode() if full_span else body[1:].decode(),
    )
    ledger.transition("record_one", "tenant_one", EvidenceState.SOURCE_REPORTED,
                      authority=auth, supporting_spans=(span,))
    return ledger, auth, digest, body


@pytest.mark.parametrize("domain", ["sports", "advertising"])
def test_owner_reparses_exact_bytes_and_checks_current(domain: str) -> None:
    ledger, auth, digest, raw = reported(domain)
    receipt = ledger._bind_synthetic_domain_case(
        "record_one", "tenant_one", digest, domain, NOW, authority=auth
    )
    assert receipt.domain == domain
    assert receipt.case.source_sha256 == hashlib.sha256(raw).hexdigest()
    assert receipt.case_sha256 == domain_case_digest(domain, receipt.case)
    assert receipt.span.quote.encode() == raw
    assert receipt.record_version == 3
    assert receipt.certification == "HELD"
    assert ledger.verify_current_domain_binding("tenant_one", receipt, authority=auth) == receipt
    assert ledger.historical_domain_binding("record_one", "tenant_one", authority=auth) == receipt
    with pytest.raises(EvidenceDenied, match="fresh reported"):
        ledger._bind_synthetic_domain_case(
            "record_one", "tenant_one", digest, domain, NOW, authority=auth
        )


def test_wrong_authority_tenant_digest_and_domain_cannot_bind() -> None:
    ledger, auth, digest, _ = reported("sports")
    for tenant, supplied_digest, domain, supplied_auth in (
        ("tenant_two", digest, "sports", auth),
        ("tenant_one", "0" * 64, "sports", auth),
        ("tenant_one", digest, "advertising", auth),
        ("tenant_one", digest, "sports", EvidenceAuthority()),
    ):
        with pytest.raises(EvidenceDenied):
            ledger._bind_synthetic_domain_case(
                "record_one", tenant, supplied_digest, domain, NOW, authority=supplied_auth
            )
    assert ledger._bind_synthetic_domain_case(
        "record_one", "tenant_one", digest, "sports", NOW, authority=auth
    ).domain == "sports"


def test_partial_span_and_malformed_source_cannot_be_bound() -> None:
    partial, auth, digest, _ = reported("sports", full_span=False)
    with pytest.raises(EvidenceDenied, match="exact synthetic domain source"):
        partial._bind_synthetic_domain_case(
            "record_one", "tenant_one", digest, "sports", NOW, authority=auth
        )
    malformed, auth, digest, _ = reported("sports", raw=b'{"synthetic":true}')
    with pytest.raises(EvidenceDenied, match="invalid exact synthetic domain source"):
        malformed._bind_synthetic_domain_case(
            "record_one", "tenant_one", digest, "sports", NOW, authority=auth
        )


def test_hostile_import_timezone_fails_closed_without_binding() -> None:
    class BadTimezone(tzinfo):
        def utcoffset(self, dt: datetime | None):
            raise RuntimeError("hostile timezone")

        def dst(self, dt: datetime | None):
            return None

    ledger, auth, digest, _ = reported("sports")
    bad_now = datetime(2026, 12, 13, tzinfo=BadTimezone())
    with pytest.raises(EvidenceDenied, match="invalid exact synthetic domain source"):
        ledger._bind_synthetic_domain_case(
            "record_one", "tenant_one", digest, "sports", bad_now, authority=auth
        )
    with pytest.raises(EvidenceDenied, match="unavailable"):
        ledger.historical_domain_binding("record_one", "tenant_one", authority=auth)


@pytest.mark.parametrize("target", [EvidenceState.RETRACTED, EvidenceState.STALE])
def test_historical_receipt_remains_but_current_use_is_held(target: EvidenceState) -> None:
    ledger, auth, digest, _ = reported("advertising")
    receipt = ledger._bind_synthetic_domain_case(
        "record_one", "tenant_one", digest, "advertising", NOW, authority=auth
    )
    if target is EvidenceState.RETRACTED:
        ledger.retract("record_one", "tenant_one", authority=auth)
    else:
        ledger.expire("record_one", "tenant_one", NOW, authority=auth)
    assert ledger.historical_domain_binding("record_one", "tenant_one", authority=auth) == receipt
    with pytest.raises(EvidenceDenied, match="current domain binding"):
        ledger.verify_current_domain_binding("tenant_one", receipt, authority=auth)


def test_claimed_receipt_changes_and_wrong_tenant_are_rejected() -> None:
    ledger, auth, digest, _ = reported("sports")
    receipt = ledger._bind_synthetic_domain_case(
        "record_one", "tenant_one", digest, "sports", NOW, authority=auth
    )
    for changed in (
        receipt.model_copy(update={"tenant_id": "tenant_two"}),
        receipt.model_copy(update={"case_sha256": "0" * 64}),
        receipt.model_copy(update={"span": receipt.span.model_copy(update={"quote": "changed"})}),
    ):
        with pytest.raises(EvidenceDenied):
            ledger.verify_current_domain_binding("tenant_one", changed, authority=auth)
    with pytest.raises(EvidenceDenied):
        ledger.verify_current_domain_binding("tenant_two", receipt, authority=auth)
    with pytest.raises(EvidenceDenied):
        ledger.verify_current_domain_binding(
            "tenant_one", receipt, authority=EvidenceAuthority()
        )


def test_matching_caller_receipt_without_owner_issue_has_no_authority() -> None:
    ledger, auth, digest, raw = reported("sports")
    case = parse_synthetic_sports_case(raw)
    claimed = BoundDomainCaseReceipt(
        binding_format=1, domain="sports", tenant_id="tenant_one",
        record_id="record_one", record_version=3, source_sha256=digest,
        imported_at=NOW, case=case, case_sha256=domain_case_digest("sports", case),
        span=SourceSpan(source_sha256=digest, start=0, end=len(raw), quote=raw.decode()),
        qualification="UNQUALIFIED_LABORATORY", certification="HELD",
    )
    with pytest.raises(EvidenceDenied, match="current domain binding"):
        ledger.verify_current_domain_binding("tenant_one", claimed, authority=auth)


def test_changed_owner_retained_bytes_after_issue_fail_current_check() -> None:
    ledger, auth, digest, raw = reported("sports")
    receipt = ledger._bind_synthetic_domain_case(
        "record_one", "tenant_one", digest, "sports", NOW, authority=auth
    )
    ledger._EvidenceLedger__sources[("tenant_one", digest)] = raw + b" "
    assert ledger.historical_domain_binding("record_one", "tenant_one", authority=auth) == receipt
    with pytest.raises(EvidenceDenied, match="current domain binding"):
        ledger.verify_current_domain_binding("tenant_one", receipt, authority=auth)


@pytest.mark.parametrize("field,value", [
    ("binding_format", True), ("binding_format", 1.0),
    ("record_version", True), ("record_version", 3.0),
    ("record_version", 4), ("domain", "unknown"),
    ("certification", "CERTIFIED"),
])
def test_receipt_versions_and_claims_are_closed(field: str, value: object) -> None:
    ledger, auth, digest, _ = reported("sports")
    receipt = ledger._bind_synthetic_domain_case(
        "record_one", "tenant_one", digest, "sports", NOW, authority=auth
    )
    with pytest.raises(ValidationError):
        BoundDomainCaseReceipt.model_validate(receipt.model_dump() | {field: value})
