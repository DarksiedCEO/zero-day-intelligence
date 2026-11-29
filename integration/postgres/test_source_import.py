"""Importer uses actual fresh owned PostgreSQL, never an ambient database."""

import hashlib
import json
from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from zero_day.contracts import EvidenceState
from zero_day.evidence import EvidenceAuthority, EvidenceDenied, SourceSpan
from zero_day.ledger import canonical
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.source_import import SourceImportDenied, SourceImporter, SourceImportFailed

NOW = datetime(2026, 11, 29, tzinfo=UTC)
SOURCE = json.dumps(
    dict(
        format_version=1,
        synthetic=True,
        statement="naïve fixture",
        value=0.6,
        baseline_probability=0.5,
    ),
    ensure_ascii=False,
).encode()
SHA = hashlib.sha256(SOURCE).hexdigest()


@pytest.fixture
def owner(pg_config):
    authority = EvidenceAuthority()
    ledger = PostgresEvidenceLedger(pg_config, schema="genesis_" + uuid4().hex, authority=authority)
    return ledger, authority


def run(ledger, authority, **kwargs):
    return SourceImporter(ledger, clock=lambda: NOW).import_bytes(
        "source", "tenant", "observation", SOURCE, SHA, authority=authority, **kwargs
    )


def test_exact_source_reopen_and_retraction(pg_config, owner):
    ledger, authority = owner
    receipt = run(ledger, authority)
    assert receipt.observation.source_sha256 == SHA == receipt.source_sha256
    assert receipt.span.quote.encode() == SOURCE
    assert (receipt.span.start, receipt.span.end) == (0, len(SOURCE))
    assert receipt.imported_at == receipt.observation.observed_at == NOW
    assert receipt.observation.statement == "naïve fixture"
    assert receipt.qualification == "UNQUALIFIED_LABORATORY"
    reopened = PostgresEvidenceLedger(
        pg_config, schema=ledger.schema, authority=EvidenceAuthority()
    )
    record = reopened.get("source", "tenant")
    assert record.version == receipt.record_version == 3
    assert record.state is EvidenceState.SOURCE_REPORTED
    assert record.supporting_spans == (receipt.span,)
    with pytest.raises(EvidenceDenied):
        reopened.get("source", "other")
    ledger.retract("source", "tenant", authority=authority)
    assert ledger.get("source", "tenant").version != receipt.record_version
    # The detached historical observation is not a live revocation gate.
    assert receipt.observation.observed_at == NOW


def test_duplicate_and_tenant_local_ids(owner):
    ledger, authority = owner
    run(ledger, authority)
    with pytest.raises(SourceImportFailed):
        run(ledger, authority)
    assert ledger.get("source", "tenant").version == 3
    other = SourceImporter(ledger, clock=lambda: NOW).import_bytes(
        "source", "other", "other", SOURCE, SHA, authority=authority
    )
    assert other.tenant_id == "other"


def test_authority_precedes_clock_and_io(owner, monkeypatch):
    ledger, _ = owner

    def forbidden(*args, **kwargs):
        pytest.fail("wrong authority reached clock/storage")

    monkeypatch.setattr(ledger.config.__class__, "connect", forbidden)
    importer = SourceImporter(ledger, clock=forbidden)
    with pytest.raises(EvidenceDenied):
        importer.import_bytes(
            "source", "tenant", "observation", SOURCE, SHA, authority=EvidenceAuthority()
        )


@pytest.mark.parametrize("boundary", [1, 2, 3])
def test_lost_responses_leave_real_prefix_and_no_receipt(owner, monkeypatch, boundary):
    ledger, authority = owner
    original_raw, original_transition = ledger.add_raw, ledger.transition
    calls = 0

    def after_commit(method, *args, **kwargs):
        nonlocal calls
        result = method(*args, **kwargs)
        calls += 1
        if calls == boundary:
            raise RuntimeError("lost response after durable owner call")
        return result

    monkeypatch.setattr(ledger, "add_raw", lambda *a, **k: after_commit(original_raw, *a, **k))
    monkeypatch.setattr(
        ledger, "transition", lambda *a, **k: after_commit(original_transition, *a, **k)
    )
    with pytest.raises(SourceImportFailed, match="no receipt"):
        run(ledger, authority)
    record = ledger.get("source", "tenant")
    assert record.version == boundary
    assert (
        record.state
        == [EvidenceState.RAW, EvidenceState.PROVENANCE_RESOLVED, EvidenceState.SOURCE_REPORTED][
            boundary - 1
        ]
    )
    with pytest.raises(SourceImportFailed):
        run(ledger, authority)
    assert ledger.get("source", "tenant") == record


@pytest.mark.parametrize("clock", [lambda: datetime(2026, 1, 1), lambda: "yesterday"])
def test_invalid_clock_before_write(owner, clock):
    ledger, authority = owner
    with pytest.raises(SourceImportDenied):
        SourceImporter(ledger, clock=clock).import_bytes(
            "source", "tenant", "observation", SOURCE, SHA, authority=authority
        )
    with pytest.raises(EvidenceDenied):
        ledger.get("source", "tenant")


def test_decreasing_clock_before_write(owner):
    ledger, authority = owner
    times = iter((NOW, NOW - timedelta(seconds=1)))
    importer = SourceImporter(ledger, clock=lambda: next(times))
    importer.import_bytes("source", "tenant", "observation", SOURCE, SHA, authority=authority)
    with pytest.raises(SourceImportDenied):
        importer.import_bytes("new", "tenant", "new", SOURCE, SHA, authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.get("new", "tenant")


def test_invalid_document_and_ids_before_write(owner):
    ledger, authority = owner
    for raw, digest, record_id in ((SOURCE + b" ", SHA, "source"), (SOURCE, SHA, "bad/path")):
        with pytest.raises(SourceImportDenied):
            SourceImporter(ledger, clock=lambda: NOW).import_bytes(
                record_id, "tenant", "observation", raw, digest, authority=authority
            )
    with pytest.raises(EvidenceDenied):
        ledger.get("source", "tenant")


@pytest.mark.parametrize("boundary", [1, 2, 3])
def test_failure_before_owner_call_leaves_only_committed_prefix(owner, monkeypatch, boundary):
    ledger, authority = owner
    original_raw, original_transition = ledger.add_raw, ledger.transition
    calls = 0

    def before_call(method, *args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == boundary:
            raise RuntimeError("storage unavailable before mutation")
        return method(*args, **kwargs)

    monkeypatch.setattr(ledger, "add_raw", lambda *a, **k: before_call(original_raw, *a, **k))
    monkeypatch.setattr(
        ledger, "transition", lambda *a, **k: before_call(original_transition, *a, **k)
    )
    with pytest.raises(SourceImportFailed):
        run(ledger, authority)
    if boundary == 1:
        with pytest.raises(EvidenceDenied):
            ledger.get("source", "tenant")
    else:
        assert ledger.get("source", "tenant").version == boundary - 1


def test_equivalent_timezone_normalized_and_observation_digest(owner):
    ledger, authority = owner
    offset = NOW.astimezone(timezone(timedelta(hours=-8)))
    receipt = SourceImporter(ledger, clock=lambda: offset).import_bytes(
        "source", "tenant", "observation", SOURCE, SHA, authority=authority
    )
    assert receipt.imported_at.tzinfo is UTC
    assert receipt.imported_at == NOW
    assert (
        receipt.observation_sha256
        == hashlib.sha256(
            canonical(receipt.observation.model_dump(mode="json")).encode()
        ).hexdigest()
    )


def test_failed_clock_is_explicit_denial_before_storage(owner):
    ledger, authority = owner

    def unavailable():
        raise RuntimeError("clock unavailable")

    with pytest.raises(SourceImportDenied, match="clock"):
        SourceImporter(ledger, clock=unavailable).import_bytes(
            "source", "tenant", "observation", SOURCE, SHA, authority=authority
        )
    with pytest.raises(EvidenceDenied):
        ledger.get("source", "tenant")


def test_mismatched_final_acknowledgment_returns_no_receipt(owner, monkeypatch):
    ledger, authority = owner
    original = ledger.transition

    def mismatched(*args, **kwargs):
        result = original(*args, **kwargs)
        if result.state is EvidenceState.SOURCE_REPORTED:
            return result.model_copy(update={"version": 4})
        return result

    monkeypatch.setattr(ledger, "transition", mismatched)
    with pytest.raises(SourceImportFailed):
        run(ledger, authority)
    assert ledger.get("source", "tenant").version == 3


@pytest.mark.parametrize("boundary", [1, 2])
@pytest.mark.parametrize(
    "field,value",
    [
        ("tenant_id", "other"),
        ("record_id", "other"),
        ("version", 99),
        (
            "supporting_spans",
            (SourceSpan(source_sha256=SHA, start=0, end=len(SOURCE), quote=SOURCE.decode()),),
        ),
        ("parents", ("unexpected",)),
        ("source_sha256", "0" * 64),
        ("state", EvidenceState.RETRACTED),
    ],
)
def test_intermediate_bad_ack_stops_at_actual_committed_prefix(
    owner, monkeypatch, boundary, field, value
):
    ledger, authority = owner
    original_raw, original_transition = ledger.add_raw, ledger.transition
    calls = 0

    def inconsistent(method, *args, **kwargs):
        nonlocal calls
        result = method(*args, **kwargs)
        calls += 1
        if calls == boundary:
            return result.model_copy(update={field: value})
        return result

    monkeypatch.setattr(ledger, "add_raw", lambda *a, **k: inconsistent(original_raw, *a, **k))
    monkeypatch.setattr(
        ledger, "transition", lambda *a, **k: inconsistent(original_transition, *a, **k)
    )
    with pytest.raises(SourceImportFailed, match="no receipt"):
        run(ledger, authority)
    assert calls == boundary
    retained = ledger.get("source", "tenant")
    assert retained.version == boundary
    assert retained.state is (
        EvidenceState.RAW if boundary == 1 else EvidenceState.PROVENANCE_RESOLVED
    )


@pytest.mark.parametrize("field", ["value", "baseline_probability"])
@pytest.mark.parametrize(
    "token",
    ["1.00000000000000000000000000000001", "-1e-9999", "1e9999999999999999999999", "9" * 5000],
)
def test_exact_outside_probability_never_mutates(owner, field, token):
    ledger, authority = owner
    original = b"0.6" if field == "value" else b"0.5"
    raw = SOURCE.replace(original, token.encode())
    with pytest.raises(SourceImportDenied):
        SourceImporter(ledger, clock=lambda: NOW).import_bytes(
            "source",
            "tenant",
            "observation",
            raw,
            hashlib.sha256(raw).hexdigest(),
            authority=authority,
        )
    with pytest.raises(EvidenceDenied):
        ledger.get("source", "tenant")
