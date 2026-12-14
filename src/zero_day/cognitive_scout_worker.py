"""Stdlib-only data-only Scout adapter for ``python -I``.

The caller retains source custody, authorization and the final decision.
This worker receives only observation identity, digest and time metadata.
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ACTION = "scout"
MAX_INPUT_BYTES = 131_072
REQUEST_FIELDS = frozenset({"action", "cutoff", "observations"})
OBSERVATION_FIELDS = frozenset({"observation_id", "source_sha256", "observed_at"})
RESPONSE_FIELDS = frozenset({"selected"})


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _instant(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("timestamp must be text")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("timestamp must be aware")
    return parsed


def process_request(value: object) -> dict[str, list[dict[str, str]]]:
    """Validate a closed envelope and echo its ordered metadata selection."""
    if not isinstance(value, dict) or set(value) != REQUEST_FIELDS:
        raise ValueError("request fields differ")
    if value["action"] != ACTION:
        raise ValueError("unsupported action")
    cutoff = _instant(value["cutoff"])
    raw = value["observations"]
    if not isinstance(raw, list) or not 1 <= len(raw) <= 64:
        raise ValueError("observation count differs")
    selected: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict) or set(item) != OBSERVATION_FIELDS:
            raise ValueError("observation fields differ")
        identifier, digest = item["observation_id"], item["source_sha256"]
        if (
            not isinstance(identifier, str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", identifier)
            or identifier in seen
            or not isinstance(digest, str)
            or not re.fullmatch(r"[0-9a-fA-F]{64}", digest)
            or _instant(item["observed_at"]) > cutoff
        ):
            raise ValueError("observation metadata differs")
        seen.add(identifier)
        selected.append({key: item[key] for key in OBSERVATION_FIELDS})
    return {"selected": selected}


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print('{"error":"one input path required"}', file=sys.stderr)
        return 2
    try:
        path = Path(argv[0])
        if path.is_symlink():
            raise ValueError("symlinked input rejected")
        with path.open("rb") as handle:
            body = handle.read(MAX_INPUT_BYTES + 1)
        if len(body) > MAX_INPUT_BYTES:
            raise ValueError("input byte budget exceeded")
        value: Any = json.loads(body, object_pairs_hook=_pairs)
        print(json.dumps(process_request(value), sort_keys=True, allow_nan=False))
    except (OSError, ValueError, TypeError, OverflowError, RecursionError):
        print('{"error":"invalid Scout request"}', file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
