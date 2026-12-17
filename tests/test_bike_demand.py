"""Pinned real-data evaluation and fail-closed source validation."""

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


@pytest.mark.parametrize("bad", [b"", b"not a zip", bytearray(b"not bytes")])
def test_rejects_unpinned_or_wrong_type_sources(bad):
    with pytest.raises(BikeDemandDenied):
        run_retrospective(bad)


def test_rejects_single_byte_source_mutation():
    bad = bytearray(ARCHIVE.read_bytes())
    bad[-1] ^= 1
    with pytest.raises(BikeDemandDenied):
        run_retrospective(bytes(bad))
