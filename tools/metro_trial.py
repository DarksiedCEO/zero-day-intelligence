"""Two-phase, no-network public station-availability laboratory runner."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
from datetime import UTC, datetime
from pathlib import Path

from zero_day.metro_trial import MAX_FEED_BYTES, MetroTrial, freeze_metro_trial, resolve_metro_trial

MAX_TRIAL_BYTES = 100_000


def _read_bounded(path: Path, limit: int) -> bytes:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size > limit:
            raise ValueError("bounded regular input file required")
        with os.fdopen(os.dup(descriptor), "rb", buffering=0) as stream:
            raw = stream.read(limit + 1)
        after = os.fstat(descriptor)
        if (len(raw) != before.st_size or len(raw) > limit
                or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
                != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)):
            raise ValueError("input changed during bounded read")
        return raw
    finally:
        os.close(descriptor)


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate trial key")
        result[key] = value
    return result


def _decode_trial(raw: bytes) -> MetroTrial:
    body = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    if type(body) is not dict or body.get("phase") != "FROZEN":
        raise ValueError("exact frozen trial file required")
    # Strict Pydantic models require JSON mode to restore serialized dates
    # and tuples. The duplicate-key check above applies to every nested key.
    return MetroTrial.model_validate_json(json.dumps(body["trial"], allow_nan=False))


def _write_new(path: Path, value: dict[str, object]) -> None:
    raw = (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("freeze", "resolve"))
    parser.add_argument("snapshot", type=Path, help="exact GBFS station_status.json bytes")
    parser.add_argument("output", type=Path, help="new output file; never overwritten")
    parser.add_argument("--trial", type=Path, help="previous frozen trial, required for resolve")
    args = parser.parse_args()
    raw = _read_bounded(args.snapshot, MAX_FEED_BYTES)
    now = datetime.now(UTC)
    if args.phase == "freeze":
        if args.trial is not None:
            parser.error("--trial is only for resolve")
        trial = freeze_metro_trial(raw, now=now)
        value: dict[str, object] = {
            "phase": "FROZEN", "trial": trial.model_dump(mode="json"),
            "certification": "HELD",
        }
    else:
        if args.trial is None:
            parser.error("--trial is required for resolve")
        trial_bytes = _read_bounded(args.trial, MAX_TRIAL_BYTES)
        trial = _decode_trial(trial_bytes)
        outcomes, score = resolve_metro_trial(trial, raw, now=now)
        value = {
            "phase": "RESOLVED", "trial_sha256": hashlib.sha256(trial_bytes).hexdigest(),
            "outcome_source_sha256": hashlib.sha256(raw).hexdigest(),
            "outcomes": outcomes.model_dump(mode="json"),
            "score": score.model_dump(mode="json"),
            "certification": "HELD",
        }
    _write_new(args.output, value)


if __name__ == "__main__":
    main()
