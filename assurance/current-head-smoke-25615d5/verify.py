"""Recheck retained public-synthetic CLI packets and SQLite histories."""

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

from zero_day.ledger import Ledger

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def git_blob(commit: str, path: str) -> bytes:
    require(len(commit) == 40 and all(c in "0123456789abcdef" for c in commit)
            and path.startswith("src/zero_day/") and ".." not in Path(path).parts,
            "invalid source reference")
    return subprocess.run(  # noqa: S603 -- fixed Git binary and validated object
        ["/usr/bin/git", "show", f"{commit}:{path}"], cwd=ROOT,
        capture_output=True, check=True).stdout


def verify() -> dict[str, Any]:
    manifest = json.loads((HERE / "manifest.json").read_text())
    commit = manifest["commit"]
    tree = subprocess.run(  # noqa: S603 -- fixed Git binary and validated pin
        ["/usr/bin/git", "rev-parse", f"{commit}^{{tree}}"], cwd=ROOT,
        capture_output=True, text=True, check=True).stdout.strip()
    require(tree == manifest["tree"], "Git tree changed")
    sources = manifest["source_hashes"]
    require(len(sources) == 28, "runtime source inventory changed")
    for name, expected in sources.items():
        require(digest(git_blob(commit, name)) == expected, "runtime source hash changed")
    for fixture, expected_outcome in (("positive", "HELD"),
                                      ("negative", "NO_DISCOVERY")):
        files = manifest["fixtures"][fixture]
        packet_path = HERE / "raw" / f"{fixture}.json"
        database_path = HERE / "raw" / f"{fixture}.sqlite"
        for path, record in ((packet_path, files["packet"]),
                             (database_path, files["database"])):
            require(path.stat().st_size == record["bytes"] and
                    digest(path.read_bytes()) == record["sha256"],
                    "retained raw artifact changed")
        packet = json.loads(packet_path.read_text())
        require(packet["outcome"] == expected_outcome and
                packet["certification"] == "HELD" and
                packet["qualification"] == "UNQUALIFIED_LABORATORY" and
                packet["synthetic"] is True and
                packet["persistence_backend"] == "sqlite-laboratory" and
                packet["stage_history"][-1] == expected_outcome,
                "public fixture disposition changed")
        history = Ledger(database_path).history(packet["tenant_id"],
                                                packet["mission_id"])
        require(len(history) == 7 and
                [event.stage.value for event in history] == packet["stage_history"] and
                history[-1].sha256 == packet["ledger_head_sha256"],
                "SQLite history does not match packet")
    return {"state": "VERIFIED_SAME_TEAM", "fixtures": 2,
            "positive": "HELD", "negative": "NO_DISCOVERY",
            "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
