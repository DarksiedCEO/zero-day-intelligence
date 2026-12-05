"""Recheck public reviewer transport after moving ephemeral staging off the worktree."""

from __future__ import annotations

import hashlib
import json
import stat
import subprocess
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMMIT = "634aaf8fe167346a2b4d2115b0f7132e06f6859b"
TREE = "622cf0837846875f5c069734d3de02dc216cbf53"
PRIOR = "0ae86f638281ba5f29ec9428c1214fccf3ca26a4"
AEGIS = "7085b69661fb7e83557f74e0a75b74c7ca9e8e6a"
CASES = (("312-a", "public-a"), ("312-b", "public-b"), ("314-a", "public-a"), ("314-b", "public-b"))
NAMES = ("reservation.json", "receipt.json", "operator.json")
EXPECTED = {f"{case}/{name}" for case, _ in CASES for name in NAMES} | {"prior/failure.json"}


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
        and manifest["prior_commit"] == PRIOR
        and set(manifest["files"]) == EXPECTED,
        "packet identity differs",
    )
    actual = subprocess.run(  # noqa: S603 -- fixed local Git and source pin
        ["/usr/bin/git", "--no-optional-locks", "rev-parse", COMMIT + "^{tree}"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    require(actual == TREE, "producer Git tree differs")
    raw = (HERE / "raw.zip").read_bytes()
    require(
        len(raw) == manifest["archive_bytes"] <= 100_000
        and digest(raw) == manifest["archive_sha256"],
        "archive bytes differ",
    )
    with zipfile.ZipFile(HERE / "raw.zip") as archive:
        names = archive.namelist()
        require(len(names) == len(EXPECTED) and set(names) == EXPECTED, "archive inventory differs")
        bodies: dict[str, bytes] = {}
        for name in sorted(EXPECTED):
            info = archive.getinfo(name)
            require(info.file_size <= 100_000, "receipt exceeds capacity")
            body = archive.read(info)
            claim = manifest["files"][name]
            require(
                len(body) == claim["bytes"] and digest(body) == claim["sha256"],
                "receipt bytes changed",
            )
            bodies[name] = body

    prior = json.loads(bodies["prior/failure.json"])
    require(
        prior["state"] == "HELD"
        and prior["failed_stage"] == "scope"
        and prior["task_run_calls"] == 0
        and prior["error"] == "input directory is not read-only (mode=0o700)",
        "prior fail-closed mode drift differs",
    )
    identities: set[str] = set()
    for case, fixture in CASES:
        prefix = case + "/"
        reserved = json.loads(bodies[prefix + "reservation.json"])
        receipt = json.loads(bodies[prefix + "receipt.json"])
        operator = json.loads(bodies[prefix + "operator.json"])
        attempt = reserved["attempt_id"]
        identities.add(attempt)
        require(
            reserved["state"] == "RESERVED"
            and receipt["attempt_id"] == operator["attempt_id"] == attempt
            and receipt["fixture_id"] == operator["fixture_id"] == fixture
            and receipt["transport_completed"] is True
            and receipt["task_run_calls"] == receipt["scope_probe_calls"] == 1
            and receipt["input_integrity_confirmed"] is True
            and operator["operator_completed"] is True
            and operator["receipt_sha256"] == digest(bodies[prefix + "receipt.json"]),
            "source-bound transport receipt differs",
        )
        for value in (receipt, operator):
            require(
                value["model_invocations"] == 0
                and value["reviewer_activation"] == "UNVERIFIED"
                and value["qualification"] == "HELD"
                and value["finder_records_emitted"] == 0,
                "transport overclaims reviewer authority",
            )
        require(
            receipt["source"]["commit"] == AEGIS
            and operator["source_binding"]["source"]["commit"] == COMMIT
            and operator["source_binding"]["source"]["tree"] == TREE,
            "source identity differs",
        )
        read = Path(receipt["policy"]["explicit_read_roots"][0])
        write = Path(receipt["policy"]["write_root"])
        require(
            read.name == "inputs"
            and write.name == "scratch"
            and read.parent == write.parent
            and read.parent.parent == Path("/private/tmp")
            and read.parent.name.startswith("genesis-reviewer-")
            and stat.S_IMODE(receipt["input_manifest"]["directory"][2]) == 0o500,
            "private staging identity or read-only mode differs",
        )
        checks = receipt["startup"]["checks"]
        require(
            len(checks) == 9
            and len({c["name"] for c in checks}) == 9
            and any(c["name"] == "deny-process-spawn" for c in checks)
            and all(c["passed"] is True for c in checks),
            "startup proof differs",
        )
        scope = receipt["scope_control"]["checks"]
        require(
            len(scope) == 8 and all(value is True for value in scope.values()),
            "worker scope proof differs",
        )
    require(len(identities) == 4, "attempt identity repeated")
    return {
        "state": "VERIFIED_SAME_TEAM",
        "commit": COMMIT,
        "completed_public_transports": 4,
        "reviewer_activation": "UNVERIFIED",
        "certification": "HELD",
    }


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
