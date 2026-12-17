"""Pinned public bike-demand data for retrospective laboratory evaluation only.

The historical labels are available to the builder. This module cannot establish
prospective prediction, a sealed holdout, independent review, or certification.
"""

from __future__ import annotations

import csv
import hashlib
import io
import math
import statistics
import zipfile
from collections import defaultdict
from datetime import date

ARCHIVE_SHA256 = "b70182d0d0508e9abbb79306ce5c0cec34869000f8220175ac83d11dbe845401"
HOUR_SHA256 = "e03de4ee4ef4dc376ac6e04bf829673c6269e8eba5c60fa121640fa2f829504f"
FIELDS = ("instant", "dteday", "season", "yr", "mnth", "hr", "holiday", "weekday",
          "workingday", "weathersit", "temp", "atemp", "hum", "windspeed",
          "casual", "registered", "cnt")
MAX_ARCHIVE_BYTES = 2_000_000
MAX_HOUR_BYTES = 2_000_000


class BikeDemandDenied(ValueError):
    """The public data snapshot does not match the pinned laboratory contract."""


def _score(pairs: list[tuple[float, int]]) -> dict[str, float]:
    if not pairs:
        raise BikeDemandDenied("empty evaluation split")
    return {
        "brier": math.fsum((p - y) ** 2 for p, y in pairs) / len(pairs),
        "log_loss": math.fsum(-math.log(p) if y else -math.log1p(-p)
                              for p, y in pairs) / len(pairs),
    }


def run_retrospective(archive_bytes: bytes) -> dict[str, object]:
    """Score training-only calendar baselines on the public 2012 validation split.

    The July–December 2012 rows are counted but never scored or fitted here.
    Their labels are still visible in the public archive, so this is not a
    protected holdout or evidence of live predictive skill.
    """
    if (type(archive_bytes) is not bytes or len(archive_bytes) > MAX_ARCHIVE_BYTES
            or hashlib.sha256(archive_bytes).hexdigest() != ARCHIVE_SHA256):
        raise BikeDemandDenied("pinned UCI archive bytes required")
    try:
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
            if set(archive.namelist()) != {"Readme.txt", "day.csv", "hour.csv"}:
                raise BikeDemandDenied("unexpected archive members")
            if archive.getinfo("hour.csv").file_size > MAX_HOUR_BYTES:
                raise BikeDemandDenied("hourly source exceeds capacity")
            hourly = archive.read("hour.csv")
        if hashlib.sha256(hourly).hexdigest() != HOUR_SHA256:
            raise BikeDemandDenied("hourly source digest differs")
        reader = csv.DictReader(io.StringIO(hourly.decode("utf-8-sig")), strict=True)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise BikeDemandDenied("hourly schema differs")
        rows = list(reader)
        if len(rows) != 17_379:
            raise BikeDemandDenied("hourly row count differs")
        keys: list[tuple[date, int]] = []
        for row in rows:
            if None in row or any(type(value) is not str or not value.strip()
                                  for value in row.values()):
                raise BikeDemandDenied("incomplete hourly row")
            day = date.fromisoformat(row["dteday"])
            hour = int(row["hr"])
            count = int(row["cnt"])
            if (not 0 <= hour <= 23 or count < 0 or int(row["casual"]) < 0
                    or int(row["registered"]) < 0
                    or int(row["casual"]) + int(row["registered"]) != count
                    or not 0 <= int(row["weekday"]) <= 6):
                raise BikeDemandDenied("invalid hourly values")
            keys.append((day, hour))
        if (keys != sorted(set(keys)) or keys[0] != (date(2011, 1, 1), 0)
                or keys[-1] != (date(2012, 12, 31), 23)):
            raise BikeDemandDenied("hourly chronology differs")
        train = [row for row, key in zip(rows, keys, strict=True)
                 if key[0] < date(2012, 1, 1)]
        validation = [row for row, key in zip(rows, keys, strict=True)
                      if date(2012, 1, 1) <= key[0] < date(2012, 7, 1)]
        holdout_count = sum(key[0] >= date(2012, 7, 1) for key in keys)
        if (len(train), len(validation), holdout_count) != (8645, 4358, 4376):
            raise BikeDemandDenied("chronological split differs")
        threshold = statistics.median(int(row["cnt"]) for row in train)
        if threshold != 109:
            raise BikeDemandDenied("training threshold differs")
        def label(row: dict[str, str]) -> int:
            return int(int(row["cnt"]) > threshold)
        global_rate = (sum(label(row) for row in train) + 1) / (len(train) + 2)
        buckets: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
        for row in train:
            bucket = buckets[(row["weekday"], row["hr"])]
            bucket[0] += label(row)
            bucket[1] += 1
        global_pairs = [(global_rate, label(row)) for row in validation]
        calendar_pairs = [((buckets[(row["weekday"], row["hr"])][0] + 1) /
                           (buckets[(row["weekday"], row["hr"])][1] + 2), label(row))
                          for row in validation]
        return {
            "source": "UCI Bike Sharing Dataset, DOI 10.24432/C5W894, CC BY 4.0",
            "archive_sha256": ARCHIVE_SHA256,
            "hour_sha256": HOUR_SHA256,
            "mode": "RETROSPECTIVE_PUBLIC_DATA_LAB",
            "train_rows": len(train),
            "validation_rows": len(validation),
            "unscored_public_holdout_rows": holdout_count,
            "training_only_threshold": int(threshold),
            "global_baseline": _score(global_pairs),
            "weekday_hour_baseline": _score(calendar_pairs),
            "certification": "HELD",
        }
    except BikeDemandDenied:
        raise
    except (OSError, ValueError, KeyError, TypeError, UnicodeError, OverflowError,
            RuntimeError, zipfile.BadZipFile, csv.Error) as exc:
        raise BikeDemandDenied("invalid pinned bike-demand archive") from exc
