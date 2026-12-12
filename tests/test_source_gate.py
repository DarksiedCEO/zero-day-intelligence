"""Source relationships and canonical protocol identities, without PostgreSQL."""

import hashlib
import traceback
from datetime import UTC, datetime, timedelta, tzinfo

import pytest
from pydantic import ValidationError

from zero_day.evidence import ObservationBinding
from zero_day.ledger import canonical
from zero_day.source_gate import EvidenceScope, ObservationRef, SourceManifest


class _HostileTimezone(tzinfo):
    def utcoffset(self, value: datetime | None) -> timedelta | None:
        raise RuntimeError("SENSITIVE_CLOCK_MARKER")

    def dst(self, value: datetime | None) -> timedelta | None:
        return None

    def tzname(self, value: datetime | None) -> str | None:
        return None


@pytest.mark.parametrize("fault", ["callback", "timezone"])
def test_gate_clock_denial_hides_caller_exception(fault: str) -> None:
    from zero_day.source_gate import SourceGate, SourceGateDenied

    gate = object.__new__(SourceGate)

    def callback() -> datetime:
        raise RuntimeError("SENSITIVE_CLOCK_MARKER")

    gate._clock = (
        callback if fault == "callback"
        else lambda: datetime(2026, 11, 29, tzinfo=_HostileTimezone())
    )
    with pytest.raises(SourceGateDenied) as captured:
        gate._now()
    assert str(captured.value) == "trusted gate clock unavailable or unrepresentable"
    assert captured.value.__cause__ is None
    assert "SENSITIVE_CLOCK_MARKER" not in "".join(traceback.format_exception(captured.value))


def binding(**changes):
    return ObservationBinding.model_validate(
        dict(
            binding_format=1,
            tenant_id="t",
            record_id="s",
            record_version=3,
            source_format=1,
            source_sha256="a" * 64,
            observation_id="o",
            observation_sha256="b" * 64,
            imported_at=datetime(2026, 11, 29, tzinfo=UTC),
        )
        | changes
    )


def test_purpose_separated_scope_and_manifest():
    scope = EvidenceScope(lab_id="lab", database="genesis_lab_one", schema_name="genesis_one")
    other = EvidenceScope(lab_id="other", database="genesis_lab_one", schema_name="genesis_one")
    ref = ObservationRef.from_binding(scope, binding())
    raw = {
        "domain": "zero-day.observation-binding-ref.v2",
        "scope": scope.model_dump(mode="json"),
        "binding": binding().model_dump(mode="json"),
    }
    assert ref.binding_sha256 == hashlib.sha256(canonical(raw).encode()).hexdigest()
    assert ref != ObservationRef.from_binding(other, binding())
    assert ref != ObservationRef.from_binding(
        scope, binding(imported_at=datetime(2026, 11, 30, tzinfo=UTC))
    )
    manifest = SourceManifest(refs=(ref,))
    assert manifest.sha256() != ref.binding_sha256
    assert (
        manifest.sha256() == SourceManifest.model_validate_json(manifest.model_dump_json()).sha256()
    )


def test_manifest_requires_distinct_ordered_scoped_refs():
    scope = EvidenceScope(lab_id="lab", database="genesis_lab_one", schema_name="genesis_one")
    ref = ObservationRef.from_binding(scope, binding())
    second = ObservationRef.from_binding(scope, binding(record_id="s2", observation_id="z"))
    assert len(SourceManifest(refs=(ref, second)).refs) == 2
    for refs in [
        (),
        (ref, ref),
        (second, ref),
        (ref, second.model_copy(update={"record_id": "s"})),
        (ref, second.model_copy(update={"tenant_id": "other"})),
        (ref,) * 65,
    ]:
        with pytest.raises(ValidationError):
            SourceManifest(refs=refs)


@pytest.mark.parametrize("bad", [True, 2.0, "2", 1])
def test_manifest_exact_version(bad):
    scope = EvidenceScope(lab_id="lab", database="genesis_lab_one", schema_name="genesis_one")
    ref = ObservationRef.from_binding(scope, binding())
    with pytest.raises(ValidationError):
        SourceManifest(format_version=bad, refs=(ref,))


@pytest.mark.parametrize("bad", [True, 3.0, "3", 2])
def test_record_version_is_an_exact_integer(bad):
    scope = EvidenceScope(lab_id="lab", database="genesis_lab_one", schema_name="genesis_one")
    fields = ObservationRef.from_binding(scope, binding()).model_dump()
    with pytest.raises(ValidationError):
        ObservationRef.model_validate(fields | {"record_version": bad})


def test_unchecked_copies_revalidated_and_identifier_collisions_deny():
    scope = EvidenceScope(lab_id="lab", database="genesis_lab_one", schema_name="genesis_one")
    a = ObservationRef.from_binding(scope, binding())
    b = ObservationRef.from_binding(scope, binding(record_id="s2", observation_id="oz"))
    m = SourceManifest(refs=(a, b))
    for forged in (
        m.model_copy(update={"extra": "ignored?"}),
        m.model_copy(
            update={
                "refs": (
                    a,
                    b.model_copy(
                        update={
                            "scope": EvidenceScope(
                                lab_id="x", database="genesis_lab_one", schema_name="genesis_two"
                            )
                        }
                    ),
                )
            }
        ),
        m.model_copy(
            update={
                "refs": (
                    a,
                    b.model_copy(update={"observation_id": "o"}),
                )
            }
        ),
        m.model_copy(
            update={
                "refs": (
                    a,
                    b.model_copy(update={"record_version": 3.0}),
                )
            }
        ),
    ):
        with pytest.raises(ValidationError):
            SourceManifest.model_validate(forged)


def test_owner_time_microseconds_and_signed_zero_change_binding_hash():
    from datetime import timedelta

    scope = EvidenceScope(lab_id="lab", database="genesis_lab_one", schema_name="genesis_one")
    original = binding()
    ref = ObservationRef.from_binding(scope, original)
    later = original.model_copy(
        update={"imported_at": original.imported_at + timedelta(microseconds=1)}
    )
    assert ref.binding_sha256 != ObservationRef.from_binding(scope, later).binding_sha256
    from zero_day.contracts import Observation
    from zero_day.evidence import observation_digest

    value = Observation(
        observation_id="o",
        source_sha256=original.source_sha256,
        observed_at=original.imported_at,
        statement="zero",
        value=0.0,
        baseline_probability=0.5,
    )
    pos = binding(observation_sha256=observation_digest(value))
    neg = binding(observation_sha256=observation_digest(value.model_copy(update={"value": -0.0})))
    assert (
        ObservationRef.from_binding(scope, pos).binding_sha256
        != ObservationRef.from_binding(scope, neg).binding_sha256
    )


def test_requests_for_sibling_databases_have_distinct_scope_and_hashes():
    a = EvidenceScope(lab_id="lab", schema_name="genesis_one", database="genesis_lab_one")
    b = EvidenceScope(lab_id="lab", schema_name="genesis_one", database="genesis_lab_two")
    ar, br = (ObservationRef.from_binding(scope, binding()) for scope in (a, b))
    assert ar.format_version == br.format_version == 2
    assert ar.binding_sha256 != br.binding_sha256
    assert SourceManifest(refs=(ar,)).sha256() != SourceManifest(refs=(br,)).sha256()


def test_explicit_old_ref_manifest_receipt_and_missing_database_are_denied():
    from zero_day.source_gate import GuardedForecastReceipt

    scope = EvidenceScope(lab_id="lab", database="genesis_lab_one", schema_name="genesis_one")
    ref = ObservationRef.from_binding(scope, binding())
    manifest = SourceManifest(refs=(ref,))
    receipt = GuardedForecastReceipt(
        tenant_id="t",
        mission_id="m",
        scope=scope,
        manifest=manifest,
        manifest_sha256=manifest.sha256(),
        forecast_sha256="0" * 64,
        evidence_head_seq=4,
        evidence_head_sha256="a" * 64,
        admitted_at=binding().imported_at,
    )
    for value in (ref, manifest, receipt):
        assert value.format_version == 2
        with pytest.raises(ValidationError):
            type(value).model_validate(value.model_dump() | {"format_version": 1})
    old_ref = ref.model_dump()
    del old_ref["scope"]["database"]
    with pytest.raises(ValidationError):
        ObservationRef.model_validate(old_ref)
    assert (
        manifest.sha256()
        == hashlib.sha256(
            canonical(
                {
                    "domain": "zero-day.observation-manifest.v2",
                    "manifest": manifest.model_dump(mode="json"),
                }
            ).encode()
        ).hexdigest()
    )


def test_final_owner_lookup_refuses_occupied_identity_when_fresh_required(monkeypatch):
    from zero_day.forecast_book import (
        CandidateForecast,
        CaseProbability,
        ForecastBookConflict,
        FrozenForecastBundle,
        SubmissionAuthority,
        forecast_digest,
    )
    from zero_day.postgres_forecast_book import PostgresForecastBook

    book = object.__new__(PostgresForecastBook)
    auth = SubmissionAuthority()
    monkeypatch.setattr(book, "_PostgresForecastBook__submission", auth, raising=False)
    now = datetime(2026, 11, 29, tzinfo=UTC)
    sample = (CaseProbability(case_id="case", probability=0.5),)
    frozen = FrozenForecastBundle(
        tenant_id="t",
        mission_id="m",
        forecast_at=now,
        cutoff=now,
        baseline_name="public",
        baseline=sample,
        candidates=(CandidateForecast(candidate_id="h", predictions=sample),),
        dataset_sha256="f" * 64,
    )
    monkeypatch.setattr(
        book, "_load", lambda *a, **kw: (frozen, forecast_digest(frozen), None, None)
    )
    with pytest.raises(ForecastBookConflict):
        book._submit(frozen, authority=auth, now=now, connection=object(), require_fresh=True)
    assert book._submit(frozen, authority=auth, now=now, connection=object()) == forecast_digest(
        frozen
    )
