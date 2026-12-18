"""Prospective Metro contracts use the real owned PostgreSQL forecast book."""

import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from zero_day.forecast_book import (
    ForecastBookDenied,
    ResolutionAuthority,
    ScoringAuthority,
    SubmissionAuthority,
    forecast_digest,
)
from zero_day.metro_trial import freeze_metro_trial, resolve_metro_trial
from zero_day.postgres_forecast_book import PostgresForecastBook

NOW = datetime(2027, 1, 1, 12, tzinfo=UTC)


def snapshot(at: datetime, *, count: int) -> bytes:
    timestamp = int(at.timestamp())
    return json.dumps({
        "version": "2.1", "last_updated": timestamp,
        "data": {"stations": [{
            "station_id": f"bcycle_lametro_{3000 + index}",
            "num_bikes_available": count, "last_reported": timestamp,
            "is_installed": True, "is_renting": True,
        } for index in range(40)]},
    }, separators=(",", ":")).encode()


def test_prospective_trial_freezes_and_resolves_in_owned_book(pg_config):
    submit = SubmissionAuthority()
    resolve = ResolutionAuthority()
    score = ScoringAuthority()
    store = PostgresForecastBook(
        pg_config, schema="genesis_" + uuid4().hex,
        submission_authority=submit, resolution_authority=resolve,
        scoring_authority=score,
    )
    trial = freeze_metro_trial(snapshot(NOW, count=2), now=NOW)
    digest = store.submit(trial.forecast, authority=submit, now=NOW)
    assert digest == forecast_digest(trial.forecast)
    assert store.frozen(trial.forecast.tenant_id, trial.forecast.mission_id,
                        authority=submit) == trial.forecast
    with pytest.raises(ForecastBookDenied):
        store.score(trial.forecast.tenant_id, trial.forecast.mission_id, authority=score)
    later = NOW + timedelta(hours=1)
    outcomes, expected = resolve_metro_trial(trial, snapshot(later, count=0), now=later)
    store.resolve(outcomes, authority=resolve, now=later)
    assert store.score(trial.forecast.tenant_id, trial.forecast.mission_id,
                       authority=score) == expected
