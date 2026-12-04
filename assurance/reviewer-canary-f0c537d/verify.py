"""Check retained source-bound public reviewer transport canaries."""

import hashlib
import json
import subprocess
import zipfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DOMAIN = b"genesis-reviewer-transport-v1\0"

SCOPE = frozenset({
    "authorized-public-read", "deny-answer-read", "deny-credential-read",
    "deny-input-chmod", "deny-input-write", "deny-input-hardlink",
    "deny-outside-write", "deny-loopback-network",
})


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("ascii")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def git_blob(commit: str, path: str) -> bytes:
    require(len(commit) == 40 and all(c in "0123456789abcdef" for c in commit)
            and not Path(path).is_absolute() and ".." not in Path(path).parts,
            "invalid Git reference")
    return subprocess.run(  # noqa: S603 -- fixed Git executable and checked path
        ["/usr/bin/git", "show", f"{commit}:{path}"], cwd=ROOT,
        capture_output=True, check=True).stdout


def verify() -> dict[str, Any]:
    manifest = json.loads((HERE / "manifest.json").read_text())
    commit, tree = manifest["commit"], manifest["tree"]
    actual_tree = subprocess.run(  # noqa: S603 -- fixed Git executable and checked pin
        ["/usr/bin/git", "rev-parse", f"{commit}^{{tree}}"], cwd=ROOT,
        capture_output=True, text=True, check=True).stdout.strip()
    require(actual_tree == tree, "Git tree differs from pin")
    archive_path = HERE / "raw.zip"
    require(archive_path.stat().st_size == manifest["archive_bytes"] and
            digest(archive_path.read_bytes()) == manifest["archive_sha256"],
            "archive identity differs")
    files = manifest["files"]
    require(len(files) == 24, "retained file count differs")
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)) and set(names) == set(files),
                "archive names differ")
        for name in names:
            require(not Path(name).is_absolute() and ".." not in Path(name).parts
                    and not name.endswith("/"), "unsafe archive path")
            raw = archive.read(name)
            require(len(raw) == files[name]["bytes"] and
                    digest(raw) == files[name]["sha256"], "raw artifact changed")
        task_hashes = set()
        for fixture in ("public-a", "public-b"):
            prefix = fixture + "/"
            receipt_bytes = archive.read(prefix + "receipt.json")
            receipt = json.loads(receipt_bytes)
            operator = json.loads(archive.read(prefix + "operator.json"))
            task_bytes = archive.read(prefix + "inputs/task.json")
            task = json.loads(task_bytes)
            require(task_bytes == canonical(task) + b"\n" and
                    task["aegis_commit"] == manifest["aegis_commit"] and
                    task["aegis_tree"] == manifest["aegis_tree"] and
                    task["fixture_id"] == fixture and
                    task["purpose"] == "PINNED_DEFINITION_TRANSPORT_CANARY",
                    "task identity differs")
            expected_files = []
            for name in ("definition.md", "finder-contract.md", "guardrails.md",
                         "public-input.txt"):
                body = archive.read(prefix + "inputs/" + name)
                expected_files.append({"name": name, "bytes": len(body),
                                       "sha256": digest(body)})
            require(task["files"] == expected_files and
                    task["worker_sha256"] ==
                    digest(archive.read(prefix + "inputs/reader.py")),
                    "task input binding differs")
            require(receipt["fixture_id"] == fixture and
                    receipt["transport_completed"] is True and
                    receipt["input_integrity_confirmed"] is True and
                    receipt["scope_probe_calls"] == receipt["task_run_calls"] == 1 and
                    receipt["model_invocations"] == 0 and
                    receipt["reviewer_activation"] == "UNVERIFIED" and
                    receipt["qualification"] == "HELD" and
                    receipt["finder_records_emitted"] == 0,
                    "transport claim differs")
            require(receipt["policy"]["backend"] == "macos-seatbelt" and
                    receipt["policy"]["version"] == 2 and
                    receipt["task_command"]["result"]["returncode"] == 0 and
                    receipt["scope_command"]["result"]["returncode"] == 0,
                    "native process receipt differs")
            startup = receipt["startup_returned"]["checks"]
            require(len(startup) == 8 and all(item["passed"] is True for item in startup),
                    "startup controls differ")
            scope = receipt["scope_control"]["checks"]
            require(set(scope) == SCOPE and all(value is True for value in scope.values()),
                    "task-scope controls differ")
            stdout = receipt["task_command"]["result"]["stdout"]
            reply = json.loads(stdout)
            preimage = canonical({key: value for key, value in reply.items()
                                  if key != "response_sha256"})
            require(stdout.encode("ascii") == canonical(reply) + b"\n" and
                    reply["response_sha256"] == digest(DOMAIN + preimage) and
                    reply["task_sha256"] == digest(task_bytes) and
                    reply["files"] == task["files"] and
                    reply == receipt["task_response"] and
                    task["attempt_id"] == receipt["attempt_id"] == reply["attempt_id"],
                    "task-bound response differs")
            task_hashes.add(reply["task_sha256"])
            source = operator["source_binding"]["source"]
            installed = operator["source_binding"]["installed"]
            require(source["commit"] == commit and source["tree"] == tree and
                    len(source["files"]) >= 100 and len(installed["files"]) == 28 and
                    all(installed["files"][name] == source["files"]["src/zero_day/" + name]
                        for name in installed["files"]),
                    "source or installed binding differs")
            for name, expected in source["files"].items():
                require(digest(git_blob(commit, name)) == expected,
                        "pinned source blob differs")
            require(operator["receipt_sha256"] == digest(receipt_bytes) and
                    operator["operator_completed"] is True and
                    operator["model_invocations"] == 0 and
                    operator["reviewer_activation"] == "UNVERIFIED" and
                    operator["qualification"] == "HELD" and
                    operator["finder_records_emitted"] == 0,
                    "operator claim differs")
        require(len(task_hashes) == 2, "public inputs did not produce distinct tasks")
    return {"state": "VERIFIED_SAME_TEAM", "fixtures": 2,
            "scope_controls_per_fixture": 8, "model_invocations": 0,
            "reviewer_activation": "UNVERIFIED", "qualification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
