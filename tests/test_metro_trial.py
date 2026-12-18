"""Prospective station snapshot contracts fail closed at both phases."""

import importlib.util
import json
import sys
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from zero_day.metro_trial import MetroTrialDenied, freeze_metro_trial, resolve_metro_trial

NOW = datetime(2027, 1, 1, 12, tzinfo=UTC)


def snapshot(at: datetime, *, count: int = 2, stations: int = 40) -> bytes:
    timestamp = int(at.timestamp())
    return json.dumps({
        "version": "2.1", "last_updated": timestamp, "ttl": 0,
        "data": {"stations": [{
            "station_id": f"bcycle_lametro_{3000 + index}",
            "num_bikes_available": count,
            "last_reported": timestamp,
            "is_installed": True, "is_renting": True,
        } for index in range(stations)]},
    }, separators=(",", ":")).encode()


def test_future_snapshot_resolves_only_after_frozen_horizon():
    frozen = freeze_metro_trial(snapshot(NOW), now=NOW)
    assert frozen.certification == "HELD"
    assert frozen.forecast.forecast_at == NOW
    assert len(frozen.forecast.baseline) == 32
    assert frozen.target_after == NOW + timedelta(hours=1)
    with pytest.raises(MetroTrialDenied):
        resolve_metro_trial(frozen, snapshot(NOW + timedelta(minutes=30)),
                            now=NOW + timedelta(minutes=30))
    outcomes, score = resolve_metro_trial(
        frozen, snapshot(NOW + timedelta(hours=1), count=0),
        now=NOW + timedelta(hours=1),
    )
    assert len(outcomes.outcomes) == 32
    assert all(item.outcome == 0 for item in outcomes.outcomes)
    assert score.certification == "HELD"
    assert score.scores[0].summary.count == 32


@pytest.mark.parametrize("change", ["stale", "future", "missing", "duplicate"])
def test_source_intake_rejects_invalid_snapshot(change):
    raw = snapshot(NOW)
    if change == "stale":
        raw = snapshot(NOW - timedelta(minutes=6))
    elif change == "future":
        raw = snapshot(NOW + timedelta(minutes=1))
    elif change == "missing":
        raw = snapshot(NOW, stations=31)
    else:
        raw = raw.replace(b'"ttl":0,', b'"ttl":0,"ttl":0,')
    with pytest.raises(MetroTrialDenied):
        freeze_metro_trial(raw, now=NOW)


def test_resolution_refuses_missing_or_stale_station():
    frozen = freeze_metro_trial(snapshot(NOW), now=NOW)
    later = NOW + timedelta(hours=1)
    with pytest.raises(MetroTrialDenied):
        resolve_metro_trial(frozen, snapshot(later, stations=31), now=later)
    with pytest.raises(MetroTrialDenied):
        resolve_metro_trial(frozen, snapshot(NOW), now=later)


def test_trial_rejects_empty_candidate_list_with_validation_error():
    frozen = freeze_metro_trial(snapshot(NOW), now=NOW)
    body = frozen.model_dump(mode="json")
    body["forecast"]["candidates"] = []
    with pytest.raises(ValidationError, match="Tuple should have at least 1 item"):
        type(frozen).model_validate_json(json.dumps(body))


@pytest.mark.parametrize("field", ["target_after", "cutoff", "source_last_updated"])
def test_saved_trial_rejects_changed_time_boundaries(field):
    frozen = freeze_metro_trial(snapshot(NOW), now=NOW)
    body = frozen.model_dump(mode="json")
    shifted = (NOW + timedelta(minutes=10)).isoformat()
    if field == "cutoff":
        body["forecast"]["cutoff"] = shifted
    elif field == "source_last_updated":
        body[field] = (NOW - timedelta(minutes=10)).isoformat()
    else:
        body[field] = shifted
    with pytest.raises(ValidationError, match="prospective trial and frozen forecast differ"):
        type(frozen).model_validate_json(json.dumps(body))


def test_runner_reads_one_bounded_regular_trial_file(tmp_path):
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "tools/metro_trial.py"
    spec = importlib.util.spec_from_file_location("metro_trial_tool_test", path)
    assert spec is not None and spec.loader is not None
    tool = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = tool
    spec.loader.exec_module(tool)
    trial = tmp_path / "trial.json"
    trial.write_bytes(b"exact trial bytes")
    assert tool._read_bounded(trial, 100) == b"exact trial bytes"
    with pytest.raises(ValueError):
        tool._read_bounded(trial, 4)
    link = tmp_path / "link.json"
    link.symlink_to(trial)
    with pytest.raises(OSError):
        tool._read_bounded(link, 100)
    frozen = freeze_metro_trial(snapshot(NOW), now=NOW)
    serialized = json.dumps({"phase": "FROZEN", "trial": frozen.model_dump(mode="json")})
    assert tool._decode_trial(serialized.encode()) == frozen
    with pytest.raises(ValueError, match="duplicate trial key"):
        tool._decode_trial(serialized.replace('"phase": "FROZEN",',
                                              '"phase": "FROZEN", "phase": "FROZEN",').encode())
