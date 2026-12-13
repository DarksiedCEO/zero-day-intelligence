"""Fixed non-LLM public-byte reader. No imports or execution from reviewed inputs."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

NAMES = ("definition.md", "finder-contract.md", "guardrails.md", "public-input.txt")
DOMAIN = b"genesis-reviewer-transport-v2\0"


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False)


def read_bounded(path: Path) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(32769)
    if not 0 < len(data) <= 32768:
        raise ValueError("bounded input file required")
    return data


def reply_for_directory(directory: Path) -> dict[str, Any]:
    task_wire = read_bounded(directory / "task.json")
    task = json.loads(task_wire)
    files = []
    for name in NAMES:
        body = read_bounded(directory / name)
        files.append({
            "name": name, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()
        })
    reply = {
        "format_version": 2,
        "purpose": "PINNED_DEFINITION_TRANSPORT_CANARY",
        "attempt_id": task["attempt_id"],
        "task_sha256": hashlib.sha256(task_wire).hexdigest(),
        "files": files,
        "identity": {"uid": os.getuid(), "euid": os.geteuid(),
                     "gid": os.getgid(), "egid": os.getegid()},
    }
    reply["response_sha256"] = hashlib.sha256(DOMAIN + canonical(reply).encode()).hexdigest()
    return reply


def main() -> None:
    if len(sys.argv) != 2:
        raise ValueError("one fixed staged task path required")
    task_path = Path(sys.argv[1])
    sys.stdout.write(canonical(reply_for_directory(task_path.parent)) + "\n")


if __name__ == "__main__":
    main()
