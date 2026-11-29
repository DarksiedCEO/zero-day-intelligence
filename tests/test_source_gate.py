"""Source relationships and canonical protocol identities, without PostgreSQL."""

import hashlib
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from zero_day.evidence import ObservationBinding
from zero_day.ledger import canonical
from zero_day.source_gate import EvidenceScope, ObservationRef, SourceManifest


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
    scope = EvidenceScope(lab_id="lab", schema_name="genesis_one")
    other = EvidenceScope(lab_id="other", schema_name="genesis_one")
    ref = ObservationRef.from_binding(scope, binding())
    raw = {
        "domain": "zero-day.observation-binding-ref.v1",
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
    scope = EvidenceScope(lab_id="lab", schema_name="genesis_one")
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


@pytest.mark.parametrize("bad", [True, 1.0, "1", 2])
def test_manifest_exact_version(bad):
    scope = EvidenceScope(lab_id="lab", schema_name="genesis_one")
    ref = ObservationRef.from_binding(scope, binding())
    with pytest.raises(ValidationError):
        SourceManifest(format_version=bad, refs=(ref,))


@pytest.mark.parametrize("bad", [True, 3.0, "3", 2])
def test_record_version_is_an_exact_integer(bad):
    scope = EvidenceScope(lab_id="lab", schema_name="genesis_one")
    fields = ObservationRef.from_binding(scope, binding()).model_dump()
    with pytest.raises(ValidationError):
        ObservationRef.model_validate(fields | {"record_version": bad})


def test_unchecked_copies_revalidated_and_identifier_collisions_deny():
    scope = EvidenceScope(lab_id="lab", schema_name="genesis_one")
    a = ObservationRef.from_binding(scope, binding())
    b = ObservationRef.from_binding(scope, binding(record_id="s2", observation_id="oz"))
    m = SourceManifest(refs=(a, b))
    for forged in (
        m.model_copy(update={"extra": "ignored?"}),
        m.model_copy(
            update={
                "refs": (
                    a,
                    b.model_copy(update={"scope": EvidenceScope(lab_id="x", schema_name="y")}),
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

    scope = EvidenceScope(lab_id="lab", schema_name="genesis_one")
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
