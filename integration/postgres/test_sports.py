"""Synthetic sports adapter persists a frozen forecast through owned PostgreSQL."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from zero_day.forecast_book import (
    CandidateForecast,
    CaseProbability,
    ForecastBookDenied,
    ResolutionAuthority,
    ScoringAuthority,
    SubmissionAuthority,
    forecast_digest,
)
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.sports import (
    SportsForecastCase,
    SportsForecastSample,
    SportsOutcomeSample,
    SportsResolvedCase,
    freeze_sports,
    resolve_sports,
)

FORECAST_AT = datetime(2026, 12, 6, 12, tzinfo=UTC)
CUTOFF = FORECAST_AT + timedelta(hours=1)
RESOLVED_AT = FORECAST_AT + timedelta(hours=5)


def test_owned_restart_preserves_synthetic_sports_freeze_and_later_result(
    pg_config, pg_restart
):
    sample = SportsForecastSample(
        tenant_id="synthetic-sports", mission_id="offline-research",
        forecast_at=FORECAST_AT, cutoff=CUTOFF,
        cases=(
            SportsForecastCase(case_id="a", event_start=CUTOFF + timedelta(hours=1),
                               quote_at=FORECAST_AT - timedelta(minutes=10),
                               baseline_probability=0.4, source_sha256="a" * 64),
            SportsForecastCase(case_id="b", event_start=CUTOFF + timedelta(hours=2),
                               quote_at=FORECAST_AT - timedelta(minutes=5),
                               baseline_probability=0.6, source_sha256="b" * 64),
        ),
    )
    candidate = CandidateForecast(candidate_id="candidate", predictions=(
        CaseProbability(case_id="a", probability=0.7),
        CaseProbability(case_id="b", probability=0.2),
    ))
    frozen = freeze_sports(sample, (candidate,))
    submit, resolve, score = SubmissionAuthority(), ResolutionAuthority(), ScoringAuthority()
    schema = "genesis_" + uuid4().hex
    book = PostgresForecastBook(
        pg_config, schema=schema, submission_authority=submit,
        resolution_authority=resolve, scoring_authority=score,
    )
    digest = book.submit(frozen, authority=submit, now=CUTOFF)
    assert digest == forecast_digest(frozen)
    assert book.frozen(sample.tenant_id, sample.mission_id, authority=submit) == frozen
    with pytest.raises(ForecastBookDenied):
        book.score(sample.tenant_id, sample.mission_id, authority=score)

    pg_restart()
    fresh_submit, fresh_resolve, fresh_score = (
        SubmissionAuthority(), ResolutionAuthority(), ScoringAuthority()
    )
    reopened = PostgresForecastBook(
        pg_config, schema=schema, submission_authority=fresh_submit,
        resolution_authority=fresh_resolve, scoring_authority=fresh_score,
    )
    assert reopened.frozen(sample.tenant_id, sample.mission_id, authority=fresh_submit) == frozen
    with pytest.raises(ForecastBookDenied):
        reopened.score(sample.tenant_id, sample.mission_id, authority=fresh_score)
    outcomes = SportsOutcomeSample(forecast_sha256=digest, outcomes=(
        SportsResolvedCase(case_id="a", outcome=1, resolved_at=RESOLVED_AT),
        SportsResolvedCase(case_id="b", outcome=0, resolved_at=RESOLVED_AT),
    ))
    resolved = resolve_sports(sample, frozen, outcomes, now=RESOLVED_AT)
    reopened.resolve(resolved, authority=fresh_resolve, now=RESOLVED_AT)
    receipt = reopened.score(sample.tenant_id, sample.mission_id, authority=fresh_score)
    assert receipt.forecast_sha256 == digest
    assert receipt.baseline_name == "synthetic-cutoff-quote"
    assert receipt.scores[0].summary.count == 2
    assert receipt.scores[0].summary.brier_improvement > 0
    assert receipt.qualification == "UNQUALIFIED_LABORATORY"
    assert receipt.certification == "HELD"
