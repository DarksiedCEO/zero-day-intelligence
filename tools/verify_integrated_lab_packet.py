"""Verify one exact, held synthetic integration packet from a local clean source."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import math
import os
import re
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

import run_integrated_lab as demo

from zero_day.integrated_lab import IntegratedLabPlan, IntegratedLabReceipt
from zero_day.ledger import canonical

ROOT = Path(__file__).resolve().parents[1]
MAX_PACKET_BYTES = 262_144
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_FIELDS = {
    "format_version", "synthetic", "source_commit", "source_tree", "plan",
    "receipt", "disposition", "qualification", "certification",
}


class PacketDenied(ValueError):
    """The local packet cannot be verified against this exact source."""


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise PacketDenied("duplicate packet JSON key")
        result[key] = value
    return result


def _nonfinite(_: str) -> Any:
    raise PacketDenied("nonfinite packet JSON number")


def _finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise PacketDenied("nonfinite packet JSON number")
    return number


def _read_packet(path: Path) -> bytes:
    artifacts = ROOT / "artifacts"
    if (
        not path.is_absolute()
        or path.parent != artifacts
        or path.suffix != ".json"
        or not artifacts.is_dir()
        or artifacts.is_symlink()
        or artifacts.resolve() != artifacts
    ):
        raise PacketDenied("regular packet directly under local artifacts required")
    descriptor = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or not 1 <= before.st_size <= MAX_PACKET_BYTES:
            raise PacketDenied("bounded regular packet required")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            body = stream.read(MAX_PACKET_BYTES + 1)
        after = os.fstat(descriptor)
        if (
            len(body) != before.st_size
            or len(body) > MAX_PACKET_BYTES
            or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns,
                before.st_ctime_ns)
            != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns,
                after.st_ctime_ns)
        ):
            raise PacketDenied("packet changed during bounded read")
        return body
    finally:
        os.close(descriptor)


def verify(packet: Path, expected_sha256: str) -> dict[str, object]:
    """Replay a claimed fixed fixture, retaining only same-team builder meaning."""
    if _HEX64.fullmatch(expected_sha256) is None:
        raise PacketDenied("exact lowercase SHA-256 required")
    identity = demo._source_identity()
    demo._installed()
    body = _read_packet(packet)
    actual = hashlib.sha256(body).hexdigest()
    if not hmac.compare_digest(actual, expected_sha256):
        raise PacketDenied("packet digest differs")
    try:
        value = json.loads(
            body.decode("utf-8"), object_pairs_hook=_unique_pairs,
            parse_constant=_nonfinite, parse_float=_finite_float,
        )
    except PacketDenied:
        raise
    except (UnicodeError, json.JSONDecodeError, RecursionError, OverflowError,
            ValueError) as exc:
        raise PacketDenied("packet JSON is invalid") from exc
    if (
        type(value) is not dict
        or set(value) != _FIELDS
        or type(value["format_version"]) is not int
        or value["format_version"] != 1
        or value["synthetic"] is not True
        or value["source_commit"] != identity[0]
        or value["source_tree"] != identity[1]
        or value["disposition"] != "NO_DISCOVERY"
        or value["qualification"] != "UNQUALIFIED_LABORATORY"
        or value["certification"] != "HELD"
    ):
        raise PacketDenied("packet identity or held disposition differs")
    try:
        plan = IntegratedLabPlan.model_validate_json(
            json.dumps(value["plan"], allow_nan=False)
        )
        receipt = IntegratedLabReceipt.model_validate_json(
            json.dumps(value["receipt"], allow_nan=False)
        )
    except (TypeError, ValueError) as exc:
        raise PacketDenied("typed packet replay failed") from exc
    if receipt.plan != plan:
        raise PacketDenied("packet receipt differs from frozen plan")
    if not hmac.compare_digest(body, demo.packet_bytes(*identity)):
        raise PacketDenied("packet differs from fixed source fixture")
    if demo._source_identity() != identity:
        raise PacketDenied("source changed during verification")
    return {
        "state": "VERIFIED_SAME_TEAM",
        "synthetic": True,
        "disposition": "NO_DISCOVERY",
        "certification": "HELD",
        "source_commit": identity[0],
        "source_tree": identity[1],
        "packet_sha256": actual,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args(argv)
    try:
        print(canonical(verify(args.packet, args.sha256)))
        return 0
    except (PacketDenied, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(canonical({"state": "FAILED", "error_type": type(exc).__name__,
                         "certification": "HELD"}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
