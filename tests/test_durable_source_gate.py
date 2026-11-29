from datetime import UTC, datetime

import pytest

from zero_day.durable_source_gate import (
    MAX_RECEIPT_BYTES,
    DurableSourceGate,
    _decode,
    _encode,
)
from zero_day.source_gate import (
    EvidenceScope,
    GuardedForecastReceipt,
    ObservationRef,
    SourceGateDenied,
    SourceManifest,
)


def receipt(n=1):
    scope = EvidenceScope(lab_id="L" * 64, database="d" * 63, schema_name="genesis_" + "s" * 55)
    refs = tuple(
        ObservationRef(
            scope=scope,
            tenant_id="t" * 64,
            record_id=f"{i:064d}",
            observation_id=f"{i:064d}",
            record_version=3,
            source_sha256="a" * 64,
            observation_sha256="b" * 64,
            binding_sha256="c" * 64,
        )
        for i in range(n)
    )
    manifest = SourceManifest(refs=refs)
    return GuardedForecastReceipt(
        scope=scope,
        tenant_id=refs[0].tenant_id,
        mission_id="m" * 64,
        manifest=manifest,
        manifest_sha256=manifest.sha256(),
        forecast_sha256="d" * 64,
        evidence_head_seq=1024,
        evidence_head_sha256="e" * 64,
        admitted_at=datetime(2026, 11, 29, 12, 0, 0, 987654, tzinfo=UTC),
    )


def test_largest_receipt_round_trips_under_cap():
    value = receipt(64)
    encoded, digest = _encode(value)
    assert 0 < len(encoded.encode()) < MAX_RECEIPT_BYTES
    assert _decode(1, encoded, digest, value.scope, value.tenant_id, value.mission_id) == value


@pytest.mark.parametrize(
    "change",
    [
        "bool",
        "float",
        "space",
        "missing",
        "duplicate",
        "depth",
        "hash",
        "scope",
        "tenant",
        "mission",
        "future-sequence",
    ],
)
def test_strict_stored_shape_and_scope(change):
    value = receipt()
    encoded, digest = _encode(value)
    version = {"bool": True, "float": 1.0}.get(change, 1)
    scope, tenant, mission = value.scope, value.tenant_id, value.mission_id
    if change == "space":
        encoded += " "
    if change == "missing":
        encoded = encoded.replace('"format_version":2,', "", 1)
    if change == "duplicate":
        encoded = encoded.replace(
            '"format_version":2,', '"format_version":2,"format_version":2,', 1
        )
    if change == "depth":
        encoded = "[" * 30000 + "]" * 30000
    if change == "hash":
        digest = "0" * 64
    if change == "scope":
        scope = scope.model_copy(update={"database": "other"})
    if change == "tenant":
        tenant = "other"
    if change == "mission":
        mission = "other"
    if change == "future-sequence":
        value = value.model_copy(update={"evidence_head_seq": 1025})
        encoded, digest = _encode(value)
    with pytest.raises(SourceGateDenied):
        _decode(version, encoded, digest, scope, tenant, mission)


def test_invalid_owner_before_installer_or_clock():
    with pytest.raises(SourceGateDenied):
        DurableSourceGate(
            object(),
            object(),
            evidence_authority=object(),
            submission_authority=object(),
            clock=lambda: pytest.fail("clock touched"),
        )


@pytest.mark.parametrize("fault", ["rows", "version", "receipt_size", "digest_size", "tenant_size"])
def test_inventory_rejects_metadata_before_body_fetch(monkeypatch, fault):
    from types import SimpleNamespace

    from psycopg import sql

    import zero_day.durable_source_gate as durable

    gate = object.__new__(DurableSourceGate)
    gate._table = sql.Identifier("genesis_lab", "source_admissions_v1")
    monkeypatch.setattr(durable, "MAX_ADMISSIONS", 1)
    monkeypatch.setattr(durable, "MAX_TENANT_BYTES", MAX_RECEIPT_BYTES - 1)
    rows = {
        "rows": [("m", 1, 1, 64), ("n", 1, 1, 64)],
        "version": [("m", True, 1, 64)],
        "receipt_size": [("m", 1, MAX_RECEIPT_BYTES + 1, 64)],
        "digest_size": [("m", 1, 1, 65)],
        "tenant_size": [("m", 1, MAX_RECEIPT_BYTES, 64)],
    }[fault]
    queries = []

    def execute(query, args):
        queries.append(query)
        assert len(queries) == 1, "payload fetched after rejected admission metadata"
        return SimpleNamespace(fetchall=lambda: rows)

    with pytest.raises(SourceGateDenied):
        gate._rows(SimpleNamespace(execute=execute), "t")


def test_digest_commits_to_all_receipt_fields_and_purpose():
    import hashlib

    from zero_day.ledger import canonical

    value = receipt()
    _, digest = _encode(value)
    fields = value.model_dump(mode="json")
    assert (
        digest
        == hashlib.sha256(
            canonical(
                {
                    "domain": "zero-day.durable-source-admission.v1",
                    "format_version": 1,
                    "receipt": fields,
                }
            ).encode()
        ).hexdigest()
    )
    assert _encode(value.model_copy(update={"evidence_head_sha256": "f" * 64}))[1] != digest


@pytest.mark.parametrize("method", ["historical", "verify_current"])
def test_read_requires_retained_authority_before_io(method):
    from types import SimpleNamespace

    from zero_day.evidence import EvidenceDenied

    gate = object.__new__(DurableSourceGate)

    def denied():
        raise EvidenceDenied("missing authority")

    gate._gate = SimpleNamespace(_authorize=denied)
    with pytest.raises(EvidenceDenied):
        getattr(gate, method)("t", "m")


def durable_decision(n=1):
    from zero_day.durable_source_gate import DurableAdmission
    from zero_day.forecast_book import (
        CandidateForecast,
        CaseProbability,
        FrozenForecastBundle,
        forecast_digest,
    )

    r = receipt(n).model_copy(update={"evidence_head_seq": 4 * n})
    sample = (CaseProbability(case_id="o", probability=0.5),)
    frozen = FrozenForecastBundle(
        tenant_id=r.tenant_id,
        mission_id=r.mission_id,
        forecast_at=r.admitted_at,
        cutoff=r.admitted_at,
        dataset_sha256=r.manifest_sha256,
        baseline_name="half",
        baseline=sample,
        candidates=(CandidateForecast(candidate_id="h", predictions=sample),),
    )
    r = r.model_copy(update={"forecast_sha256": forecast_digest(frozen)})
    decision = DurableAdmission(forecast=frozen, receipt=r, admission_sha256=_encode(r)[1])
    return decision


def test_exported_durable_envelope_checks_the_forecast_and_original_decision():
    from pydantic import ValidationError

    from zero_day.durable_source_gate import DurableAdmission

    decision = durable_decision()
    frozen, r = decision.forecast, decision.receipt
    assert DurableAdmission.model_validate_json(decision.model_dump_json()) == decision
    for changes in (
        {"format_version": True},
        {"format_version": 1.0},
        {"admission_sha256": "0" * 64},
        {"forecast": frozen.model_copy(update={"mission_id": "other"})},
        {"receipt": r.model_copy(update={"evidence_head_seq": 1})},
    ):
        with pytest.raises(ValidationError):
            DurableAdmission.model_validate(decision.model_dump() | changes)


@pytest.mark.parametrize("fault", ["earlier", "same-sequence-different-hash"])
def test_current_envelope_rejects_a_head_inconsistent_with_its_original_anchor(fault):
    import json

    from pydantic import ValidationError

    from zero_day.durable_source_gate import CurrentAdmission

    pair = durable_decision()
    original = pair.receipt
    fields = {
        "admission": pair.model_dump(mode="json"),
        "current_head_seq": original.evidence_head_seq - (fault == "earlier"),
        "current_head_sha256": (
            original.evidence_head_sha256 if fault == "earlier" else "0" * 64
        ),
    }
    with pytest.raises(ValidationError):
        CurrentAdmission.model_validate_json(json.dumps(fields))


@pytest.mark.parametrize("advance", [0, 1])
def test_current_envelope_allows_original_or_later_head(advance):
    from zero_day.durable_source_gate import CurrentAdmission

    pair = durable_decision()
    value = CurrentAdmission(
        admission=pair,
        current_head_seq=pair.receipt.evidence_head_seq + advance,
        current_head_sha256="0" * 64 if advance else pair.receipt.evidence_head_sha256,
    )
    assert CurrentAdmission.model_validate_json(value.model_dump_json()) == value


@pytest.mark.parametrize("refs", [1, 64])
def test_durable_envelope_denies_impossible_bound_source_event_count(refs):
    from pydantic import ValidationError

    from zero_day.durable_source_gate import DurableAdmission

    pair = durable_decision(refs)
    changed = pair.receipt.model_copy(update={"evidence_head_seq": 4 * refs - 1})
    with pytest.raises(ValidationError):
        DurableAdmission.model_validate(
            pair.model_dump() | {"receipt": changed, "admission_sha256": _encode(changed)[1]}
        )


@pytest.mark.parametrize("refs", [1, 64])
def test_durable_envelope_allows_minimum_bound_source_event_count(refs):
    from zero_day.durable_source_gate import DurableAdmission

    pair = durable_decision(refs)
    assert DurableAdmission.model_validate_json(pair.model_dump_json()) == pair


@pytest.mark.parametrize("capacity", ["full_count", "full_bytes", "one_byte_short"])
def test_submit_reserves_exact_receipt_before_body_fetch_or_forecast_write(monkeypatch, capacity):
    from contextlib import nullcontext
    from types import SimpleNamespace

    from psycopg import sql

    import zero_day.durable_source_gate as durable
    from zero_day.forecast_book import (
        CandidateForecast,
        CaseProbability,
        FrozenForecastBundle,
        forecast_digest,
    )
    from zero_day.source_gate import SourceGate

    r = receipt()
    sample = (CaseProbability(case_id="one", probability=0.5),)
    frozen = FrozenForecastBundle(
        tenant_id=r.tenant_id,
        mission_id=r.mission_id,
        forecast_at=r.admitted_at,
        cutoff=r.admitted_at,
        baseline_name="half",
        baseline=sample,
        candidates=(CandidateForecast(candidate_id="h", predictions=sample),),
        dataset_sha256=r.manifest_sha256,
    )
    intended = r.model_copy(update={"forecast_sha256": forecast_digest(frozen)})
    wire_size = len(_encode(intended)[0].encode())
    existing_size = 4096
    monkeypatch.setattr(durable, "MAX_ADMISSIONS", 1 if capacity == "full_count" else 10)
    byte_cap = {
        "full_count": existing_size + wire_size,
        "full_bytes": existing_size,
        "one_byte_short": existing_size + wire_size - 1,
    }[capacity]
    monkeypatch.setattr(durable, "MAX_TENANT_BYTES", byte_cap)

    queries, clock_calls, locks = [], [], []

    def execute(query, args):
        assert "octet_length(receipt)" in query.as_string(), "receipt bodies or DML reached"
        queries.append(query)
        return SimpleNamespace(fetchall=lambda: [("other", 1, existing_size, 64)])

    db = SimpleNamespace(execute=execute)
    synthetic_owner = object()
    gate = object.__new__(DurableSourceGate)
    gate._table = sql.Identifier(r.scope.schema_name, "source_admissions_v1")
    gate._evidence = SimpleNamespace(
        config=SimpleNamespace(connect=lambda: nullcontext(db)),
        _load=lambda *args: (synthetic_owner, r.evidence_head_seq, r.evidence_head_sha256, 100),
    )
    gate._gate = object.__new__(SourceGate)
    gate._gate._scope = r.scope
    gate._gate._submission = object()
    gate._book = gate._gate._book = SimpleNamespace(
        _submit=lambda *a, **kw: pytest.fail("forecast write reached on exhausted capacity")
    )
    gate._gate._request = lambda bundle, manifest: (bundle, manifest)
    gate._gate._check_fresh = lambda *args: locks.append("both")

    def clock():
        assert locks == ["both"]
        clock_calls.append(1)
        return r.admitted_at

    gate._gate._clock = clock
    with pytest.raises(SourceGateDenied, match="capacity"):
        gate.submit(frozen, r.manifest)
    assert len(queries) == 1
    assert clock_calls == [1]


@pytest.mark.parametrize("reserve", [0, 1])
def test_full_read_and_exact_fit_reservation_allow_bounded_body(monkeypatch, reserve):
    from types import SimpleNamespace

    from psycopg import sql

    import zero_day.durable_source_gate as durable

    r = receipt()
    encoded, digest = _encode(r)
    size = len(encoded.encode())
    monkeypatch.setattr(durable, "MAX_ADMISSIONS", 1 + reserve)
    monkeypatch.setattr(durable, "MAX_TENANT_BYTES", size + reserve)
    gate = object.__new__(DurableSourceGate)
    gate._gate = SimpleNamespace(scope=r.scope)
    gate._table = sql.Identifier(r.scope.schema_name, "source_admissions_v1")
    responses = iter(([(r.mission_id, 1, size, 64)], [(r.mission_id, 1, encoded, digest)]))

    def execute(*args):
        return SimpleNamespace(fetchall=lambda: next(responses))

    rows, prior_size = gate._rows(
        SimpleNamespace(execute=execute), r.tenant_id, reserve_bytes=reserve
    )
    assert rows == {r.mission_id: (digest, r)}
    assert prior_size == size
    assert next(responses, None) is None
