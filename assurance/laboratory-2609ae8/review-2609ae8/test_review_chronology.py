from datetime import UTC, datetime, timedelta, timezone

import pytest
from zero_day.forecast_book import ForecastBookDenied, FrozenForecastBundle, ResolvedOutcome, OutcomeBundle, forecast_digest, validate_resolution
from zero_day.ledger import canonical
from zero_day.temporal import instant_microseconds
from integration.postgres.test_forecast_book import book, forecast, outcomes

def shifted_cutoff():
    return datetime(2026,11,28,11,tzinfo=timezone(-timedelta(hours=1,seconds=29)))

def test_valid_offset_seconds_survive_canonicalization():
    cutoff = shifted_cutoff()
    f = FrozenForecastBundle.model_validate(dict(forecast().model_dump(),cutoff=cutoff))
    restored = FrozenForecastBundle.model_validate_json(canonical(f.model_dump(mode="json")))
    assert instant_microseconds(restored.cutoff) == instant_microseconds(cutoff)

def test_distinct_cutoffs_have_distinct_identity():
    f = forecast().model_copy(update={"cutoff":shifted_cutoff()})
    rounded = f.model_copy(update={"cutoff":f.cutoff.replace(tzinfo=timezone(-timedelta(hours=1)))})
    assert forecast_digest(f) != forecast_digest(rounded)

def test_pre_cutoff_labels_rejected_after_persistence(book):
    store, submit, resolve, score = book
    f = forecast().model_copy(update={"cutoff":shifted_cutoff()})
    now = datetime(2026,11,28,12,1,tzinfo=UTC)
    early = datetime(2026,11,28,12,0,10,tzinfo=UTC)
    incoming = outcomes(f)
    incoming = incoming.model_copy(update={"outcomes":tuple(item.model_copy(update={"resolved_at":early}) for item in incoming.outcomes)})
    with pytest.raises(ForecastBookDenied):
        validate_resolution(f,incoming,now=now)
    store.submit(f,authority=submit,now=f.forecast_at)
    with pytest.raises(ForecastBookDenied):
        store.resolve(incoming,authority=resolve,now=now)
