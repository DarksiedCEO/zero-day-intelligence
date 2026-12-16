"""Pinned offline transport operator. No model, specialist, finding or verdict authority."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import verify_laboratory as verification  # noqa: E402
from reviewer_capsule import (  # noqa: E402
    MAX_STAGED_BYTES,
    SCOPE_NAMES,
    OwnedOutput,
    _read_at,
    _utc,
    run_capsule,
)
from reviewer_transport import (  # noqa: E402
    AEGIS_COMMIT,
    AEGIS_TREE,
    FIXTURES,
    _not_integer,
    _pairs,
    canonical,
    digest,
)

from zero_day.isolation import SandboxRunner  # noqa: E402

INNER_SUCCESS_FIELDS = frozenset({
    "attempt_id", "elapsed_before_publication_seconds", "execution_kind",
    "finder_records_emitted", "fixture_id", "format_version",
    "input_integrity_confirmed", "input_manifest", "model_invocations",
    "observed_before_publication_utc", "owner", "policy", "qualification",
    "reviewer_activation", "scope_command", "scope_control", "scope_probe_calls",
    "source", "staging_cleanup_confirmed", "started_utc", "startup",
    "startup_returned", "task_command", "task_response", "task_run_calls",
    "transport_completed",
})


def _preflight(deadline: float) -> dict[str, Any]:
    prefix = Path(sys.prefix)
    if prefix not in (ROOT / ".venv", ROOT / ".venv314"):
        raise ValueError("run with this checkout's .venv or .venv314 interpreter")
    python = verification.interpreter(prefix.name)
    if Path(sys.executable).resolve() != python.resolve():
        raise ValueError("selected interpreter identity differs")
    source = verification.source_inputs(deadline)
    installed = verification.check_installed(
        python, verification.selected_environment(verification.Options()), deadline,
    )
    return {"source": source, "installed": installed}


def _require_inner_success(receipt: object, fixture_id: str, repository: Path) -> None:
    """An inner returned object cannot turn a failed canary into operator success."""
    if type(receipt) is not dict:
        raise ValueError("complete held transport receipt required")
    record = receipt
    scope = record.get("scope_control")
    checks = scope.get("checks") if type(scope) is dict else None
    scope_identity = scope.get("identity") if type(scope) is dict else None
    owner = record.get("owner")
    owner_identity = owner.get("identity") if type(owner) is dict else None
    startup = record.get("startup")
    native = startup.get("checks") if type(startup) is dict else None
    native_names = (
        {item["name"] for item in native}
        if type(native) is list
        and all(type(item) is dict and type(item.get("name")) is str for item in native)
        else set()
    )
    source = record.get("source")
    commands = (record.get("scope_command"), record.get("task_command"))
    if not (
        set(record) == INNER_SUCCESS_FIELDS
        and type(record.get("format_version")) is int
        and record.get("format_version") == 1
        and record.get("execution_kind") == "DETERMINISTIC_TRANSPORT_CANARY"
        and record.get("transport_completed") is True
        and record.get("staging_cleanup_confirmed") is True
        and record.get("input_integrity_confirmed") is True
        and type(record.get("task_run_calls")) is int
        and record.get("task_run_calls") == 1
        and type(record.get("scope_probe_calls")) is int
        and record.get("scope_probe_calls") == 1
        and record.get("fixture_id") == fixture_id
        and type(record.get("model_invocations")) is int
        and record.get("model_invocations") == 0
        and record.get("reviewer_activation") == "UNVERIFIED"
        and record.get("qualification") == "HELD"
        and type(record.get("finder_records_emitted")) is int
        and record.get("finder_records_emitted") == 0
        and type(checks) is dict
        and set(checks) == SCOPE_NAMES
        and all(value is True for value in checks.values())
        and type(scope_identity) is dict
        and set(scope_identity) == {"uid", "euid", "gid", "egid"}
        and all(type(value) is int for value in scope_identity.values())
        and scope_identity == owner_identity
        and type(startup) is dict
        and type(native) is list
        and startup.get("backend") == "macos-seatbelt"
        and len(native) == 10
        and len(native_names) == 10
        and {
            "authorized-execution", "deny-parent-process-environment",
            "deny-process-spawn", "deny-outside-write", "deny-loopback-network",
            "deny-unix-socket",
        } <= native_names
        and sum(name.startswith("deny-read:") for name in native_names) == 4
        and all(type(item) is dict and item.get("passed") is True for item in native)
        and type(source) is dict
        and source.get("commit") == AEGIS_COMMIT
        and source.get("tree") == AEGIS_TREE
        and source.get("repository") == str(repository.absolute())
        and all(
            type(command) is dict
            and type(command.get("result")) is dict
            and type(command["result"].get("returncode")) is int
            and command["result"]["returncode"] == 0
            and command["result"].get("stderr") == ""
            for command in commands
        )
    ):
        raise ValueError("complete held transport receipt required")


def _reservation(
    output: OwnedOutput, receipt: dict[str, Any], fixture_id: str
) -> tuple[bytes, tuple[int, ...]]:
    output.check()
    body, identity = _read_at(output.fd, "reservation.json", MAX_STAGED_BYTES)
    output.check()
    value = json.loads(body, object_pairs_hook=_pairs, parse_float=_not_integer,
                       parse_constant=_not_integer)
    attempt = receipt.get("attempt_id")
    if not (
        type(value) is dict
        and set(value) == {
            "format_version", "execution_kind", "attempt_id", "fixture_id",
            "model_invocations", "reviewer_activation", "qualification",
            "finder_records_emitted", "state",
        }
        and canonical(value) + "\n" == body.decode("ascii")
        and type(value["format_version"]) is int and value["format_version"] == 1
        and value["execution_kind"] == "DETERMINISTIC_TRANSPORT_CANARY"
        and value["state"] == "RESERVED"
        and type(attempt) is str and len(attempt) == 32
        and all(character in "0123456789abcdef" for character in attempt)
        and value["attempt_id"] == attempt
        and value["fixture_id"] == fixture_id
        and type(value["model_invocations"]) is int and value["model_invocations"] == 0
        and value["reviewer_activation"] == "UNVERIFIED"
        and value["qualification"] == "HELD"
        and type(value["finder_records_emitted"]) is int
        and value["finder_records_emitted"] == 0
    ):
        raise ValueError("reservation does not bind the held transport")
    return body, identity


def run(repository: Path, fixture_id: str, output: Path) -> dict[str, Any]:
    """Source-bound publication is separate from the inner transport receipt.

    A postflight failure preserves the inner attempt, but cannot publish an
    operator success. A reservation collision never grants this outer owner
    permission to append diagnostics to another attempt.
    """
    if type(fixture_id) is not str or fixture_id not in FIXTURES:
        raise ValueError("registered public synthetic fixture required")
    output = Path(output)
    if not output.is_absolute() or not output.is_relative_to(ROOT / "artifacts"):
        raise ValueError("fresh absolute output under this checkout's artifacts required")
    if SandboxRunner._path(output.parent) != output.parent:
        raise ValueError("canonical output parent required")
    if output.exists() or output.is_symlink():
        raise FileExistsError("attempt path already exists; never adopt or retry it")
    deadline = time.monotonic() + 120
    before = _preflight(deadline)
    owned = False
    output_handle: OwnedOutput | None = None
    stage = "transport"
    try:
        receipt = run_capsule(Path(repository), fixture_id, output)
        owned = True
        output_handle = OwnedOutput(output)
        stage = "transport_validation"
        _require_inner_success(receipt, fixture_id, Path(repository))
        stage = "reservation_readback"
        reservation_body, reservation_identity = _reservation(output_handle, receipt, fixture_id)
        stage = "transport_readback"
        body = (canonical(receipt) + "\n").encode()
        receipt_identity = output_handle.read("receipt.json", body)
        stage = "postflight"
        after = _preflight(deadline)
        if after != before:
            raise ValueError("source or installed identity changed during transport")
        record = {
            "format_version": 1, "operator_completed": True,
            "execution_kind": "SOURCE_BOUND_DETERMINISTIC_TRANSPORT_CANARY",
            "source_binding": before, "reservation_sha256": digest(reservation_body),
            "receipt_sha256": digest(body),
            "attempt_id": receipt["attempt_id"], "fixture_id": fixture_id,
            "model_invocations": 0, "reviewer_activation": "UNVERIFIED",
            "qualification": "HELD", "finder_records_emitted": 0,
            "completed_utc": _utc(),
            "limitations": [
                "same trusted host/kernel/operator; no independent attestation",
                "public synthetic bytes only; no hidden holdout or protected key access",
                "fixed digest reader; no model or AEGIS specialist activation",
                "no finding, gate, verdict, qualification or production certification",
                "sampled memory and scratch bounds; no hard aggregate resource quota",
            ],
        }
        encoded = (canonical(record) + "\n").encode()
        stage = "operator_readback"
        output_handle.write(".operator.pending", encoded)
        output_handle.read(".operator.pending", encoded)
        stage = "transport_final_readback"
        if output_handle.read("reservation.json", reservation_body) != reservation_identity:
            raise ValueError("reservation identity changed before operator publication")
        if output_handle.read("receipt.json", body) != receipt_identity:
            raise ValueError("inner receipt identity changed before operator publication")
        stage = "operator_publication"
        output_handle.publish(".operator.pending", "operator.json")
        # Successful exclusive publication is the commit point. No fallible
        # clocks, logging, readbacks or mandatory I/O follow it.
        return record
    except BaseException as error:
        if owned:
            try:
                failure = (canonical({
                    "format_version": 1, "operator_completed": False,
                    "qualification": "HELD", "model_invocations": 0,
                    "reviewer_activation": "UNVERIFIED",
                    "attempt_id": receipt["attempt_id"], "fixture_id": fixture_id,
                    "stage": stage, "error_type": type(error).__name__,
                    "error": str(error)[:2048],
                }) + "\n").encode()
                if output_handle is not None:
                    output_handle.write("operator-failure.json", failure)
                    output_handle.read("operator-failure.json", failure)
            except BaseException as persistence_error:
                error.add_note("operator failure receipt unavailable: "
                               + type(persistence_error).__name__)
        raise
    finally:
        if output_handle is not None:
            output_handle.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aegis-source", type=Path, required=True)
    parser.add_argument("--fixture", choices=tuple(FIXTURES), default="public-a")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        run(args.aegis_source, args.fixture, args.output)
    except Exception as error:
        try:
            os.write(2, (type(error).__name__ + ": " + str(error)[:2048] + "\n").encode())
        except OSError:
            pass
        return 1
    try:
        os.write(1, b"Source-bound transport published; model calls 0; qualification HELD.\n")
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
