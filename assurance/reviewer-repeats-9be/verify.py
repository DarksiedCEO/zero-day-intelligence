"""Recheck ten exact-pin, public deterministic reviewer transport attempts."""

from __future__ import annotations

import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMMIT = "9be0412add12fbad93482b60c9f030080d0890fd"
TREE = "6e7d32509d477a6284ceea9da1a1ca1590e0b831"
AEGIS_COMMIT = "7085b69661fb7e83557f74e0a75b74c7ca9e8e6a"
NAMES = ("reservation.json", "receipt.json", "operator.json")
EXPECTED = {f"attempt-{i:02d}-{312 if i % 2 == 0 else 314}/{name}"
            for i in range(10) for name in NAMES}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(value: object, message: str) -> None:
    if not value:
        raise ValueError(message)


def verify() -> dict[str, object]:
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    require(manifest["commit"] == COMMIT and manifest["tree"] == TREE
            and set(manifest["files"]) == EXPECTED, "packet identity or inventory differs")
    actual_tree = subprocess.run(  # noqa: S603 -- fixed Git executable and source pin
        ["/usr/bin/git", "--no-optional-locks", "rev-parse", COMMIT + "^{tree}"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.strip()
    require(actual_tree == TREE, "producer Git tree differs")
    raw = (HERE / "raw.zip").read_bytes()
    require(len(raw) == manifest["archive_bytes"]
            and digest(raw) == manifest["archive_sha256"], "archive bytes differ")
    with zipfile.ZipFile(HERE / "raw.zip") as archive:
        names = archive.namelist()
        require(len(names) == len(EXPECTED) and set(names) == EXPECTED,
                "archive inventory differs")
        bodies: dict[str, bytes] = {}
        for name in sorted(EXPECTED):
            info = archive.getinfo(name)
            require(info.file_size <= 100_000, "receipt exceeds capacity")
            body = archive.read(info)
            claim = manifest["files"][name]
            require(len(body) == claim["bytes"] and digest(body) == claim["sha256"],
                    "receipt bytes changed")
            bodies[name] = body

    identities: set[str] = set()
    for i in range(10):
        version = 312 if i % 2 == 0 else 314
        fixture = "public-a" if i % 2 == 0 else "public-b"
        prefix = f"attempt-{i:02d}-{version}/"
        reserved = json.loads(bodies[prefix + "reservation.json"])
        receipt = json.loads(bodies[prefix + "receipt.json"])
        operator = json.loads(bodies[prefix + "operator.json"])
        attempt = reserved["attempt_id"]
        identities.add(attempt)
        require(reserved["state"] == "RESERVED"
                and receipt["attempt_id"] == operator["attempt_id"] == attempt
                and receipt["fixture_id"] == operator["fixture_id"] == fixture
                and receipt["transport_completed"] is True
                and receipt["task_run_calls"] == receipt["scope_probe_calls"] == 1
                and receipt["input_integrity_confirmed"] is True
                and operator["operator_completed"] is True
                and operator["receipt_sha256"] == digest(bodies[prefix + "receipt.json"]),
                "source-bound transport receipt differs")
        for value in (receipt, operator):
            require(value["model_invocations"] == 0
                    and value["reviewer_activation"] == "UNVERIFIED"
                    and value["qualification"] == "HELD"
                    and value["finder_records_emitted"] == 0,
                    "transport overclaims reviewer authority")
        require(receipt["source"]["commit"] == AEGIS_COMMIT
                and operator["source_binding"]["source"]["commit"] == COMMIT
                and operator["source_binding"]["source"]["tree"] == TREE,
                "source identity differs")
        checks = receipt["startup"]["checks"]
        require(len(checks) == 9
                and len({check["name"] for check in checks}) == 9
                and any(check["name"] == "deny-process-spawn" for check in checks)
                and all(check["passed"] is True for check in checks),
                "startup proof differs")
        scope = receipt["scope_control"]["checks"]
        require(len(scope) == 8 and all(value is True for value in scope.values()),
                "worker scope proof differs")
    require(len(identities) == 10, "attempt identity repeated")
    return {"state": "VERIFIED_SAME_TEAM", "commit": COMMIT,
            "completed_public_transports": 10, "reviewer_activation": "UNVERIFIED",
            "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
