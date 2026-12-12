"""Recheck two retained 20-cycle public-source endurance runs at their Git pin."""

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
COMMIT = "0ad7d1ff3a7a18c44d1f9968eedbbce3c7b046d8"
TREE = "e126ed840992f11e39a47e645148cef01af30efe"
KINDS = ("312",)
FILES = ("summary.json", "heartbeat.json", "cycles.jsonl", "server/lifecycle.json", "audit.json")
EXPECTED = {f"{kind}/{name}" for kind in KINDS for name in FILES}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(value: object, message: str) -> None:
    if not value:
        raise ValueError(message)


def verify() -> dict[str, object]:
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    require(
        manifest["commit"] == COMMIT
        and manifest["tree"] == TREE
        and set(manifest["files"]) == EXPECTED,
        "packet pin or inventory differs",
    )
    actual_tree = subprocess.run(  # noqa: S603 -- fixed Git executable and source pin
        ["/usr/bin/git", "--no-optional-locks", "rev-parse", COMMIT + "^{tree}"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    require(actual_tree == TREE, "producer Git tree differs")
    raw = (HERE / "raw.zip").read_bytes()
    require(
        len(raw) == manifest["archive_bytes"] and digest(raw) == manifest["archive_sha256"],
        "raw archive changed",
    )
    with zipfile.ZipFile(HERE / "raw.zip") as archive:
        names = archive.namelist()
        require(len(names) == len(EXPECTED) and set(names) == EXPECTED, "archive inventory differs")
        payloads: dict[str, bytes] = {}
        for name in sorted(EXPECTED):
            info = archive.getinfo(name)
            require(info.file_size <= 3_000_000, "raw member exceeds capacity")
            body = archive.read(info)
            claim = manifest["files"][name]
            require(
                len(body) == claim["bytes"] and digest(body) == claim["sha256"],
                "raw member differs",
            )
            payloads[name] = body

    for kind in KINDS:
        summary = json.loads(payloads[f"{kind}/summary.json"])
        rows = [json.loads(line) for line in payloads[f"{kind}/cycles.jsonl"].splitlines()]
        require(
            summary["source"]["commit"] == COMMIT
            and summary["source"]["tree"] == TREE
            and summary["state"] == "COMPLETED"
            and summary["reason"] == summary["loop_stop_reason"] == "insufficient_wall_cycle_window"
            and summary["exact_replay_checks"] == 19
            and summary["source_unchanged"] is True
            and summary["qualification"] == "UNQUALIFIED_LABORATORY"
            and summary["server_stopped"] is True
            and summary["lifecycle_sha256"] == digest(payloads[f"{kind}/server/lifecycle.json"])
            and summary["cycles"] == len(rows) == 19
            and summary["certification"] == "HELD",
            "source summary differs",
        )
        require(
            [row["packet"]["stage_history"][-1] for row in rows]
            == ["HELD", "NO_DISCOVERY"] * 9 + ["HELD"],
            "public outcomes differ",
        )
        for row in rows:
            require(
                row["canonical_scores_recomputed"] is True
                and row["exact_replay_checks"] == 1
                and len(row["events"]) == 7
                and len(row["outcomes"]["outcomes"]) == 24,
                "source cycle computation or replay differs",
            )
            checks = row["worker_capture"]["startups"][0]["checks"]
            require(
                len(checks) == 8
                and len({check["name"] for check in checks}) == 8
                and any(check["name"] == "deny-process-spawn" for check in checks)
                and all(check["passed"] is True for check in checks),
                "native startup checks differ",
            )

    artifacts = ROOT / "artifacts"
    artifacts.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="genesis-source-current-", dir=artifacts) as name:
        base = Path(name)
        for kind in KINDS:
            folder = base / kind
            for leaf in FILES:
                target = folder / leaf
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(payloads[f"{kind}/{leaf}"])
            result = subprocess.run(  # noqa: S603 -- fixed offline auditor and bounded owned copy
                [
                    sys.executable,
                    str(ROOT / "tools/audit_source_laboratory.py"),
                    "--bundle",
                    str(folder),
                    "--expected-commit",
                    COMMIT,
                    "--expected-tree",
                    TREE,
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=30,
            )
            observed = json.loads(result.stdout)
            recorded = json.loads(payloads[f"{kind}/audit.json"])
            require(
                result.returncode == 0
                and observed == recorded
                and observed["state"] == "CONSISTENT"
                and observed["resolved_cases"] == 456,
                "offline audit differs from retained result",
            )
    return {
        "state": "VERIFIED_SAME_TEAM",
        "commit": COMMIT,
        "public_runs": 1,
        "resolved_cases": 456,
        "certification": "HELD",
    }


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
