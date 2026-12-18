"""Two-phase, no-network public station-availability laboratory runner."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

from zero_day.metro_trial import MetroTrial, freeze_metro_trial, resolve_metro_trial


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
    raw = args.snapshot.read_bytes()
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
        body = json.loads(args.trial.read_text())
        if type(body) is not dict or body.get("phase") != "FROZEN":
            raise ValueError("exact frozen trial file required")
        trial = MetroTrial.model_validate(body["trial"])
        outcomes, score = resolve_metro_trial(trial, raw, now=now)
        value = {
            "phase": "RESOLVED", "trial_sha256": hashlib.sha256(
                args.trial.read_bytes()
            ).hexdigest(),
            "outcome_source_sha256": hashlib.sha256(raw).hexdigest(),
            "outcomes": outcomes.model_dump(mode="json"),
            "score": score.model_dump(mode="json"),
            "certification": "HELD",
        }
    _write_new(args.output, value)


if __name__ == "__main__":
    main()
