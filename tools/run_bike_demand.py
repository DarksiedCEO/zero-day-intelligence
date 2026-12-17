"""Run the pinned public-data retrospective without network or provider calls."""

from __future__ import annotations

import json
from pathlib import Path

from zero_day.bike_demand import run_retrospective


def main() -> None:
    archive = Path(__file__).resolve().parents[1] / "data/public/uci-bike-sharing-dataset.zip"
    print(json.dumps(run_retrospective(archive.read_bytes()), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
