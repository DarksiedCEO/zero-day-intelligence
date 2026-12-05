"""Verify retained six-cycle source laboratory receipts at their producer Git pin."""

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
COMMIT = "85a8e8fc5a30158b0333e1e5ce2a8b099df3d925"
TREE = "036d8b1f8538431bd659ef71580678cf2715c582"
KINDS = ("312", "314")
FILES = ("summary.json", "heartbeat.json", "cycles.jsonl", "server/lifecycle.json",
         "audit.json")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(value: object, message: str) -> None:
    if not value:
        raise ValueError(message)


def verify() -> dict[str, object]:
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    require(manifest["commit"] == COMMIT and manifest["tree"] == TREE,
            "producer Git pin differs")
    tree = subprocess.run(  # noqa: S603 -- fixed local Git and producer pin
        ["/usr/bin/git", "--no-optional-locks", "rev-parse", COMMIT + "^{tree}"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.strip()
    require(tree == TREE, "producer tree differs")
    raw = (HERE / "raw.zip").read_bytes()
    require(len(raw) == manifest["archive_bytes"] and digest(raw) == manifest["archive_sha256"],
            "archive changed")
    expected = {f"{kind}/{name}" for kind in KINDS for name in FILES}
    require(set(manifest["files"]) == expected, "member inventory differs")
    with zipfile.ZipFile(HERE / "raw.zip") as archive:
        require(len(archive.namelist()) == len(expected)
                and set(archive.namelist()) == expected, "archive inventory differs")
        payloads: dict[str, bytes] = {}
        for name in sorted(expected):
            info = archive.getinfo(name)
            require(info.file_size <= 800_000, "member exceeds capacity")
            body = archive.read(info)
            claim = manifest["files"][name]
            require(len(body) == claim["bytes"] and digest(body) == claim["sha256"],
                    "retained bytes differ")
            payloads[name] = body

    artifacts = ROOT / "artifacts"
    artifacts.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="genesis-source-endurance-", dir=artifacts
    ) as directory:
        for kind in KINDS:
            summary = json.loads(payloads[f"{kind}/summary.json"])
            rows = [json.loads(line) for line in payloads[f"{kind}/cycles.jsonl"].splitlines()]
            require(summary["source"]["commit"] == COMMIT
                    and summary["source"]["tree"] == TREE
                    and summary["state"] == "COMPLETED"
                    and summary["reason"] == "cycle_limit"
                    and summary["cycles"] == len(rows) == 6
                    and summary["server_stopped"] is True
                    and summary["certification"] == "HELD",
                    "endurance summary differs")
            require([row["packet"]["stage_history"][-1] for row in rows]
                    == ["HELD", "NO_DISCOVERY"] * 3,
                    "alternating public controls differ")
            for row in rows:
                checks = row["worker_capture"]["startups"][0]["checks"]
                names = [check["name"] for check in checks]
                require(len(checks) == len(set(names)) == 8
                        and "deny-process-spawn" in names
                        and all(check["passed"] is True for check in checks),
                        "native startup proof differs")
            folder = Path(directory) / kind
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
            require(result.returncode == 0 and json.loads(result.stdout)
                    == json.loads(payloads[f"{kind}/audit.json"])
                    and json.loads(result.stdout)["state"] == "CONSISTENT"
                    and json.loads(result.stdout)["resolved_cases"] == 144,
                    "offline endurance audit differs")
    return {"state": "VERIFIED_SAME_TEAM", "commit": COMMIT,
            "python312": "6_controls_144_cases", "python314": "6_controls_144_cases",
            "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
