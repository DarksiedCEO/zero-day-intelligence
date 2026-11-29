"""Public synthetic Observation binding protocol controls, without storage."""

import hashlib
from datetime import UTC, datetime

import pytest

from zero_day.contracts import EvidenceState
from zero_day.evidence import EvidenceAuthority, EvidenceDenied, EvidenceLedger, SourceSpan
from zero_day.ledger import canonical
from zero_day.postgres_evidence import decode_operation

SOURCE = (
    b'{"format_version":1,"synthetic":true,"statement":"hello",'
    b'"value":0.5,"baseline_probability":1}'
)
SHA = hashlib.sha256(SOURCE).hexdigest()
NOW = datetime(2026, 11, 29, tzinfo=UTC)


def operation(**changes):
    return (
        dict(
            version=2,
            operation="bind_synthetic_observation",
            record_id="r",
            tenant_id="t",
            source_sha256=SHA,
            source_format=1,
            record_version=3,
            observation_id="o",
            imported_at="2026-11-29T00:00:00Z",
        )
        | changes
    )


def test_v2_canonical_operation_round_trip_and_old_wire():
    assert decode_operation(canonical(operation())).operation == "bind_synthetic_observation"
    old = (
        '{"operation":"add_raw","record_id":"r","source_base64":"eA==","tenant_id":"t","version":1}'
    )
    assert canonical(decode_operation(old).model_dump(mode="json")) == old


@pytest.mark.parametrize(
    "changes",
    [
        {"version": True},
        {"version": 1},
        {"version": 2.0},
        {"source_format": True},
        {"record_version": 3.0},
        {"record_version": 4},
        {"imported_at": "yesterday"},
        {"imported_at": "2026-11-29T00:01:00+00:01"},
        {"observation_sha256": "a" * 64},
    ],
)
def test_invalid_binding_operations(changes):
    with pytest.raises(EvidenceDenied):
        decode_operation(canonical(operation(**changes)))


def test_owner_derives_source_observation_and_preserves_history():
    auth = EvidenceAuthority()
    ledger = EvidenceLedger(auth)
    ledger.add_raw("r", "t", SOURCE, authority=auth)
    ledger.transition("r", "t", EvidenceState.PROVENANCE_RESOLVED, authority=auth)
    span = SourceSpan(source_sha256=SHA, start=0, end=len(SOURCE), quote=SOURCE.decode())
    ledger.transition(
        "r", "t", EvidenceState.SOURCE_REPORTED, supporting_spans=(span,), authority=auth
    )
    binding = ledger._bind_synthetic_observation("r", "t", SHA, "o", NOW, authority=auth)
    receipt = ledger.historical_binding("r", "t", authority=auth)
    assert receipt.observation.statement == "hello" and receipt.imported_at == NOW
    assert binding.observation_sha256 == (
        "0d7f1dbc8b30c8f8e9023b25a5e4eea67f7bbc492ad21f39e0564ab17cd8fb9b"
    )
    assert (
        binding.observation_sha256
        == hashlib.sha256(
            canonical(receipt.observation.model_dump(mode="json")).encode()
        ).hexdigest()
    )
    assert ledger.get("r", "t").version == 3
    assert ledger.verify_current_binding("t", receipt, authority=auth) == receipt
    altered = receipt.model_copy(
        update={"observation": receipt.observation.model_copy(update={"value": 0.25})}
    )
    with pytest.raises(EvidenceDenied):
        ledger.verify_current_binding("t", altered, authority=auth)
    with pytest.raises(EvidenceDenied):
        ledger._bind_synthetic_observation("r", "t", SHA, "o", NOW, authority=auth)
    ledger.retract("r", "t", authority=auth)
    assert ledger.historical_binding("r", "t", authority=auth) == receipt
    with pytest.raises(EvidenceDenied):
        ledger.verify_current_binding("t", receipt, authority=auth)


def test_bound_adapter_checks_actual_ack_before_issuing_receipt():
    from zero_day.evidence import BoundObservationReceipt, observation_digest
    from zero_day.postgres_evidence import PostgresEvidenceLedger
    from zero_day.source_import import SourceImporter, SourceImportFailed, parse_source

    auth = EvidenceAuthority()

    class AdapterDouble(PostgresEvidenceLedger):
        def __init__(self):
            self.replies = 0

        def validate_authority(self, supplied):
            if supplied is not auth:
                raise EvidenceDenied("wrong authority")

        def _import_bound_source(self, record_id, tenant_id, raw, span, obs_id, at, *, authority):
            self.replies += 1
            observation = parse_source(raw, SHA).observation(obs_id, SHA, at)
            return BoundObservationReceipt(
                importer_format=2,
                binding_format=1,
                source_format=1,
                observation_id=obs_id,
                qualification="UNQUALIFIED_LABORATORY",
                record_id=record_id,
                tenant_id=tenant_id,
                record_version=3,
                imported_at=at,
                observation=observation,
                span=span,
                source_sha256=SHA,
                observation_sha256=(
                    observation_digest(observation) if self.replies == 1 else "0" * 64
                ),
            )

    importer = SourceImporter(AdapterDouble(), clock=lambda: NOW)
    receipt = importer.import_bound_bytes("r", "t", "o", SOURCE, SHA, authority=auth)
    assert receipt.importer_format == 2 and receipt.binding_format == 1
    with pytest.raises(SourceImportFailed):
        importer.import_bound_bytes("x", "t", "o", SOURCE, SHA, authority=auth)


@pytest.mark.parametrize("raw", [b"{}", b"[]", b'{"statement":0}', b" " * 65537])
def test_invalid_bound_bytes_deny_before_clock_or_storage(raw):
    from zero_day.postgres_evidence import PostgresEvidenceLedger
    from zero_day.source_import import SourceImportDenied, SourceImporter

    auth = EvidenceAuthority()

    class UnopenedOwner(PostgresEvidenceLedger):
        def __init__(self):
            pass

        def validate_authority(self, supplied):
            assert supplied is auth

    def forbidden():
        pytest.fail("invalid input reached trusted clock")

    with pytest.raises(SourceImportDenied):
        SourceImporter(UnopenedOwner(), clock=forbidden).import_bound_bytes(
            "r", "t", "o", raw, hashlib.sha256(raw).hexdigest(), authority=auth
        )


@pytest.mark.parametrize("version", [True, 1.0])
def test_binding_result_format_is_exact_integer(version):
    from pydantic import ValidationError

    from zero_day.evidence import ObservationBinding

    values = operation()
    del values["operation"], values["version"]
    values.update(imported_at=NOW, observation_sha256="a" * 64, binding_format=version)
    with pytest.raises(ValidationError):
        ObservationBinding.model_validate(values)


@pytest.mark.parametrize("fault", ["imported_at", "observed_at", "binding_format"])
def test_bound_adapter_revalidates_actual_ack_python_types(fault):
    from zero_day.postgres_evidence import PostgresEvidenceLedger
    from zero_day.source_import import SourceImporter, SourceImportFailed

    auth = EvidenceAuthority()
    memory = EvidenceLedger(auth)

    class FaultyAck(PostgresEvidenceLedger):
        def __init__(self):
            pass

        def validate_authority(self, supplied):
            memory.validate_authority(supplied)

        def _import_bound_source(self, rid, tenant, raw, span, oid, at, *, authority):
            memory.add_raw(rid, tenant, raw, authority=authority)
            memory.transition(rid, tenant, EvidenceState.PROVENANCE_RESOLVED, authority=authority)
            memory.transition(
                rid, tenant, EvidenceState.SOURCE_REPORTED,
                supporting_spans=(span,), authority=authority,
            )
            memory._bind_synthetic_observation(rid, tenant, SHA, oid, at, authority=authority)
            good = memory.historical_binding(rid, tenant, authority=authority)
            if fault == "observed_at":
                return good.model_copy(update={
                    "observation": good.observation.model_copy(update={
                        "observed_at": "2026-11-29T00:00:00Z",
                    }),
                })
            value = "2026-11-29T00:00:00Z" if fault == "imported_at" else True
            return good.model_copy(update={fault: value})

    with pytest.raises(SourceImportFailed):
        SourceImporter(FaultyAck(), clock=lambda: NOW).import_bound_bytes(
            "r", "t", "o", SOURCE, SHA, authority=auth,
        )
    retained = memory.historical_binding("r", "t", authority=auth)
    assert memory.verify_current_binding("t", retained, authority=auth) == retained


def test_binding_denies_valid_partial_source_span():
    auth = EvidenceAuthority()
    ledger = EvidenceLedger(auth)
    ledger.add_raw("r", "t", SOURCE, authority=auth)
    ledger.transition("r", "t", EvidenceState.PROVENANCE_RESOLVED, authority=auth)
    start = SOURCE.index(b"hello")
    partial = SourceSpan(source_sha256=SHA, start=start, end=start + 5, quote="hello")
    ledger.transition(
        "r", "t", EvidenceState.SOURCE_REPORTED, supporting_spans=(partial,), authority=auth,
    )
    with pytest.raises(EvidenceDenied, match="complete source span"):
        ledger._bind_synthetic_observation("r", "t", SHA, "o", NOW, authority=auth)
    assert ledger.get("r", "t").version == 3
    with pytest.raises(EvidenceDenied):
        ledger.historical_binding("r", "t", authority=auth)
