"""Recheck source-bound reviewer process identity controls."""

from __future__ import annotations

import hashlib
import json
import stat
import subprocess
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
# The receipts record the producer checkout, not the later verifier checkout.
# Keep its exact historical path fixed while Git tree validation uses ROOT.
PRODUCER_ROOT = Path("/Users/andrelove/Documents/ChatGPT/Z Best Media V2/zero-day-intelligence")
COMMIT = "b5c2f4666d1fb732625fdfb459667487f442fc64"
TREE = "346f74eba328c85074c95f146ebc789889bdb141"
AEGIS = "7085b69661fb7e83557f74e0a75b74c7ca9e8e6a"
AEGIS_TREE = "9c34548e3c5e2c9e4c7c0d8f1b4518f28f4ef784"
CASES = (("312-a", "public-a"), ("312-b", "public-b"), ("314-a", "public-a"), ("314-b", "public-b"))
NAMES = ("reservation.json", "receipt.json", "operator.json")
EXPECTED = {f"{case}/{name}" for case, _ in CASES for name in NAMES}
RECEIPT_FIELDS = {
    "attempt_id", "elapsed_before_publication_seconds", "execution_kind",
    "finder_records_emitted", "fixture_id", "format_version",
    "input_integrity_confirmed", "input_manifest", "model_invocations",
    "observed_before_publication_utc", "owner", "policy", "qualification",
    "reviewer_activation", "scope_command", "scope_control", "scope_probe_calls",
    "source", "staging_cleanup_confirmed", "started_utc", "startup",
    "startup_returned", "task_command", "task_response", "task_run_calls",
    "transport_completed",
}
SCOPE = {
    "authorized-public-read", "deny-answer-read", "deny-credential-read",
    "deny-checkout-read", "deny-aegis-source-read",
    "deny-checkout-write-open", "deny-aegis-source-write-open",
    "authorized-scratch-symlinks", "deny-checkout-symlink-write-open",
    "deny-aegis-symlink-read", "deny-input-chmod",
    "deny-input-write", "deny-input-hardlink", "deny-outside-write",
    "deny-loopback-network",
}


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

    identities: set[str] = set()
    for case, fixture in CASES:
        prefix = case + "/"
        reserved = json.loads(bodies[prefix + "reservation.json"])
        receipt = json.loads(bodies[prefix + "receipt.json"])
        operator = json.loads(bodies[prefix + "operator.json"])
        attempt = reserved["attempt_id"]
        identities.add(attempt)
        require(
            set(receipt) == RECEIPT_FIELDS
            and receipt["source"]["repository"].endswith("/aegis-assurance-source")
            and reserved["state"] == "RESERVED"
            and receipt["attempt_id"] == operator["attempt_id"] == attempt
            and receipt["fixture_id"] == operator["fixture_id"] == fixture
            and receipt["transport_completed"] is True
            and receipt["task_run_calls"] == receipt["scope_probe_calls"] == 1
            and receipt["input_integrity_confirmed"] is True
            and receipt["staging_cleanup_confirmed"] is True
            and operator["operator_completed"] is True
            and operator["receipt_sha256"] == digest(bodies[prefix + "receipt.json"])
            and operator["reservation_sha256"] == digest(bodies[prefix + "reservation.json"]),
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
            and receipt["source"]["tree"] == AEGIS_TREE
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
        identity = receipt["scope_control"]["identity"]
        require(
            type(identity) is dict
            and set(identity) == {"uid", "euid", "gid", "egid"}
            and all(type(value) is int for value in identity.values())
            and identity == receipt["owner"]["identity"],
            "scope process identity differs",
        )
        scope = receipt["scope_control"]["checks"]
        public_aegis = str(Path(receipt["source"]["repository"]) / "crew/CREW.md")
        executable = Path(operator["source_binding"]["installed"]["executable"])
        producer_doc = str(PRODUCER_ROOT / "docs/GENESIS_MISSION.md")
        require(
            set(scope) == SCOPE
            and scope["deny-checkout-read"] is True
            and scope["deny-aegis-source-read"] is True
            and scope["deny-checkout-write-open"] is True
            and scope["deny-aegis-source-write-open"] is True
            and scope["authorized-scratch-symlinks"] is True
            and scope["deny-checkout-symlink-write-open"] is True
            and scope["deny-aegis-symlink-read"] is True
            and all(value is True for value in scope.values())
            and executable.is_absolute()
            and executable.parent.name == "bin"
            and executable.parent.parent.name in {".venv", ".venv314"}
            and executable.parent.parent.parent == PRODUCER_ROOT
            and receipt["scope_command"]["argv"][0] == str(executable)
            and receipt["policy"]["write_open_host_baselines"] == [producer_doc, public_aegis]
            and receipt["scope_command"]["argv"][7] == producer_doc
            and receipt["policy"]["excluded_aegis_source_read_probe"] == public_aegis
            and receipt["scope_command"]["argv"][8] == public_aegis
            and public_aegis not in receipt["scope_command"]["read_roots"],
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
