"""Check retained public reviewer transport successes and one fail-closed attempt."""

from __future__ import annotations

import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMMIT = "d98fbd4c3fa17d92ee5695e5532a8a404659e704"
TREE = "03a88b4da8ad1850ce8a47eddaab88c26535a8d7"
AEGIS_COMMIT = "7085b69661fb7e83557f74e0a75b74c7ca9e8e6a"
FILES = {
    *(f"{kind}/{name}" for kind in ("312", "314")
      for name in ("reservation.json", "receipt.json", "operator.json")),
    "failed/reservation.json", "failed/failure.json",
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(value: object, message: str) -> None:
    if not value:
        raise ValueError(message)


def verify() -> dict[str, object]:
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    require(manifest["commit"] == COMMIT and manifest["tree"] == TREE
            and set(manifest["files"]) == FILES, "packet source or inventory differs")
    tree = subprocess.run(  # noqa: S603 -- fixed local Git and constant source pin
        ["/usr/bin/git", "--no-optional-locks", "rev-parse", COMMIT + "^{tree}"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.strip()
    require(tree == TREE, "producer Git tree differs")
    raw = (HERE / "raw.zip").read_bytes()
    require(len(raw) == manifest["archive_bytes"] and digest(raw) == manifest["archive_sha256"],
            "archive bytes differ")
    with zipfile.ZipFile(HERE / "raw.zip") as archive:
        require(len(archive.namelist()) == len(FILES)
                and set(archive.namelist()) == FILES, "archive files differ")
        bodies = {}
        for name in sorted(FILES):
            info = archive.getinfo(name)
            require(info.file_size <= 100_000, "receipt exceeds capacity")
            body = archive.read(info)
            claim = manifest["files"][name]
            require(len(body) == claim["bytes"] and digest(body) == claim["sha256"],
                    "receipt bytes changed")
            bodies[name] = body

    identities = set()
    for kind, fixture in (("312", "public-a"), ("314", "public-b")):
        reserved = json.loads(bodies[f"{kind}/reservation.json"])
        receipt = json.loads(bodies[f"{kind}/receipt.json"])
        operator = json.loads(bodies[f"{kind}/operator.json"])
        attempt = reserved["attempt_id"]
        identities.add(attempt)
        require(reserved["state"] == "RESERVED" and receipt["attempt_id"] == attempt
                and operator["attempt_id"] == attempt
                and receipt["fixture_id"] == operator["fixture_id"] == fixture
                and receipt["transport_completed"] is True
                and receipt["task_run_calls"] == 1
                and receipt["scope_probe_calls"] == 1
                and receipt["input_integrity_confirmed"] is True
                and operator["operator_completed"] is True
                and operator["receipt_sha256"] == digest(bodies[f"{kind}/receipt.json"]),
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
                "native startup proof differs")
        require(len(receipt["scope_control"]["checks"]) == 8
                and all(value is True for value in receipt["scope_control"]["checks"].values()),
                "worker scope proof differs")

    reserved = json.loads(bodies["failed/reservation.json"])
    failed = json.loads(bodies["failed/failure.json"])
    require(reserved["attempt_id"] == failed["attempt_id"]
            and failed["attempt_id"] not in identities
            and failed["state"] == "HELD"
            and failed["failed_stage"] == "scope"
            and failed["error_type"] == "SandboxViolation"
            and failed["error"] == "input directory is not read-only"
            and failed["task_run_calls"] == 0
            and failed["transport_completed"] is False
            and "scope_command" not in failed
            and len(failed["startup"]["checks"]) == 9,
            "failed attempt was misclassified or dispatched")
    return {"state": "VERIFIED_SAME_TEAM", "commit": COMMIT,
            "completed_public_transports": 2, "held_predispatch_attempts": 1,
            "reviewer_activation": "UNVERIFIED", "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
