"""Closed queue payload and source-binding contracts before database access."""

from datetime import UTC, datetime, timedelta

import pytest

from zero_day.contracts import Mission
from zero_day.forecast_book import CaseProbability
from zero_day.preparation_dispatch import _decode, _payload
from zero_day.source_controller import SourcePreparationRequest
from zero_day.source_gate import EvidenceScope, ObservationRef, SourceManifest


def request() -> SourcePreparationRequest:
    scope = EvidenceScope(lab_id="lab", database="genesis_lab_one", schema_name="genesis_one")
    ref = ObservationRef(
        scope=scope,
        tenant_id="tenant",
        record_id="source",
        record_version=3,
        source_sha256="a" * 64,
        observation_id="observation",
        observation_sha256="b" * 64,
        binding_sha256="c" * 64,
    )
    return SourcePreparationRequest(
        format_version=3,
        mission=Mission(
            tenant_id="tenant",
            mission_id="mission",
            cutoff=datetime(2026, 12, 13, tzinfo=UTC),
        ),
        manifest=SourceManifest(refs=(ref,)),
        baseline_name="public-half",
        baseline=(CaseProbability(case_id="case", probability=0.5),),
    )


def test_closed_job_payload_recomputes_source_definition() -> None:
    original = request()
    payload = _payload(original)
    assert _decode(payload, "tenant", "mission") == original

    wrong_digest = payload | {"definition_sha256": "0" * 64}
    with pytest.raises(ValueError, match="source or scope differs"):
        _decode(wrong_digest, "tenant", "mission")
    with pytest.raises(ValueError, match="shape differs"):
        _decode(payload | {"certification": "CERTIFIED"}, "tenant", "mission")
    with pytest.raises(ValueError, match="source or scope differs"):
        _decode(payload, "tenant", "other")


def test_job_rejects_request_and_version_changes() -> None:
    payload = _payload(request())
    shifted = request().model_copy(
        update={
            "mission": request().mission.model_copy(
                update={"cutoff": request().mission.cutoff + timedelta(seconds=1)}
            )
        }
    )
    changed = payload | {"request": shifted.model_dump(mode="json")}
    with pytest.raises(ValueError, match="source or scope differs"):
        _decode(changed, "tenant", "mission")
    for version in (True, 1.0, 2):
        with pytest.raises(ValueError, match="shape differs"):
            _decode(payload | {"format_version": version}, "tenant", "mission")
