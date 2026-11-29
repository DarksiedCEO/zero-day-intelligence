from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from zero_day.contracts import Mission, Observation
from zero_day.evaluation import EvaluationCase
from zero_day.policy import Capability, Principal
from zero_day.temporal import instant_microseconds


@pytest.mark.parametrize("kind", ["mission", "observation", "principal", "forecast", "resolution"])
@pytest.mark.parametrize("offset", [timedelta(seconds=29), timedelta(microseconds=-1)])
def test_legacy_json_models_reject_offsets_the_serializer_cannot_represent(kind, offset):
    stamp = datetime(2026, 1, 1, tzinfo=timezone(offset))
    with pytest.raises(ValidationError):
        if kind == "mission":
            Mission(tenant_id="t", mission_id="m", cutoff=stamp)
        elif kind == "observation":
            Observation(
                observation_id="o",
                source_sha256="a" * 64,
                observed_at=stamp,
                statement="public synthetic",
                value=0.5,
                baseline_probability=0.5,
            )
        elif kind == "principal":
            Principal(
                principal_id="p",
                tenant_id="t",
                mission_id="m",
                capabilities=frozenset({Capability.OBSERVE}),
                expires_at=stamp,
            )
        else:
            EvaluationCase(
                case_id="c",
                forecast_at=stamp if kind == "forecast" else stamp.astimezone(UTC),
                resolved_at=stamp if kind == "resolution" else stamp.astimezone(UTC),
                probability=0.5,
                baseline_probability=0.5,
                outcome=1,
            )


@pytest.mark.parametrize("offset", [timedelta(hours=14), timedelta(hours=-12), timedelta(0)])
def test_supported_offsets_preserve_exact_roundtrip_instants(offset):
    stamp = datetime(2026, 1, 1, microsecond=123456, tzinfo=timezone(offset))
    mission = Mission(tenant_id="t", mission_id="m", cutoff=stamp)
    restored = Mission.model_validate_json(mission.model_dump_json())
    assert instant_microseconds(restored.cutoff) == instant_microseconds(stamp)


@pytest.mark.parametrize(
    "stamp",
    [
        datetime.min.replace(tzinfo=timezone(timedelta(hours=23, minutes=59))),
        datetime.max.replace(tzinfo=timezone(-timedelta(hours=23, minutes=59))),
    ],
)
def test_lossless_legacy_json_preserves_instants_outside_representable_utc(stamp):
    mission = Mission(tenant_id="t", mission_id="m", cutoff=stamp)
    restored = Mission.model_validate_json(mission.model_dump_json())
    assert instant_microseconds(restored.cutoff) == instant_microseconds(stamp)
