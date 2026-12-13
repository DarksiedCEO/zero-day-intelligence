from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from zero_day.contracts import EvidenceState
from zero_day.evidence import EvidenceAuthority, EvidenceDenied, SourceSpan
from zero_day.ledger import canonical
from zero_day.postgres import PostgresScopeError
from zero_day.postgres_evidence import (
    PostgresEvidenceLedger,
    _BindDomainCase,
    _Expire,
    decode_operation,
)


def test_operation_contract_rejects_unknown_version_fields_and_authority():
    valid = canonical({"version": 1, "operation": "add_raw", "record_id": "r",
                       "tenant_id": "t", "source_base64": "eA=="})
    assert decode_operation(valid).record_id == "r"
    for bad in (
        valid.replace('"version":1', '"version":2'),
        valid.replace('"version":1', '"version":true'),
        valid.replace('"version":1', '"version":1.0'),
        valid.replace('"operation":"add_raw"', '"operation":"certify"'),
        valid[:-1] + ',"authority":true}',
        valid.replace('"source_base64":"eA=="', '"source_base64":"!"'),
    ):
        with pytest.raises(EvidenceDenied):
            decode_operation(bad)


def test_operation_json_requires_canonical_single_keys():
    with pytest.raises(EvidenceDenied):
        decode_operation('{"version":1,"version":1}')


def test_domain_bind_operation_is_distinct_and_closed():
    operation = _BindDomainCase(
        version=4,
        operation="bind_synthetic_domain_case",
        record_id="r",
        tenant_id="t",
        record_version=3,
        domain_source_format=1,
        source_sha256="a" * 64,
        domain="sports",
        imported_at=datetime(2026, 12, 1, tzinfo=UTC),
    )
    valid = canonical(operation.model_dump(mode="json"))
    assert decode_operation(valid) == operation
    for bad in (
        valid.replace('"version":4', '"version":2'),
        valid.replace('"version":4', '"version":true'),
        valid.replace('"record_version":3', '"record_version":3.0'),
        valid.replace('"domain_source_format":1', '"domain_source_format":true'),
        valid.replace('"domain":"sports"', '"domain":"unknown"'),
        valid.replace('"imported_at":"2026-12-01T00:00:00Z"',
                      '"imported_at":"2026-11-30T16:00:00-08:00"'),
        valid[:-1] + ',"observation_id":"forbidden"}',
        valid[:-1] + ',"version":4}',
    ):
        with pytest.raises(EvidenceDenied):
            decode_operation(bad)


def test_expiry_operation_requires_exact_version_fields_and_canonical_times():
    operation = _Expire(
        version=3,
        operation="expire",
        record_id="r",
        tenant_id="t",
        expected_version=2,
        expires_at=datetime(2026, 12, 1, tzinfo=UTC),
        decided_at=datetime(2026, 12, 2, tzinfo=UTC),
    )
    valid = canonical(operation.model_dump(mode="json"))
    assert decode_operation(valid) == operation
    for bad in (
        valid.replace('"version":3', '"version":2'),
        valid.replace('"version":3', '"version":true'),
        valid.replace('"version":3', '"version":3.0'),
        valid.replace('"expected_version":2', '"expected_version":true'),
        valid.replace('"expected_version":2', '"expected_version":0'),
        valid[:-1] + ',"trusted":true}',
        valid[:-1] + ',"version":3}',
        valid.replace('"expires_at":"2026-12-01T00:00:00Z"',
                      '"expires_at":"2026-12-01T00:00:00"'),
    ):
        with pytest.raises(EvidenceDenied):
            decode_operation(bad)


def test_expiry_api_denies_missing_clock_wrong_authority_and_predue_before_io():
    class NoDatabase:
        def connect(self):
            pytest.fail("denied expiry reached database")

    authority = EvidenceAuthority()
    store = PostgresEvidenceLedger.__new__(PostgresEvidenceLedger)
    store._PostgresEvidenceLedger__authority = authority
    store.config = NoDatabase()
    expiry = datetime(2026, 12, 1, tzinfo=UTC)
    store._PostgresEvidenceLedger__clock = None
    with pytest.raises(EvidenceDenied, match="clock"):
        store.expire("r", "t", expiry, authority=authority)
    store._PostgresEvidenceLedger__clock = lambda: expiry
    with pytest.raises(EvidenceDenied):
        store.expire("r", "t", expiry, authority=EvidenceAuthority())
    with pytest.raises(EvidenceDenied, match="not due"):
        store.expire("r", "t", expiry + timedelta(microseconds=1), authority=authority)
    store._PostgresEvidenceLedger__clock = lambda: datetime(2026, 12, 1)
    with pytest.raises(EvidenceDenied, match="unavailable"):
        store.expire("r", "t", expiry, authority=authority)


def test_wrong_authority_is_rejected_before_connection():
    class NoDatabase:
        def connect(self):
            pytest.fail("denied write reached database")

    # Constructor DDL is independently integrated; exercise pre-I/O capability boundary.
    store = PostgresEvidenceLedger.__new__(PostgresEvidenceLedger)
    store._PostgresEvidenceLedger__authority = EvidenceAuthority()
    store.config = NoDatabase()
    with pytest.raises(EvidenceDenied):
        store.add_raw("r", "t", b"source", authority=EvidenceAuthority())


def test_constructor_requires_opaque_authority_before_database():
    with pytest.raises(EvidenceDenied):
        PostgresEvidenceLedger(Path("not-a-config"), schema="genesis_test", authority=object())


def test_invalid_lab_scope_stays_distinct_from_evidence_denial():
    class RejectedScope:
        def connect(self):
            raise PostgresScopeError("invalid owned PostgreSQL laboratory scope")

    authority = EvidenceAuthority()
    store = PostgresEvidenceLedger.__new__(PostgresEvidenceLedger)
    store._PostgresEvidenceLedger__authority = authority
    store.config = RejectedScope()
    with pytest.raises(PostgresScopeError):
        store.get("r", "t")
    with pytest.raises(PostgresScopeError):
        store.add_raw("r", "t", b"source", authority=authority)


def test_oversized_span_collection_rejected_before_database():
    class NoDatabase:
        def connect(self):
            pytest.fail("oversized spans reached database")

    authority = EvidenceAuthority()
    store = PostgresEvidenceLedger.__new__(PostgresEvidenceLedger)
    store._PostgresEvidenceLedger__authority = authority
    store.config = NoDatabase()
    span = SourceSpan(source_sha256="a" * 64, start=0, end=1024 * 1024,
                      quote="x" * (1024 * 1024))
    with pytest.raises(EvidenceDenied):
        store.transition("r", "t", EvidenceState.SOURCE_REPORTED, authority=authority,
                         supporting_spans=(span, span, span))
