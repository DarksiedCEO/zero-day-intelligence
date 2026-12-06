"""Sports intake separates label-free forecasts from later synthetic outcomes."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from zero_day.forecast_book import CandidateForecast, CaseProbability, forecast_digest, score_frozen
from zero_day.sports import (
    SportsForecastCase,
    SportsForecastSample,
    SportsIntakeDenied,
    SportsOutcomeSample,
    SportsResolvedCase,
    freeze_sports,
    resolve_sports,
)

START = datetime(2026, 12, 6, 12, tzinfo=UTC)


def sample() -> SportsForecastSample:
    return SportsForecastSample(
        tenant_id="lab", mission_id="sports-public",
        forecast_at=START, cutoff=START + timedelta(hours=1),
        cases=(
            SportsForecastCase(case_id="a", quote_at=START - timedelta(minutes=30),
                               event_start=START + timedelta(hours=2),
                               baseline_probability=0.4, source_sha256="a" * 64),
            SportsForecastCase(case_id="b", quote_at=START - timedelta(minutes=15),
                               event_start=START + timedelta(hours=3),
                               baseline_probability=0.6, source_sha256="b" * 64),
        ),
    )


def candidates() -> tuple[CandidateForecast, ...]:
    return (CandidateForecast(candidate_id="candidate", predictions=(
        CaseProbability(case_id="a", probability=0.7),
        CaseProbability(case_id="b", probability=0.2),
    )),)


def outcomes(forecast_sha: str) -> SportsOutcomeSample:
    return SportsOutcomeSample(forecast_sha256=forecast_sha, outcomes=(
        SportsResolvedCase(case_id="a", outcome=1,
                           resolved_at=START + timedelta(hours=4)),
        SportsResolvedCase(case_id="b", outcome=0,
                           resolved_at=START + timedelta(hours=5)),
    ))


def test_synthetic_sports_freeze_and_later_score_are_recomputable():
    source = sample()
    frozen = freeze_sports(source, candidates())
    assert frozen.dataset_sha256 == source.sha256()
    assert frozen.baseline_name == "synthetic-cutoff-quote"
    resolved = resolve_sports(
        source, frozen, outcomes(forecast_digest(frozen)), now=START + timedelta(hours=6)
    )
    score = score_frozen(frozen, resolved)
    assert score.qualification == "UNQUALIFIED_LABORATORY"
    assert score.certification == "HELD"
    assert len(score.scores) == 1


@given(st.integers(min_value=-720, max_value=720))
def test_equivalent_clock_offsets_produce_one_frozen_sample_identity(offset_minutes):
    original = sample()
    zone = timezone(timedelta(minutes=offset_minutes))
    body = original.model_dump(mode="python")
    body["cutoff"] = original.cutoff.astimezone(zone)
    body["forecast_at"] = original.forecast_at.astimezone(zone)
    body["cases"] = tuple({**case.model_dump(mode="python"),
                           "event_start": case.event_start.astimezone(zone),
                           "quote_at": case.quote_at.astimezone(zone)}
                          for case in original.cases)
    shifted = SportsForecastSample.model_validate(body)
    assert shifted.sha256() == original.sha256()
    assert forecast_digest(freeze_sports(shifted, candidates())) == forecast_digest(
        freeze_sports(original, candidates())
    )


@pytest.mark.parametrize("change", ["late-quote", "early-event", "unsorted", "duplicate"])
def test_sports_forecast_rejects_temporal_leakage_and_case_identity(change):
    source = sample()
    cases = list(source.cases)
    if change == "late-quote":
        cases[0] = cases[0].model_copy(update={"quote_at": START + timedelta(minutes=1)})
    elif change == "early-event":
        cases[0] = cases[0].model_copy(update={"event_start": START + timedelta(minutes=30)})
    elif change == "unsorted":
        cases.reverse()
    else:
        cases[1] = cases[1].model_copy(update={"case_id": "a"})
    with pytest.raises(ValidationError):
        SportsForecastSample.model_validate(source.model_copy(update={"cases": tuple(cases)}))


def test_forecast_input_refuses_outcome_labels_and_real_data_claims():
    source = sample().model_dump(mode="python")
    source["cases"][0]["outcome"] = 1
    with pytest.raises(ValidationError):
        SportsForecastSample.model_validate(source)
    source = sample().model_dump(mode="python")
    source["synthetic"] = False
    with pytest.raises(ValidationError):
        SportsForecastSample.model_validate(source)


@pytest.mark.parametrize(
    "change", ["early-result", "wrong-forecast", "wrong-baseline", "future-result"]
)
def test_later_results_refuse_wrong_time_or_frozen_identity(change):
    source = sample()
    frozen = freeze_sports(source, candidates())
    result = outcomes(forecast_digest(frozen))
    if change == "early-result":
        wrong = result.outcomes[0].model_copy(update={"resolved_at": START + timedelta(hours=1)})
        result = result.model_copy(update={"outcomes": (wrong, result.outcomes[1])})
    elif change == "wrong-forecast":
        result = result.model_copy(update={"forecast_sha256": "0" * 64})
    elif change == "wrong-baseline":
        frozen = frozen.model_copy(update={"baseline_name": "forged"})
        result = outcomes(forecast_digest(frozen))
    now = START + timedelta(hours=4, minutes=30) if change == "future-result" else (
        START + timedelta(hours=6)
    )
    with pytest.raises((ValidationError, SportsIntakeDenied)):
        resolve_sports(source, frozen, result, now=now)


def test_outcomes_require_exact_binary_integer():
    with pytest.raises(ValidationError):
        SportsResolvedCase(case_id="a", outcome=True,
                           resolved_at=START + timedelta(hours=4))


def test_resolve_requires_aware_controller_clock():
    source = sample()
    frozen = freeze_sports(source, candidates())
    with pytest.raises(ValueError, match="sports timestamp"):
        resolve_sports(source, frozen, outcomes(forecast_digest(frozen)),
                       now=datetime(2026, 12, 6, 18))
