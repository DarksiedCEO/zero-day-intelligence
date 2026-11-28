"""Public, deterministic synthetic fixtures; never evidence of predictive skill."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Literal

from zero_day.contracts import Mission, Observation
from zero_day.evaluation import EvaluationCase


def synthetic_fixture(
    kind: Literal["positive", "negative"],
) -> tuple[Mission, tuple[Observation, ...], tuple[EvaluationCase, ...]]:
    if kind not in {"positive", "negative"}:
        raise ValueError("unknown synthetic fixture")
    cutoff = datetime(2026, 1, 1, tzinfo=UTC)
    source = json.dumps(
        {
            "kind": kind,
            "count": 24,
            "license": "CC0-1.0",
            "synthetic": True,
            "signal": 0.8 if kind == "positive" else 0.5,
            "outcomes": [1] * 24 if kind == "positive" else [0, 1] * 12,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(source.encode()).hexdigest()
    mission = Mission(mission_id=f"synthetic-{kind}", tenant_id="laboratory", cutoff=cutoff)
    observations = tuple(
        Observation(
            observation_id=f"obs-{index}",
            source_sha256=digest,
            observed_at=cutoff - timedelta(hours=1),
            statement=f"Synthetic public engineering signal {index}; no predictive-skill claim.",
            value=0.8 if kind == "positive" else 0.5,
            baseline_probability=0.5,
        )
        for index in range(24)
    )
    cases = tuple(
        EvaluationCase(
            case_id=f"case-{index}",
            forecast_at=cutoff - timedelta(minutes=1),
            resolved_at=cutoff + timedelta(days=1),
            probability=0.5,
            baseline_probability=0.5,
            outcome=1 if kind == "positive" else index % 2,
        )
        for index in range(24)
    )
    return mission, observations, cases
