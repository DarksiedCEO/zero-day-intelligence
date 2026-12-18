"""Bounded prospective Metro Bike Share station-availability laboratory trial.

Source digests and clocks are builder-side evidence, not independent custody.
No external fetch, credential, provider, or certification authority lives here.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Literal, Self

from pydantic import ConfigDict, field_validator, model_validator

from zero_day.contracts import StrictModel
from zero_day.forecast_book import (
    CandidateForecast,
    CaseProbability,
    Digest,
    FrozenForecastBundle,
    LaboratoryScoreReceipt,
    OutcomeBundle,
    ResolvedOutcome,
    forecast_digest,
    score_frozen,
    validate_freeze,
    validate_resolution,
)
from zero_day.temporal import instant_microseconds

MAX_FEED_BYTES = 1_000_000
MAX_STATIONS = 32
MAX_FEED_AGE = timedelta(minutes=5)
HORIZON = timedelta(hours=1)
SOURCE_ID = "metro-bike-share-gbfs-v2"


class MetroTrialDenied(ValueError):
    """The feed or trial violates a prospective laboratory boundary."""


class MetroTrial(StrictModel):
    model_config = ConfigDict(revalidate_instances="always", hide_input_in_errors=True)
    source_sha256: Digest
    source_last_updated: datetime
    target_after: datetime
    forecast: FrozenForecastBundle
    mode: Literal["PROSPECTIVE_PUBLIC_FEED_LAB"] = "PROSPECTIVE_PUBLIC_FEED_LAB"
    certification: Literal["HELD"] = "HELD"

    @field_validator("source_last_updated", "target_after")
    @classmethod
    def aware_utc(cls, value: datetime) -> datetime:
        if value.utcoffset() is None:
            raise ValueError("aware trial time required")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if (
            self.forecast.dataset_sha256 != self.source_sha256
            or self.forecast.baseline_name != "availability-persistence-v1"
            or len(self.forecast.baseline) > MAX_STATIONS
            or len(self.forecast.candidates) != 1
            or self.forecast.candidates[0].candidate_id != "bounded-alternative-v1"
            or instant_microseconds(self.forecast.cutoff)
            != instant_microseconds(self.forecast.forecast_at + timedelta(minutes=5))
            or instant_microseconds(self.target_after)
            != instant_microseconds(self.forecast.forecast_at + HORIZON)
            or instant_microseconds(self.source_last_updated)
            < instant_microseconds(self.forecast.forecast_at - MAX_FEED_AGE)
            or instant_microseconds(self.source_last_updated)
            > instant_microseconds(self.forecast.forecast_at)
        ):
            raise ValueError("prospective trial and frozen forecast differ")
        return self


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise MetroTrialDenied("duplicate feed key")
        result[key] = value
    return result


def _constant(_: str) -> object:
    raise MetroTrialDenied("nonfinite feed value")


def _feed(raw: bytes) -> tuple[str, datetime, dict[str, tuple[int, datetime]]]:
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_FEED_BYTES:
        raise MetroTrialDenied("bounded exact feed bytes required")
    try:
        body = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
                          parse_constant=_constant)
        if (type(body) is not dict or body.get("version") != "2.1"
                or type(body.get("last_updated")) is not int
                or type(body.get("data")) is not dict
                or type(body["data"].get("stations")) is not list):
            raise MetroTrialDenied("unexpected Metro GBFS envelope")
        updated = datetime.fromtimestamp(body["last_updated"], UTC)
        stations: dict[str, tuple[int, datetime]] = {}
        for item in body["data"]["stations"]:
            if type(item) is not dict:
                raise MetroTrialDenied("invalid station entry")
            station = item.get("station_id")
            count = item.get("num_bikes_available")
            reported = item.get("last_reported")
            if (type(station) is not str or not station.startswith("bcycle_lametro_")
                    or not 1 <= len(station) <= 64 or not station.replace("_", "").isalnum()
                    or station in stations or type(count) is not int or count < 0
                    or type(reported) is not int
                    or type(item.get("is_installed")) is not bool
                    or type(item.get("is_renting")) is not bool):
                raise MetroTrialDenied("invalid station status")
            if not item["is_installed"] or not item["is_renting"]:
                continue
            stations[station] = (count, datetime.fromtimestamp(reported, UTC))
        if not stations:
            raise MetroTrialDenied("no active stations")
        return hashlib.sha256(raw).hexdigest(), updated, stations
    except MetroTrialDenied:
        raise
    except (UnicodeError, ValueError, TypeError, KeyError, OverflowError, RecursionError) as exc:
        raise MetroTrialDenied("invalid Metro GBFS snapshot") from exc


def freeze_metro_trial(raw: bytes, *, now: datetime) -> MetroTrial:
    """Create a label-free forecast from one fresh public source snapshot."""
    if type(now) is not datetime or now.utcoffset() is None:
        raise MetroTrialDenied("aware trusted clock required")
    instant = now.astimezone(UTC)
    digest, updated, stations = _feed(raw)
    if not instant - MAX_FEED_AGE <= updated <= instant:
        raise MetroTrialDenied("source snapshot is stale or from the future")
    selected = [(station, count) for station, (count, reported) in sorted(stations.items())
                if instant - MAX_FEED_AGE <= reported <= instant][:MAX_STATIONS]
    if len(selected) != MAX_STATIONS:
        raise MetroTrialDenied("too few fresh active stations")
    baseline = tuple(CaseProbability(case_id=station, probability=0.9 if count else 0.1)
                     for station, count in selected)
    candidate = CandidateForecast(candidate_id="bounded-alternative-v1", predictions=tuple(
        CaseProbability(case_id=station, probability=0.8 if count else 0.2)
        for station, count in selected
    ))
    frozen = FrozenForecastBundle(
        tenant_id="public-laboratory", mission_id="metro-availability-trial",
        cutoff=instant + timedelta(minutes=5), forecast_at=instant,
        dataset_sha256=digest, baseline_name="availability-persistence-v1",
        baseline=baseline, candidates=(candidate,),
    )
    validate_freeze(frozen, now=instant)
    return MetroTrial(source_sha256=digest, source_last_updated=updated,
                      target_after=instant + HORIZON, forecast=frozen)


def resolve_metro_trial(
    trial: MetroTrial, raw: bytes, *, now: datetime
) -> tuple[OutcomeBundle, LaboratoryScoreReceipt]:
    """Resolve only after the horizon, requiring every selected station to report."""
    if type(trial) is not MetroTrial or type(now) is not datetime or now.utcoffset() is None:
        raise MetroTrialDenied("typed trial and aware trusted clock required")
    checked = MetroTrial.model_validate(trial)
    instant = now.astimezone(UTC)
    digest, updated, stations = _feed(raw)
    if (digest == checked.source_sha256
            or not checked.target_after <= updated <= instant
            or instant - updated > MAX_FEED_AGE):
        raise MetroTrialDenied("outcome snapshot is early, stale or unchanged")
    outcomes = []
    for baseline in checked.forecast.baseline:
        status = stations.get(baseline.case_id)
        if status is None or not checked.target_after <= status[1] <= instant:
            raise MetroTrialDenied("selected station has no later active report")
        outcomes.append(ResolvedOutcome(
            case_id=baseline.case_id, outcome=int(status[0] > 0), resolved_at=status[1]
        ))
    bundle = OutcomeBundle(
        tenant_id=checked.forecast.tenant_id, mission_id=checked.forecast.mission_id,
        forecast_sha256=forecast_digest(checked.forecast), outcomes=tuple(outcomes),
    )
    validate_resolution(checked.forecast, bundle, now=instant)
    return bundle, score_frozen(checked.forecast, bundle)
