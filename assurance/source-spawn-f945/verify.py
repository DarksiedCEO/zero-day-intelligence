"""Recheck retained unsigned source runs and the rewrapped missing-proof control."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMMIT = "f94573f821be3c44f72d6d922f09dc3f15b3faac"
TREE = "a58630f3b81951a9a55348f7705f3383b9cd2038"
KINDS = ("312", "314", "negative")
FILES = ("summary.json", "heartbeat.json", "cycles.jsonl", "server/lifecycle.json",
         "audit.json")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(value: object, message: str) -> None:
    if not value:
        raise ValueError(message)


def read_json(data: bytes) -> object:
    return json.loads(data)


def verify() -> dict[str, object]:
    manifest = read_json((HERE / "manifest.json").read_bytes())
    require(isinstance(manifest, dict) and manifest["commit"] == COMMIT
            and manifest["tree"] == TREE, "source pin differs")
    tree = subprocess.run(  # noqa: S603 -- fixed local Git and constant source pin
        ["/usr/bin/git", "--no-optional-locks", "rev-parse", COMMIT + "^{tree}"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.strip()
    require(tree == TREE, "Git source tree differs")
    raw = (HERE / "raw.zip").read_bytes()
    require(len(raw) == manifest["archive_bytes"] and digest(raw) == manifest["archive_sha256"],
            "raw archive changed")
    expected = {f"{kind}/{name}" for kind in KINDS for name in FILES}
    require(set(manifest["files"]) == expected, "raw member inventory differs")
    with zipfile.ZipFile(HERE / "raw.zip") as archive:
        require(len(archive.namelist()) == len(expected)
                and set(archive.namelist()) == expected, "archive member inventory differs")
        payloads: dict[str, bytes] = {}
        for name in sorted(expected):
            info = archive.getinfo(name)
            require(info.file_size <= 400_000, "raw member exceeds capacity")
            data = archive.read(info)
            claim = manifest["files"][name]
            require(len(data) == claim["bytes"] and digest(data) == claim["sha256"],
                    "raw member changed")
            payloads[name] = data

    rows = {kind: [read_json(line) for line in payloads[f"{kind}/cycles.jsonl"].splitlines()]
            for kind in KINDS}
    for kind in KINDS:
        summary = read_json(payloads[f"{kind}/summary.json"])
        require(summary["source"]["commit"] == COMMIT and summary["source"]["tree"] == TREE
                and summary["state"] == "COMPLETED" and summary["cycles"] == 2
                and summary["certification"] == "HELD" and len(rows[kind]) == 2,
                "source run summary differs")
        checks = rows[kind][0]["worker_capture"]["startups"][0]["checks"]
        names = [check["name"] for check in checks]
        require(len(names) == (7 if kind == "negative" else 8)
                and len(names) == len(set(names))
                and all(check["passed"] is True for check in checks),
                "startup controls differ")
        require(("deny-process-spawn" in names) == (kind != "negative"),
                "spawn proof classification differs")
        require([row["packet"]["stage_history"][-1] for row in rows[kind]]
                == ["HELD", "NO_DISCOVERY"], "public control outcomes differ")

    original = rows["312"]
    rewritten = rows["negative"]
    original_checks = original[0]["worker_capture"]["startups"][0]["checks"]
    rewritten[0]["worker_capture"]["startups"][0]["checks"] = original_checks
    require(rewritten == original, "negative changed more than one startup check")
    require(payloads["negative/server/lifecycle.json"] == payloads["312/server/lifecycle.json"],
            "negative lifecycle differs")

    artifacts = ROOT / "artifacts"
    artifacts.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="genesis-source-proof-", dir=artifacts
    ) as directory:
        base = Path(directory)
        for kind in KINDS:
            folder = base / kind
            for name in FILES:
                destination = folder / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(payloads[f"{kind}/{name}"])
            result = subprocess.run(  # noqa: S603 -- fixed local auditor and bounded archive path
                [sys.executable, str(ROOT / "tools/audit_source_laboratory.py"),
                 "--bundle", str(folder), "--expected-commit", COMMIT,
                 "--expected-tree", TREE],
                cwd=ROOT, capture_output=True, text=True, timeout=30,
            )
            observed = read_json(result.stdout.encode())
            recorded = read_json(payloads[f"{kind}/audit.json"])
            require(observed == recorded, "offline audit differs from retained result")
            if kind == "negative":
                require(result.returncode == 1 and observed == {
                    "state": "INCONSISTENT", "error": {"stage": "cycle", "cycle_ordinal": 1}},
                    "missing-proof negative control was accepted")
            else:
                require(result.returncode == 0 and observed["state"] == "CONSISTENT"
                        and observed["resolved_cases"] == 48,
                        "public source control was rejected")
    return {"state": "VERIFIED_SAME_TEAM", "commit": COMMIT,
            "positive_controls": 2, "negative_controls": 1,
            "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
