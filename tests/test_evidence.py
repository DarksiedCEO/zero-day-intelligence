import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier, BrokenBarrierError

import pytest
from pydantic import ValidationError

from zero_day.contracts import EvidenceState
from zero_day.evidence import (
    EvidenceAuthority,
    EvidenceDenied,
    EvidenceLedger,
    EvidenceRecord,
    ExpiryDecision,
    SourceSpan,
)


def setup_ledger() -> tuple[EvidenceLedger, EvidenceAuthority]:
    authority = EvidenceAuthority()
    return EvidenceLedger(authority), authority


def test_raw_hashes_actual_bytes_and_requires_exact_authority() -> None:
    ledger, authority = setup_ledger()
    with pytest.raises(EvidenceDenied):
        ledger.add_raw("r", "t", b"signal", authority=EvidenceAuthority())
    record = ledger.add_raw("r", "t", b"signal", authority=authority)
    assert record.source_sha256 == hashlib.sha256(b"signal").hexdigest()
    assert record.state is EvidenceState.RAW
    assert record.version == 1
    with pytest.raises(ValidationError):
        record.state = EvidenceState.REPLICATED


@pytest.mark.parametrize("source", [b"", b"x" * (1024 * 1024 + 1), "source", bytearray(b"x")])
def test_raw_rejects_empty_oversized_or_coerced_source(source: object) -> None:
    ledger, authority = setup_ledger()
    with pytest.raises(EvidenceDenied):
        ledger.add_raw("r", "t", source, authority=authority)  # type: ignore[arg-type]


@pytest.mark.parametrize("limit", [0, -1, True, 1.0, "2", 4097])
def test_record_limit_configuration_is_strict_and_bounded(limit: object) -> None:
    with pytest.raises(EvidenceDenied, match="record limit"):
        EvidenceLedger(EvidenceAuthority(), max_records=limit)  # type: ignore[arg-type]


@pytest.mark.parametrize("limit", [0, -1, True, 1.0, "2", 64 * 1024 * 1024 + 1])
def test_source_byte_limit_configuration_is_strict_and_bounded(limit: object) -> None:
    with pytest.raises(EvidenceDenied, match="source byte limit"):
        EvidenceLedger(EvidenceAuthority(), max_source_bytes=limit)  # type: ignore[arg-type]


@pytest.mark.parametrize("limit", [0, -1, True, 1.0, "2", 64 * 1024 * 1024 + 1])
def test_span_quote_limit_configuration_is_strict_and_bounded(limit: object) -> None:
    with pytest.raises(EvidenceDenied, match="span quote byte limit"):
        EvidenceLedger(EvidenceAuthority(), max_span_quote_bytes=limit)  # type: ignore[arg-type]


def test_raw_source_budget_counts_distinct_tenant_sources_without_partial_insert() -> None:
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority, max_records=5, max_source_bytes=6)
    first = ledger.add_raw("first", "tenant-a", b"abc", authority=authority)
    ledger.add_raw("duplicate", "tenant-a", b"abc", authority=authority)
    second = ledger.add_raw("second", "tenant-a", b"def", authority=authority)
    assert first.source_sha256 != second.source_sha256
    with pytest.raises(EvidenceDenied, match="source byte limit"):
        ledger.add_raw("blocked", "tenant-b", b"abc", authority=authority)
    with pytest.raises(EvidenceDenied, match="record unavailable"):
        ledger.get("blocked", "tenant-b")
    assert len(ledger._EvidenceLedger__records) == 3
    assert len(ledger._EvidenceLedger__sources) == 2
    assert ledger._EvidenceLedger__source_bytes == 6
    # A rejected cross-tenant copy cannot consume the remaining record slot.
    ledger.add_hypothesis("derived", "tenant-a", ("first",), authority=authority)


def test_record_budget_includes_derived_records_and_preserves_existing_rows() -> None:
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority, max_records=2, max_source_bytes=10)
    original = ledger.add_raw("raw", "tenant", b"abc", authority=authority)
    derived = ledger.add_creative("creative", "tenant", ("raw",), authority=authority)
    with pytest.raises(EvidenceDenied, match="record limit"):
        ledger.add_raw("blocked", "tenant", b"def", authority=authority)
    with pytest.raises(EvidenceDenied, match="record limit"):
        ledger.add_hypothesis("blocked-h", "tenant", ("raw",), authority=authority)
    assert ledger.get("raw", "tenant") == original
    assert ledger.get("creative", "tenant") == derived
    assert len(ledger._EvidenceLedger__sources) == 1
    assert ledger._EvidenceLedger__source_bytes == 3


def test_concurrent_raw_writes_cannot_both_pass_one_record_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority, max_records=1)
    entered = Barrier(2)
    start = Barrier(3)
    original_new_id = ledger._new_id

    def pause_after_budget_check(record_id: str) -> None:
        original_new_id(record_id)
        try:
            entered.wait(timeout=5)
        except BrokenBarrierError:
            pass

    monkeypatch.setattr(ledger, "_new_id", pause_after_budget_check)

    def write(record_id: str) -> EvidenceRecord:
        start.wait(timeout=5)
        return ledger.add_raw(record_id, "tenant", record_id.encode(), authority=authority)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(write, record_id) for record_id in ("first", "second")]
        start.wait(timeout=5)
        failures = [future.exception(timeout=10) for future in futures]
    assert sum(failure is None for failure in failures) == 1
    assert sum(isinstance(failure, EvidenceDenied) for failure in failures) == 1
    records = ledger._EvidenceLedger__records
    sources = ledger._EvidenceLedger__sources
    assert len(records) == len(sources) == 1
    assert ledger._EvidenceLedger__source_bytes == len(next(iter(sources.values())))


def test_span_quote_budget_rejects_transition_without_partial_update() -> None:
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority, max_span_quote_bytes=6)
    for record_id, source in (("first", b"abc"), ("second", b"def"), ("third", b"ghi")):
        raw = ledger.add_raw(record_id, "tenant", source, authority=authority)
        ledger.transition(
            record_id, "tenant", EvidenceState.PROVENANCE_RESOLVED, authority=authority
        )
        span = SourceSpan(source_sha256=raw.source_sha256, start=0, end=3, quote=source.decode())
        if record_id == "third":
            before = ledger.get(record_id, "tenant")
            with pytest.raises(EvidenceDenied, match="span quote byte limit"):
                ledger.transition(
                    record_id, "tenant", EvidenceState.SOURCE_REPORTED,
                    supporting_spans=(span,), authority=authority,
                )
            assert ledger.get(record_id, "tenant") == before
        else:
            ledger.transition(
                record_id, "tenant", EvidenceState.SOURCE_REPORTED,
                supporting_spans=(span,), authority=authority,
            )
    assert ledger._EvidenceLedger__span_quote_bytes == 6


def test_binding_quote_budget_counts_receipt_without_partial_insert() -> None:
    source = (
        b'{"format_version":1,"synthetic":true,"statement":"hello",'
        b'"value":0.5,"baseline_probability":1}'
    )
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority, max_span_quote_bytes=2 * len(source) - 1)
    raw = ledger.add_raw("raw", "tenant", source, authority=authority)
    ledger.transition("raw", "tenant", EvidenceState.PROVENANCE_RESOLVED, authority=authority)
    span = SourceSpan(
        source_sha256=raw.source_sha256, start=0, end=len(source), quote=source.decode()
    )
    reported = ledger.transition(
        "raw", "tenant", EvidenceState.SOURCE_REPORTED,
        supporting_spans=(span,), authority=authority,
    )
    with pytest.raises(EvidenceDenied, match="span quote byte limit"):
        ledger._bind_synthetic_observation(
            "raw", "tenant", raw.source_sha256, "observation",
            datetime(2026, 11, 29, tzinfo=UTC), authority=authority,
        )
    assert ledger.get("raw", "tenant") == reported
    assert ledger._EvidenceLedger__span_quote_bytes == len(source)
    with pytest.raises(EvidenceDenied, match="binding unavailable"):
        ledger.historical_binding("raw", "tenant", authority=authority)

    allowed = EvidenceLedger(authority, max_span_quote_bytes=2 * len(source))
    allowed.add_raw("raw", "tenant", source, authority=authority)
    allowed.transition("raw", "tenant", EvidenceState.PROVENANCE_RESOLVED, authority=authority)
    allowed.transition(
        "raw", "tenant", EvidenceState.SOURCE_REPORTED,
        supporting_spans=(span,), authority=authority,
    )
    allowed._bind_synthetic_observation(
        "raw", "tenant", raw.source_sha256, "observation",
        datetime(2026, 11, 29, tzinfo=UTC), authority=authority,
    )
    assert allowed._EvidenceLedger__span_quote_bytes == 2 * len(source)


def test_factual_progression_checks_exact_utf8_byte_span() -> None:
    ledger, authority = setup_ledger()
    raw = ledger.add_raw("r", "t", "α signal".encode(), authority=authority)
    resolved = ledger.transition("r", "t", EvidenceState.PROVENANCE_RESOLVED, authority=authority)
    assert resolved.version == 2
    span = SourceSpan(source_sha256=raw.source_sha256, start=3, end=9, quote="signal")
    reported = ledger.transition(
        "r",
        "t",
        EvidenceState.SOURCE_REPORTED,
        authority=authority,
        supporting_spans=(span,),
    )
    assert reported.supporting_spans == (span,)
    assert reported.state is EvidenceState.SOURCE_REPORTED
    assert reported.version == 3


@pytest.mark.parametrize(
    "changes",
    [
        {"source_sha256": "f" * 64},
        {"start": 1},
        {"end": 100},
        {"quote": "fabricated"},
    ],
)
def test_fabricated_spans_never_promote_source(changes: dict[str, object]) -> None:
    ledger, authority = setup_ledger()
    raw = ledger.add_raw("r", "t", b"signal", authority=authority)
    resolved = ledger.transition("r", "t", EvidenceState.PROVENANCE_RESOLVED, authority=authority)
    span = SourceSpan.model_validate(
        {
            "source_sha256": raw.source_sha256,
            "start": 0,
            "end": 6,
            "quote": "signal",
        }
        | changes
    )
    with pytest.raises(EvidenceDenied):
        ledger.transition(
            "r",
            "t",
            EvidenceState.SOURCE_REPORTED,
            authority=authority,
            supporting_spans=(span,),
        )
    assert ledger.get("r", "t") == resolved


@pytest.mark.parametrize(
    "changes",
    [
        {"start": -1},
        {"end": 0},
        {"start": True},
        {"start": "0"},
        {"quote": ""},
        {"source_sha256": "bad"},
        {"trusted": True},
    ],
)
def test_span_contract_rejects_invalid_offsets_and_claims(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        SourceSpan.model_validate(
            {
                "source_sha256": "a" * 64,
                "start": 0,
                "end": 1,
                "quote": "a",
            }
            | changes
        )


def test_source_cannot_skip_provenance_or_assert_support_without_spans() -> None:
    ledger, authority = setup_ledger()
    ledger.add_raw("r", "t", b"signal", authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.transition("r", "t", EvidenceState.SOURCE_REPORTED, authority=authority)
    ledger.transition("r", "t", EvidenceState.PROVENANCE_RESOLVED, authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.transition("r", "t", EvidenceState.SOURCE_REPORTED, authority=authority)


def test_unvalidated_span_instance_cannot_bypass_offset_validation() -> None:
    ledger, authority = setup_ledger()
    raw = ledger.add_raw("r", "t", b"signal", authority=authority)
    ledger.transition("r", "t", EvidenceState.PROVENANCE_RESOLVED, authority=authority)
    forged = SourceSpan.model_construct(
        source_sha256=raw.source_sha256,
        start=-6,
        end=6,
        quote="signal",
    )
    with pytest.raises(EvidenceDenied):
        ledger.transition(
            "r",
            "t",
            EvidenceState.SOURCE_REPORTED,
            authority=authority,
            supporting_spans=(forged,),
        )


@pytest.mark.parametrize(
    "target",
    [
        EvidenceState.SPAN_SUPPORTED,
        EvidenceState.CORROBORATED,
        EvidenceState.COMPUTED,
        EvidenceState.EXPERIMENTALLY_SUPPORTED,
        EvidenceState.REPLICATED,
        EvidenceState.INFERRED,
        EvidenceState.STALE,
    ],
)
def test_semantic_and_receipt_promotions_are_held(target: EvidenceState) -> None:
    ledger, authority = setup_ledger()
    ledger.add_raw("r", "t", b"signal", authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.transition("r", "t", target, authority=authority)


def test_creative_lineage_cannot_launder_itself_into_facts() -> None:
    ledger, authority = setup_ledger()
    ledger.add_raw("r", "t", b"signal", authority=authority)
    ledger.add_creative("c", "t", ("r",), authority=authority)
    ledger.add_hypothesis("h", "t", ("c",), authority=authority)
    for record_id in ("c", "h"):
        for target in (EvidenceState.PROVENANCE_RESOLVED, EvidenceState.SOURCE_REPORTED):
            with pytest.raises(EvidenceDenied):
                ledger.transition(record_id, "t", target, authority=authority)
    external = ledger.add_raw("external", "t", b"independent observation", authority=authority)
    assert external.parents == ()
    assert external.state is EvidenceState.RAW


def test_missing_cross_tenant_duplicate_and_cyclic_parents_are_denied() -> None:
    ledger, authority = setup_ledger()
    ledger.add_raw("r", "t", b"signal", authority=authority)
    for parents in ((), ("missing",), ("r", "r"), ("h",)):
        with pytest.raises(EvidenceDenied):
            ledger.add_hypothesis("h", "t", parents, authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.add_hypothesis("h", "other", ("r",), authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.add_raw("r", "t", b"replacement", authority=authority)
    ledger.add_hypothesis("h", "t", ("r",), authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.add_hypothesis("r", "t", ("h",), authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.get("r", "other")


def test_retraction_contests_transitive_dependents_without_affecting_other_tenants() -> None:
    ledger, authority = setup_ledger()
    ledger.add_raw("r", "t", b"signal", authority=authority)
    ledger.add_hypothesis("h", "t", ("r",), authority=authority)
    ledger.add_creative("c", "t", ("h",), authority=authority)
    other = ledger.add_raw("other", "other", b"unrelated", authority=authority)
    ledger.retract("r", "t", authority=authority)
    assert ledger.get("r", "t").state is EvidenceState.RETRACTED
    assert ledger.get("h", "t").state is EvidenceState.CONTESTED
    assert ledger.get("c", "t").state is EvidenceState.CONTESTED
    assert ledger.get("other", "other") == other
    for parent in ("r", "h", "c"):
        with pytest.raises(EvidenceDenied):
            ledger.add_hypothesis("new", "t", (parent,), authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.transition("h", "t", EvidenceState.PROVENANCE_RESOLVED, authority=authority)


def test_poisoned_descendant_denies_retraction_without_partial_changes() -> None:
    ledger, authority = setup_ledger()
    ledger.add_raw("r", "tenant-a", b"signal", authority=authority)
    ledger.add_hypothesis("h", "tenant-a", ("r",), authority=authority)
    ledger.add_raw("other-root", "tenant-b", b"other", authority=authority)
    ledger.add_hypothesis("other-child", "tenant-b", ("other-root",), authority=authority)

    # Simulate damaged stored lineage. Public insertion rejects this crossing;
    # invalidation must still fail atomically if storage is poisoned.
    records = ledger._EvidenceLedger__records
    records["other-child"] = records["other-child"].model_copy(update={"parents": ("h",)})
    before = dict(records)

    with pytest.raises(EvidenceDenied, match="invalid cross-tenant lineage"):
        ledger.retract("r", "tenant-a", authority=authority)

    assert records == before
    assert records["r"].state is EvidenceState.RAW
    assert records["h"].state is EvidenceState.HYPOTHESIS


def test_untyped_transitions_and_forged_authority_fail_closed() -> None:
    ledger, authority = setup_ledger()
    raw = ledger.add_raw("r", "t", b"signal", authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.transition("r", "t", "PROVENANCE_RESOLVED", authority=authority)  # type: ignore[arg-type]
    with pytest.raises(EvidenceDenied):
        ledger.transition(
            "r",
            "t",
            EvidenceState.PROVENANCE_RESOLVED,
            authority=EvidenceAuthority(),
        )
    assert ledger.get("r", "t") == raw


def test_external_record_cannot_be_inserted_as_trusted_state() -> None:
    with pytest.raises(ValidationError):
        EvidenceRecord(
            record_id="r",
            tenant_id="t",
            state="REPLICATED",
            source_sha256="a" * 64,
            parents=(),
            supporting_spans=(),
            version=1,
        )


_EXPIRY_TIME = datetime(2026, 12, 12, 12, tzinfo=UTC)


def test_expiry_exact_boundary_contests_descendants_and_blocks_reuse() -> None:
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority, clock=lambda: _EXPIRY_TIME)
    ledger.add_raw("root", "tenant", b"signal", authority=authority)
    ledger.add_hypothesis("child", "tenant", ("root",), authority=authority)
    ledger.add_creative("grandchild", "tenant", ("child",), authority=authority)
    other = ledger.add_raw("other", "other-tenant", b"other", authority=authority)

    expired = ledger.expire("root", "tenant", _EXPIRY_TIME, authority=authority)
    assert (expired.state, expired.version) == (EvidenceState.STALE, 2)
    assert ledger.get("child", "tenant").state is EvidenceState.CONTESTED
    assert ledger.get("grandchild", "tenant").state is EvidenceState.CONTESTED
    assert ledger.get("other", "other-tenant") == other
    with pytest.raises(EvidenceDenied):
        ledger.expire("root", "tenant", _EXPIRY_TIME, authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.add_hypothesis("new", "tenant", ("root",), authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.transition("root", "tenant", EvidenceState.PROVENANCE_RESOLVED, authority=authority)


def test_expiry_before_boundary_and_generic_stale_transition_are_denied() -> None:
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority, clock=lambda: _EXPIRY_TIME - timedelta(microseconds=1))
    original = ledger.add_raw("root", "tenant", b"signal", authority=authority)
    with pytest.raises(EvidenceDenied, match="not expired"):
        ledger.expire("root", "tenant", _EXPIRY_TIME, authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.transition("root", "tenant", EvidenceState.STALE, authority=authority)
    assert ledger.get("root", "tenant") == original


def test_expiry_requires_explicit_valid_trusted_clock() -> None:
    authority = EvidenceAuthority()
    no_clock = EvidenceLedger(authority)
    original = no_clock.add_raw("root", "tenant", b"signal", authority=authority)
    with pytest.raises(EvidenceDenied, match="trusted expiry clock unavailable"):
        no_clock.expire("root", "tenant", _EXPIRY_TIME, authority=authority)
    assert no_clock.get("root", "tenant") == original

    def broken_clock() -> datetime:
        raise RuntimeError("clock failed")

    for clock in (lambda: datetime(2026, 12, 12), broken_clock, lambda: object()):
        ledger = EvidenceLedger(authority, clock=clock)  # type: ignore[arg-type]
        row = ledger.add_raw("root", "tenant", b"signal", authority=authority)
        with pytest.raises(EvidenceDenied, match="invalid trusted expiry clock"):
            ledger.expire("root", "tenant", _EXPIRY_TIME, authority=authority)
        assert ledger.get("root", "tenant") == row


def test_expiry_decision_revalidates_forged_copy_and_record_version() -> None:
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority)
    raw = ledger.add_raw("root", "tenant", b"signal", authority=authority)
    decision = ExpiryDecision(
        version=1, tenant_id="tenant", record_id="root", expected_version=raw.version,
        expires_at=_EXPIRY_TIME, decided_at=_EXPIRY_TIME,
    )
    with pytest.raises(EvidenceDenied, match="invalid expiry decision"):
        ledger._apply_expiry(
            decision.model_copy(update={"expected_version": True}), authority=authority
        )
    with pytest.raises(EvidenceDenied, match="record version mismatch"):
        ledger._apply_expiry(
            decision.model_copy(update={"expected_version": 2}), authority=authority
        )
    with pytest.raises(EvidenceDenied):
        ledger._apply_expiry(decision, authority=EvidenceAuthority())
    assert ledger.get("root", "tenant") == raw
    assert ledger._apply_expiry(decision, authority=authority).state is EvidenceState.STALE
    with pytest.raises(EvidenceDenied):
        ledger._apply_expiry(decision, authority=authority)


def test_expiry_poisoned_cross_tenant_lineage_is_atomic() -> None:
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority, clock=lambda: _EXPIRY_TIME)
    ledger.add_raw("root", "tenant-a", b"signal", authority=authority)
    ledger.add_hypothesis("child", "tenant-a", ("root",), authority=authority)
    ledger.add_raw("other-root", "tenant-b", b"other", authority=authority)
    ledger.add_hypothesis("other-child", "tenant-b", ("other-root",), authority=authority)
    records = ledger._EvidenceLedger__records
    records["other-child"] = records["other-child"].model_copy(update={"parents": ("child",)})
    before = dict(records)
    with pytest.raises(EvidenceDenied, match="invalid cross-tenant lineage"):
        ledger.expire("root", "tenant-a", _EXPIRY_TIME, authority=authority)
    assert records == before


def test_expiry_revokes_current_binding_but_retains_historical_receipt() -> None:
    source = (
        b'{"format_version":1,"synthetic":true,"statement":"hello",'
        b'"value":0.5,"baseline_probability":1}'
    )
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority, clock=lambda: _EXPIRY_TIME)
    raw = ledger.add_raw("root", "tenant", source, authority=authority)
    ledger.transition("root", "tenant", EvidenceState.PROVENANCE_RESOLVED, authority=authority)
    span = SourceSpan(
        source_sha256=raw.source_sha256, start=0, end=len(source), quote=source.decode()
    )
    ledger.transition(
        "root", "tenant", EvidenceState.SOURCE_REPORTED,
        supporting_spans=(span,), authority=authority,
    )
    ledger._bind_synthetic_observation(
        "root", "tenant", raw.source_sha256, "observation", _EXPIRY_TIME,
        authority=authority,
    )
    receipt = ledger.historical_binding("root", "tenant", authority=authority)
    assert ledger.verify_current_binding("tenant", receipt, authority=authority) == receipt
    ledger.expire("root", "tenant", _EXPIRY_TIME, authority=authority)
    assert ledger.historical_binding("root", "tenant", authority=authority) == receipt
    with pytest.raises(EvidenceDenied, match="current binding verification denied"):
        ledger.verify_current_binding("tenant", receipt, authority=authority)
