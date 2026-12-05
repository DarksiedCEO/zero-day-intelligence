"""Check held mode-drift attempts and public transport successes at one pin."""

from __future__ import annotations

import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMMIT = "b8bf003269925fe4074ae9a4c07a44c6dd75acb0"
TREE = "7256c17c87bcc5da130ef2fb8eba42051ac512c9"
AEGIS_COMMIT = "7085b69661fb7e83557f74e0a75b74c7ca9e8e6a"
ATTEMPTS = {
    "initial-312": ("public-a", True),
    "initial-314": ("public-b", False),
    "serial-312": ("public-a", False),
    "serial-314": ("public-b", True),
}
FILES = {f"{name}/{leaf}" for name, (_, success) in ATTEMPTS.items()
         for leaf in (("reservation.json", "receipt.json", "operator.json") if success
                      else ("reservation.json", "failure.json"))}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(value: object, message: str) -> None:
    if not value:
        raise ValueError(message)


def git(path: str) -> bytes:
    return subprocess.run(  # noqa: S603 -- fixed Git command and constant source pin
        ["/usr/bin/git", "--no-optional-locks", "show", COMMIT + ":" + path],
        cwd=ROOT, capture_output=True, check=True,
    ).stdout


def verify() -> dict[str, object]:
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    require(manifest["commit"] == COMMIT and manifest["tree"] == TREE
            and set(manifest["files"]) == FILES, "packet pin or inventory differs")
    tree = subprocess.run(  # noqa: S603 -- fixed Git command and constant source pin
        ["/usr/bin/git", "--no-optional-locks", "rev-parse", COMMIT + "^{tree}"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.strip()
    require(tree == TREE, "producer Git tree differs")
    raw = (HERE / "raw.zip").read_bytes()
    require(len(raw) == manifest["archive_bytes"]
            and digest(raw) == manifest["archive_sha256"], "archive bytes differ")
    with zipfile.ZipFile(HERE / "raw.zip") as archive:
        names = archive.namelist()
        require(len(names) == len(FILES) and set(names) == FILES,
                "archive inventory differs")
        bodies: dict[str, bytes] = {}
        for name in sorted(FILES):
            info = archive.getinfo(name)
            require(info.file_size <= 100_000, "record exceeds capacity")
            body = archive.read(info)
            claim = manifest["files"][name]
            require(len(body) == claim["bytes"] and digest(body) == claim["sha256"],
                    "record bytes differ")
            bodies[name] = body

    attempts: set[str] = set()
    tool_names = (
        "reviewer_transport.py", "reviewer_capsule.py",
        "reviewer_transport_worker.py", "reviewer_transport_scope_probe.py",
    )
    expected_tools = {name: digest(git("tools/" + name)) for name in tool_names}
    expected_isolation = digest(git("src/zero_day/isolation.py"))
    for name, (fixture, success) in ATTEMPTS.items():
        prefix = name + "/"
        reservation = json.loads(bodies[prefix + "reservation.json"])
        record = json.loads(bodies[prefix + ("receipt.json" if success else "failure.json")])
        attempt = reservation["attempt_id"]
        attempts.add(attempt)
        require(reservation["state"] == "RESERVED"
                and record["attempt_id"] == attempt
                and record["fixture_id"] == fixture
                and record["source"]["commit"] == AEGIS_COMMIT
                and record["owner"]["tools"] == expected_tools
                and record["owner"]["isolation_source_sha256"] == expected_isolation,
                "source-bound attempt differs")
        require(record["model_invocations"] == 0
                and record["reviewer_activation"] == "UNVERIFIED"
                and record["qualification"] == "HELD"
                and record["finder_records_emitted"] == 0,
                "attempt overclaims reviewer authority")
        checks = record["startup"]["checks"]
        require(len(checks) == 9 and all(check["passed"] is True for check in checks),
                "startup control differs")
        if success:
            operator = json.loads(bodies[prefix + "operator.json"])
            require(record["transport_completed"] is True
                    and record["task_run_calls"] == 1
                    and operator["operator_completed"] is True
                    and operator["receipt_sha256"] == digest(bodies[prefix + "receipt.json"])
                    and operator["source_binding"]["source"]["commit"] == COMMIT
                    and operator["source_binding"]["source"]["tree"] == TREE,
                    "successful transport differs")
        else:
            require(record["state"] == "HELD"
                    and record["transport_completed"] is False
                    and record["failed_stage"] == "scope"
                    and record["error_type"] == "SandboxViolation"
                    and record["error"] == "input directory is not read-only (mode=0o700)"
                    and record["task_run_calls"] == 0
                    and "task_command" not in record
                    and "scope_control" not in record,
                    "failed attempt was dispatched or misclassified")
            if name == "initial-314":
                require("scope_command" not in record
                        and record.get("scope_probe_calls") is None,
                        "initial mode drift unexpectedly launched scope probe")
            else:
                scope = record["scope_command"]
                require(record["scope_probe_calls"] == 1
                        and scope["result"]["returncode"] == 0
                        and scope["result"]["stderr"] == "",
                        "post-scope mode drift record differs")
    require(len(attempts) == 4, "attempt identity repeated")
    return {"state": "VERIFIED_SAME_TEAM", "commit": COMMIT,
            "public_successes": 2, "held_before_task_attempts": 2,
            "reviewer_activation": "UNVERIFIED", "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
