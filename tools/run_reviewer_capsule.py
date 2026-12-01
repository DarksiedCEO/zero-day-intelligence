"""Pinned offline transport operator. No model, specialist, finding or verdict authority."""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import verify_laboratory as verification  # noqa: E402
from reviewer_capsule import (  # noqa: E402
    _read_checked,
    _utc,
    _write_private,
    run_capsule,
)
from reviewer_transport import FIXTURES, canonical, digest  # noqa: E402
from soak_laboratory import publish_exclusively  # noqa: E402

from zero_day.isolation import SandboxRunner  # noqa: E402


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
    stage = "transport"
    try:
        receipt = run_capsule(Path(repository), fixture_id, output)
        owned = True
        stage = "transport_readback"
        body = (canonical(receipt) + "\n").encode()
        receipt_identity = _read_checked(output / "receipt.json", body)
        stage = "postflight"
        after = _preflight(deadline)
        if after != before:
            raise ValueError("source or installed identity changed during transport")
        record = {
            "format_version": 1, "operator_completed": True,
            "execution_kind": "SOURCE_BOUND_DETERMINISTIC_TRANSPORT_CANARY",
            "source_binding": before, "receipt_sha256": digest(body),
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
        pending = output / ".operator.pending"
        _write_private(pending, encoded)
        _read_checked(pending, encoded)
        stage = "transport_final_readback"
        if _read_checked(output / "receipt.json", body) != receipt_identity:
            raise ValueError("inner receipt identity changed before operator publication")
        stage = "operator_publication"
        publish_exclusively(pending, output / "operator.json")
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
                _write_private(output / "operator-failure.json", failure)
                _read_checked(output / "operator-failure.json", failure)
            except BaseException as persistence_error:
                error.add_note("operator failure receipt unavailable: "
                               + type(persistence_error).__name__)
        raise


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
