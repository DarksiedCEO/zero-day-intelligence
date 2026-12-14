"""Stdlib-only deterministic fixture adapter, executable under ``python -I``.

This is not an LLM or a live research provider. It has no tool dispatch facility.
Observation statements remain data and do not influence authority or execution.
"""

import json
import math
import re
import sys
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import cast

ADAPTER_IDENTITY = "deterministic-local-v1"
WIRE_VERSION = 1
WIRE_ACTION = "synthesize"
RESPONSE_KEY = "hypotheses"
MAX_INPUT_BYTES = 1024 * 1024
REQUEST_FIELDS = frozenset({"action", "mission", "observations"})
RESPONSE_FIELDS = frozenset({RESPONSE_KEY})
OBSERVATION_FIELDS = frozenset({
    "observation_id",
    "source_sha256",
    "observed_at",
    "statement",
    "value",
    "baseline_probability",
})
MISSION_FIELDS = frozenset({"max_candidates", "max_generations"})


def wire_contract() -> dict[str, object]:
    """Closed local wire shape; this is a consistency record, not execution proof."""
    return {
        "version": WIRE_VERSION,
        "action": WIRE_ACTION,
        "request_fields": sorted(REQUEST_FIELDS),
        "mission_fields": sorted(MISSION_FIELDS),
        "observation_fields": sorted(OBSERVATION_FIELDS),
        "response_fields": sorted(RESPONSE_FIELDS),
        "response_key": RESPONSE_KEY,
        "max_input_bytes": MAX_INPUT_BYTES,
    }


def _identifier(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value):
        raise ValueError("invalid identifier")
    return value


def _probability(value: object) -> float:
    if type(value) not in (int, float):
        raise ValueError("probability must be numeric")
    probability = float(cast("float | int", value))
    if not math.isfinite(probability) or not 0.0 <= probability <= 1.0:
        raise ValueError("probability outside finite unit interval")
    return probability


def _aware_timestamp(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("timestamp must be an ISO-8601 string")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("timezone-aware timestamp required")
    return parsed


def _bounded_integer(value: object, lower: int, upper: int) -> int:
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError("integer outside declared bounds")
    return value


def generate_hypotheses(
    observations: Sequence[Mapping[str, object]],
    max_candidates: int,
) -> list[dict[str, object]]:
    """Produce a bounded first generation using public-fixture scalar signals."""
    cap = _bounded_integer(max_candidates, 1, 8)
    if not isinstance(observations, Sequence) or isinstance(observations, (str, bytes)):
        raise ValueError("observations must be a sequence")
    if not 1 <= len(observations) <= 64:
        raise ValueError("requires 1..64 observations")
    identifiers: list[str] = []
    signals: list[float] = []
    baselines: list[float] = []
    for item in observations:
        if not isinstance(item, Mapping) or set(item) != OBSERVATION_FIELDS:
            raise ValueError("observation fields do not match the data-only schema")
        identifier = _identifier(item["observation_id"])
        if identifier in identifiers:
            raise ValueError("duplicate observation identifier")
        identifiers.append(identifier)
        digest = item["source_sha256"]
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
            raise ValueError("invalid provenance digest")
        _aware_timestamp(item["observed_at"])
        statement = item["statement"]
        if not isinstance(statement, str) or not 1 <= len(statement) <= 4096:
            raise ValueError("invalid statement")
        signals.append(_probability(item["value"]))
        baselines.append(_probability(item["baseline_probability"]))
    signal = math.fsum(signals) / len(signals)
    baseline = math.fsum(baselines) / len(baselines)
    candidates = list(dict.fromkeys((signal, 1.0 - signal, baseline)))[:cap]
    return [
        {
            "hypothesis_id": f"h-{i + 1}",
            "observation_ids": identifiers.copy(),
            "statement": (
                f"Predict constant binary-event probability {probability:.17g}; "
                "falsify using frozen holdout Brier loss."
            ),
            "probability": probability,
        }
        for i, probability in enumerate(candidates)
    ]


def process_request(request: object) -> dict[str, list[dict[str, object]]]:
    """Validate a closed data-only envelope before running the fixed adapter."""
    if RESPONSE_FIELDS != frozenset({RESPONSE_KEY}):
        raise ValueError("response fields differ from the synthesis wire")
    if not isinstance(request, dict) or set(request) != REQUEST_FIELDS:
        raise ValueError("request fields do not match the synthesis schema")
    if request["action"] != WIRE_ACTION:
        raise ValueError("unsupported action")
    mission = request["mission"]
    if not isinstance(mission, dict) or set(mission) != MISSION_FIELDS:
        raise ValueError("mission fields do not match the schema")
    _bounded_integer(mission["max_generations"], 1, 3)
    observations = request["observations"]
    if not isinstance(observations, list):
        raise ValueError("observations must be a list")
    # generate_hypotheses checks the full observation schema before scalar use.
    result = generate_hypotheses(observations, mission["max_candidates"])
    return {RESPONSE_KEY: result}


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def main(argv: Sequence[str]) -> int:
    if len(argv) != 1:
        print('{"error":"one input path required"}', file=sys.stderr)
        return 2
    path = Path(argv[0])
    try:
        if path.is_symlink():
            raise ValueError("symlinked input rejected")
        with path.open("rb") as handle:
            data = handle.read(MAX_INPUT_BYTES + 1)
        if len(data) > MAX_INPUT_BYTES:
            raise ValueError("input byte budget exceeded")
        request = json.loads(data, object_pairs_hook=_unique_fields)
        print(json.dumps(process_request(request), sort_keys=True, allow_nan=False))
    except (OSError, ValueError, TypeError, OverflowError, RecursionError):
        print('{"error":"invalid synthesis request"}', file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
