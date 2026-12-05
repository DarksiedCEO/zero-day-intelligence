"""Check the retained 20-attempt public reviewer transport soak at its source pin."""

from __future__ import annotations

import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMMIT = "36d23e49d55fa1b11b396c622cf17abeed4fff6b"
TREE = "2e9d1d7f5ccaab56bd1d7531aa2792f6f3b935a7"
AEGIS = "7085b69661fb7e83557f74e0a75b74c7ca9e8e6a"
NAMES = {"report.json"} | {
    f"{index:02d}/{leaf}"
    for index in range(20)
    for leaf in ("reservation.json", "receipt.json", "operator.json")
}
SCOPE = {
    "authorized-public-read", "deny-answer-read", "deny-credential-read",
    "deny-checkout-read", "deny-aegis-source-read",
    "deny-checkout-write-open", "deny-aegis-source-write-open",
    "deny-input-chmod", "deny-input-write", "deny-input-hardlink",
    "deny-outside-write", "deny-loopback-network",
}


def digest(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def require(value: object, message: str) -> None:
    if not value:
        raise ValueError(message)


def verify() -> dict[str, object]:
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    require(
        manifest["commit"] == COMMIT and manifest["tree"] == TREE
        and set(manifest["files"]) == NAMES,
        "packet source identity differs",
    )
    actual_tree = subprocess.run(  # noqa: S603 -- fixed Git pin
        ["/usr/bin/git", "--no-optional-locks", "rev-parse", COMMIT + "^{tree}"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.strip()
    require(actual_tree == TREE, "producer Git tree differs")
    raw = (HERE / "raw.zip").read_bytes()
    require(
        0 < len(raw) == manifest["archive_bytes"] <= 500_000
        and digest(raw) == manifest["archive_sha256"],
        "archive bytes differ",
    )
    with zipfile.ZipFile(HERE / "raw.zip") as archive:
        names = archive.namelist()
        require(len(names) == len(NAMES) and set(names) == NAMES, "archive inventory differs")
        bodies = {}
        for name in sorted(NAMES):
            info = archive.getinfo(name)
            require(info.file_size <= 100_000, "record capacity exceeded")
            body = archive.read(info)
            claim = manifest["files"][name]
            require(
                len(body) == claim["bytes"] and digest(body) == claim["sha256"],
                "record bytes differ",
            )
            bodies[name] = body
    report = json.loads(bodies["report.json"])
    attempts = report["attempts"]
    require(
        report["source_commit"] == COMMIT
        and report["source_tree"] == TREE
        and len(attempts) == 20
        and 0 < report["elapsed_seconds"] < 600,
        "soak summary differs",
    )
    identities = set()
    for index, item in enumerate(attempts):
        prefix = f"{index:02d}/"
        reservation = json.loads(bodies[prefix + "reservation.json"])
        receipt = json.loads(bodies[prefix + "receipt.json"])
        operator = json.loads(bodies[prefix + "operator.json"])
        fixture = "public-a" if index % 4 < 2 else "public-b"
        lane = ".venv" if index % 2 == 0 else ".venv314"
        attempt = reservation["attempt_id"]
        identities.add(attempt)
        require(
            item["index"] == index and item["fixture"] == fixture and item["lane"] == lane
            and item["exit_code"] == 0
            and item["attempt_id"] == receipt["attempt_id"] == operator["attempt_id"] == attempt
            and item["operator_completed"] is True
            and item["cleanup_confirmed"] is True
            and item["staging_absent"] is True
            and item["model_invocations"] == 0
            and item["qualification"] == "HELD"
            and reservation["state"] == "RESERVED"
            and receipt["transport_completed"] is True
            and receipt["staging_cleanup_confirmed"] is True
            and receipt["task_run_calls"] == receipt["scope_probe_calls"] == 1
            and operator["operator_completed"] is True
            and operator["reservation_sha256"] == item["reservation_sha256"]
            == digest(bodies[prefix + "reservation.json"])
            and operator["receipt_sha256"] == item["receipt_sha256"]
            == digest(bodies[prefix + "receipt.json"])
            and operator["source_binding"]["source"]["commit"] == COMMIT
            and operator["source_binding"]["source"]["tree"] == TREE
            and receipt["source"]["commit"] == AEGIS,
            "source-bound soak attempt differs",
        )
        require(
            len(receipt["startup"]["checks"]) == 9
            and all(check["passed"] is True for check in receipt["startup"]["checks"])
            and set(receipt["scope_control"]["checks"]) == SCOPE
            and all(value is True for value in receipt["scope_control"]["checks"].values()),
            "native isolation controls differ",
        )
    require(len(identities) == 20, "attempt identity repeated")
    return {
        "state": "VERIFIED_SAME_TEAM", "commit": COMMIT,
        "completed_public_transports": 20,
        "model_invocations": 0, "reviewer_activation": "UNVERIFIED",
        "certification": "HELD",
    }


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
