"""Pinned real-data evaluation and fail-closed source validation."""

import json
from pathlib import Path

import pytest

from zero_day.bike_demand import BikeDemandDenied, run_retrospective

ARCHIVE = Path(__file__).resolve().parents[1] / "data/public/uci-bike-sharing-dataset.zip"


def test_public_snapshot_scores_training_only_baselines():
    result = run_retrospective(ARCHIVE.read_bytes())
    assert result["mode"] == "RETROSPECTIVE_PUBLIC_DATA_LAB"
    assert result["certification"] == "HELD"
    assert (result["train_rows"], result["validation_rows"],
            result["unscored_public_holdout_rows"]) == (8645, 4358, 4376)
    assert result["training_only_threshold"] == 109
    assert result["global_baseline"]["brier"] == pytest.approx(0.250175, abs=1e-6)
    assert result["global_baseline"]["log_loss"] == pytest.approx(0.693497, abs=1e-6)
    assert result["weekday_hour_baseline"]["brier"] == pytest.approx(0.100169, abs=1e-6)
    assert result["weekday_hour_baseline"]["log_loss"] == pytest.approx(0.331010, abs=1e-6)
    replay = result["discovery_replay"]
    assert replay["stage_history"] == ["SCOUTED", "SYNTHESIZED", "EXPERIMENTED",
                                       "CHALLENGED", "ARBITRATED"]
    assert replay["forecast_frozen_before_outcomes"] is False
    assert replay["observation_count"] == 24
    assert replay["hypothesis_count"] == len(replay["results"]) == 3
    assert replay["disposition"] == "NO_DISCOVERY"
    assert all(item["summary"]["count"] == 4358 for item in replay["results"])
    assert all(item["summary"]["brier_improvement"] < 0 for item in replay["results"])


def test_replay_packet_is_deterministic_and_held():
    raw = ARCHIVE.read_bytes()
    first = run_retrospective(raw)
    assert first == run_retrospective(raw)
    assert first["certification"] == "HELD"
    assert first["discovery_replay"]["execution"] == "BUILDER_SIDE_RETROSPECTIVE_REPLAY"
    packet = ARCHIVE.parents[2] / "evidence/bike/retrospective-replay.json"
    assert json.loads(packet.read_text()) == first


@pytest.mark.parametrize("bad", [b"", b"not a zip", bytearray(b"not bytes")])
def test_rejects_unpinned_or_wrong_type_sources(bad):
    with pytest.raises(BikeDemandDenied):
        run_retrospective(bad)


def test_rejects_single_byte_source_mutation():
    bad = bytearray(ARCHIVE.read_bytes())
    bad[-1] ^= 1
    with pytest.raises(BikeDemandDenied):
        run_retrospective(bytes(bad))
