"""Verify retained public reviewer transport at the pinned source revision."""

from __future__ import annotations

import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
AEGIS_COMMIT = "7085b69661fb7e83557f74e0a75b74c7ca9e8e6a"
EXPECTED = {
    f"{abi}/{name}"
    for abi in ("312", "314")
    for name in ("reservation.json", "receipt.json", "operator.json")
}


def require(condition: object, message: str) -> None:
    if not condition:
        raise ValueError(message)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify() -> dict[str, object]:
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    commit, tree = manifest["commit"], manifest["tree"]
    require(
        all(
            len(value) == 40 and all(c in "0123456789abcdef" for c in value)
            for value in (commit, tree)
        ),
        "invalid Git identity",
    )
    require(set(manifest["files"]) == EXPECTED, "unexpected inventory")
    observed_tree = subprocess.run(  # noqa: S603 -- fixed local Git, validated pin
        ["/usr/bin/git", "--no-optional-locks", "rev-parse", f"{commit}^{{tree}}"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    require(observed_tree == tree, "Git tree changed")
    raw = (HERE / "raw.zip").read_bytes()
    require(
        len(raw) == manifest["archive_bytes"] and digest(raw) == manifest["archive_sha256"],
        "archive changed",
    )
    with zipfile.ZipFile(HERE / "raw.zip") as archive:
        require(
            len(archive.namelist()) == len(EXPECTED) and set(archive.namelist()) == EXPECTED,
            "archive inventory changed",
        )
        bodies = {}
        for name in EXPECTED:
            info = archive.getinfo(name)
            require(info.file_size <= 100_000, "receipt too large")
            body = archive.read(info)
            item = manifest["files"][name]
            require(
                len(body) == item["bytes"] and digest(body) == item["sha256"], "receipt changed"
            )
            bodies[name] = body
    attempts = set()
    for abi, fixture in (("312", "public-a"), ("314", "public-b")):
        reservation = json.loads(bodies[f"{abi}/reservation.json"])
        receipt = json.loads(bodies[f"{abi}/receipt.json"])
        operator = json.loads(bodies[f"{abi}/operator.json"])
        attempt = reservation["attempt_id"]
        attempts.add(attempt)
        require(
            reservation["state"] == "RESERVED"
            and receipt["attempt_id"] == operator["attempt_id"] == attempt
            and receipt["fixture_id"] == operator["fixture_id"] == fixture
            and receipt["transport_completed"] is True
            and operator["operator_completed"] is True
            and receipt["task_run_calls"] == receipt["scope_probe_calls"] == 1
            and receipt["input_integrity_confirmed"] is True
            and operator["receipt_sha256"] == digest(bodies[f"{abi}/receipt.json"]),
            "transport result changed",
        )
        for value in (receipt, operator):
            require(
                value["model_invocations"] == value["finder_records_emitted"] == 0
                and value["reviewer_activation"] == "UNVERIFIED"
                and value["qualification"] == "HELD",
                "authority overclaim",
            )
        require(
            receipt["source"]["commit"] == AEGIS_COMMIT
            and operator["source_binding"]["source"]["commit"] == commit
            and operator["source_binding"]["source"]["tree"] == tree,
            "source identity changed",
        )
        startup = receipt["startup"]["checks"]
        scope = receipt["scope_control"]["checks"]
        require(
            len(startup) == 9
            and len({item["name"] for item in startup}) == 9
            and all(item["passed"] is True for item in startup)
            and any(item["name"] == "deny-process-spawn" for item in startup),
            "startup control changed",
        )
        require(
            len(scope) == 16
            and scope.get("deny-process-spawn") is True
            and all(value is True for value in scope.values()),
            "actual-scope control changed",
        )
    require(len(attempts) == 2, "attempt identities collide")
    return {
        "state": "VERIFIED_SAME_TEAM",
        "commit": commit,
        "public_transport_attempts": 2,
        "actual_scope_controls_each": 16,
        "reviewer_activation": "UNVERIFIED",
        "certification": "HELD",
    }


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
