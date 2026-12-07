"""Recheck the pinned local replay and exact persisted negative decision."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import subprocess
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMMIT = "3e236761c70b488fcc40a4f37599493ea1867ff1"
TREE = "5c38c05076a98d000b8bcf5bcf32263d7b434a7d"
FILES = {"312/summary.json", "312/negative.json", "314/summary.json",
         "314/negative.json", "312/negative.sqlite", "314/negative.sqlite", "failed/summary.json"}


def require(value: object, message: str) -> None:
    if not value:
        raise ValueError(message)


def git(*args: str) -> bytes:
    return subprocess.run(  # noqa: S603 -- fixed local Git object inspection
        ["/usr/bin/git", "--no-optional-locks", *args], cwd=ROOT,
        capture_output=True, check=True,
    ).stdout


def verify() -> dict[str, object]:
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    require(manifest["commit"] == COMMIT and manifest["tree"] == TREE
            and git("rev-parse", COMMIT + "^{tree}").decode().strip() == TREE
            and set(manifest["files"]) == FILES, "source identity differs")
    raw = (HERE / "raw.zip").read_bytes()
    require(len(raw) == manifest["archive_bytes"] <= 300_000
            and hashlib.sha256(raw).hexdigest() == manifest["archive_sha256"],
            "archive changed")
    with zipfile.ZipFile(HERE / "raw.zip") as archive:
        names = archive.namelist()
        require(len(names) == len(FILES) and set(names) == FILES,
                "raw inventory differs")
        bodies = {}
        for name in names:
            info = archive.getinfo(name)
            require(info.file_size <= 150_000, "raw member exceeds capacity")
            body = archive.read(info)
            claim = manifest["files"][name]
            require(len(body) == claim["bytes"]
                    and hashlib.sha256(body).hexdigest() == claim["sha256"],
                    "raw member changed")
            bodies[name] = body
    workflow = git("show", COMMIT + ":.github/workflows/laboratory.yml").decode()
    expected = re.findall(
        r"^\s*- run: uv run --frozen --no-editable python "
        r"(assurance/[^ ]+/(?:verify|negative)\.py)$", workflow, re.M,
    )
    require(len(expected) == len(set(expected)) == 99, "workflow inventory differs")
    paths = [name.decode().split("/")[-1] for name in git(
        "ls-tree", "-r", "--name-only", "-z", COMMIT, "--", "src/zero_day"
    ).split(b"\0") if name.endswith(b".py")]
    source_hashes = {
        name: hashlib.sha256(git("show", COMMIT + ":src/zero_day/" + name)).hexdigest()
        for name in paths
    }
    require(len(source_hashes) == len(paths) >= 29, "source inventory differs")
    for abi in ("312", "314"):
        summary = json.loads(bodies[f"{abi}/summary.json"])
        negative = json.loads(bodies[f"{abi}/negative.json"])
        checks = summary["checks"]
        command = summary["negative"]
        require(hashlib.sha256(bodies[f"{abi}/negative.json"]).hexdigest()
                == summary["negative_packet_sha256"],
                "negative packet bytes differ from supervisor receipt")
        ledger_bytes = bodies[f"{abi}/negative.sqlite"]
        ledger_claim = summary["negative_ledger"]
        require(len(ledger_bytes) == ledger_claim["bytes"] <= 16_000_000
                and hashlib.sha256(ledger_bytes).hexdigest() == ledger_claim["sha256"],
                "persisted ledger bytes differ")
        with sqlite3.connect(":memory:") as db:
            db.deserialize(ledger_bytes)
            require(db.execute("PRAGMA quick_check").fetchone() == ("ok",),
                    "persisted ledger integrity differs")
            header = db.execute(
                "SELECT definition,last_seq,last_hash FROM missions "
                "WHERE tenant=? AND mission=?",
                ("laboratory", "synthetic-negative"),
            ).fetchone()
            pending = db.execute("SELECT count(*) FROM pending").fetchone()
            missions = db.execute("SELECT count(*) FROM missions").fetchone()
            rows = db.execute(
                "SELECT seq,event_id,stage,payload,previous_hash,hash FROM events "
                "WHERE tenant=? AND mission=? ORDER BY seq",
                ("laboratory", "synthetic-negative"),
            ).fetchall()
        require(header is not None and pending == (0,) and missions == (1,) and len(rows) == 7
                and header[1] == ledger_claim["events"] == 7
                and header[2] == ledger_claim["last_sha256"],
                "persisted mission header differs")
        prior = "0" * 64
        expected_stages = ["STARTED", "SCOUTED", "SYNTHESIZED", "EXPERIMENTED",
                           "CHALLENGED", "ARBITRATED", "NO_DISCOVERY"]
        for sequence, event_id, stage, payload, previous, observed in rows:
            require(sequence == expected_stages.index(stage) + 1
                    and previous == prior
                    and json.dumps(json.loads(payload), sort_keys=True,
                                   separators=(",", ":"), allow_nan=False) == payload,
                    "persisted mission sequence differs")
            content = json.dumps(["laboratory", "synthetic-negative", header[0],
                                  sequence, event_id, stage, payload, previous],
                                 sort_keys=True, separators=(",", ":"), allow_nan=False)
            require(hashlib.sha256(content.encode()).hexdigest() == observed,
                    "persisted mission hash chain differs")
            prior = observed
        require(prior == header[2] and [row[2] for row in rows] == expected_stages
                == ledger_claim["stages"] == negative["stage_history"]
                and json.loads(rows[-2][3]) == {
                    "outcome": "NO_DISCOVERY",
                    "reason": "No candidate improves on the named baseline.",
                    "selected": None,
                }
                and ledger_claim["arbitrated"] == json.loads(rows[-2][3])
                and negative["reason"] == ledger_claim["arbitrated"]["reason"]
                and json.loads(rows[-1][3]) == {"certification": "HELD"},
                "persisted terminal disposition differs")
        installed = summary["installed"]
        lane = ".venv" if abi == "312" else ".venv314"
        require(installed["editable"] is False
                and installed["files"] == source_hashes
                and installed["package"].endswith(
                    f"/{lane}/lib/python3.{abi[-2:]}/site-packages/zero_day"
                )
                and installed["executable"] == summary["python"]
                and len(installed["executable_sha256"]) == 64,
                "installed wheel identity differs")
        require(summary["state"] == "PASS_BUILDER_ONLY"
                and summary["source_commit"] == COMMIT
                and summary["source_tree"] == TREE
                and summary["expected_verifiers"] == 99
                and summary["certification"] == "HELD"
                and [item["path"] for item in checks] == expected
                and all(item["returncode"] == 0 and item["timed_out"] is False
                        and item["output_within_limit"] is True for item in checks)
                and command["returncode"] == 0
                and command["timed_out"] is False
                and command["output_within_limit"] is True
                and command["argv"][0].endswith(
                    ".venv/bin/python" if abi == "312" else ".venv314/bin/python"
                )
                and command["argv"][command["argv"].index("--database") + 1]
                .endswith(
                    f"local-replay-3e23676-{abi}"
                    f"{'-retry' if abi == '314' else ''}/negative.sqlite"
                )
                and negative["mission_id"] == "synthetic-negative"
                and negative["outcome"] == "NO_DISCOVERY"
                and negative["certification"] == "HELD"
                and negative["qualification"] == "UNQUALIFIED_LABORATORY"
                and negative["synthetic"] is True,
                "local replay result differs")
    failed = json.loads(bodies["failed/summary.json"])
    require(failed["source_commit"] == COMMIT
            and failed["source_tree"] == TREE
            and failed["state"] == "FAILED"
            and failed["error_type"] == "TimeoutExpired"
            and failed["checks"] == []
            and failed["installed"] is None
            and failed["negative"] is None,
            "failed preflight was hidden or rebound")
    return {"state": "VERIFIED_SAME_TEAM", "commit": COMMIT,
            "python312_verifiers": 99, "python314_verifiers": 99,
            "negative_outcomes": 2,
            "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
