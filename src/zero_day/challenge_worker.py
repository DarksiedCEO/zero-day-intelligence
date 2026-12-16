"""Stdlib-only, data-only Adversary for the public synthetic laboratory."""

import json
import math
import sys
from pathlib import Path

WIRE_ACTION = "challenge"
MAX_INPUT_BYTES = 4096
REQUEST_FIELDS = frozenset({"action", "synthetic", "results"})
RESULT_FIELDS = frozenset({"count", "brier_improvement"})
RESPONSE_FIELDS = frozenset({"concerns", "candidate_count"})


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def process_request(request: object) -> dict[str, object]:
    if not isinstance(request, dict) or set(request) != REQUEST_FIELDS:
        raise ValueError("invalid challenge envelope")
    if request["action"] != WIRE_ACTION or type(request["synthetic"]) is not bool:
        raise ValueError("invalid challenge action or scope")
    items = request["results"]
    if not isinstance(items, list) or len(items) > 8:
        raise ValueError("invalid candidate count")
    small = False
    weak = False
    for item in items:
        if not isinstance(item, dict) or set(item) != RESULT_FIELDS:
            raise ValueError("invalid candidate fields")
        count, improvement = item["count"], item["brier_improvement"]
        if type(count) is not int or not 1 <= count <= 4096:
            raise ValueError("invalid sample count")
        if type(improvement) not in (int, float):
            raise ValueError("invalid improvement")
        improvement = float(improvement)
        if not math.isfinite(improvement) or not -1 <= improvement <= 1:
            raise ValueError("invalid improvement")
        small |= count < 20
        weak |= improvement <= 0
    concerns = ["No independent replication or novelty/superiority evidence is available."]
    if request["synthetic"]:
        concerns.append("Public synthetic fixtures establish engineering behavior only.")
    if not items:
        concerns.append("No candidates were evaluated.")
    if small:
        concerns.append("Small sample: fewer than 20 resolved cases per candidate.")
    if weak:
        concerns.append("At least one candidate ties or loses to the named baseline.")
    return {"concerns": concerns, "candidate_count": len(items)}


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        return 2
    try:
        path = Path(argv[0])
        if path.is_symlink():
            raise ValueError("symlink input")
        with path.open("rb") as handle:
            data = handle.read(MAX_INPUT_BYTES + 1)
        if len(data) > MAX_INPUT_BYTES:
            raise ValueError("input capacity exceeded")
        request = json.loads(data, object_pairs_hook=_unique_fields)
        print(json.dumps(process_request(request), sort_keys=True, allow_nan=False))
    except (OSError, ValueError, TypeError, OverflowError, RecursionError):
        print('{"error":"invalid challenge request"}', file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
