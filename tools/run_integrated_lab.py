"""Publish one deterministic, held synthetic sports-to-advertising packet.

This is a local fixture exercise. Exit zero is builder success, not discovery
or certification. It makes no network, provider, or wagering call.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from zero_day.advertising_lab import (
    SyntheticAdOutcomes,
    SyntheticAdResult,
    SyntheticAdSample,
    parse_synthetic_ad_case,
)
from zero_day.forecast_book import CandidateForecast, CaseProbability, forecast_digest
from zero_day.integrated_lab import (
    IntegratedLabPlan,
    IntegratedLabReceipt,
    complete_integrated,
    freeze_integrated,
)
from zero_day.ledger import canonical
from zero_day.sports import (
    SportsOutcomeSample,
    SportsResolvedCase,
    freeze_sports,
    sports_sample_from_sources,
)
from zero_day.sports_series import SyntheticRound

ROOT = Path(__file__).resolve().parents[1]
START = datetime(2026, 12, 1, tzinfo=UTC)
_HEX40 = re.compile(r"^[0-9a-f]{40}$")


class DemoDenied(ValueError):
    """A local source, environment, or output requirement was not met."""


def _git(*args: str) -> bytes:
    return subprocess.run(  # noqa: S603 -- fixed local Git executable and argv
        ["/usr/bin/git", "--no-optional-locks", *args],
        cwd=ROOT,
        check=True,
        capture_output=True,
        timeout=10,
    ).stdout


def _source_identity() -> tuple[str, str]:
    """Bind the fixed fixture to one clean local Git tree."""
    if Path.cwd().resolve() != ROOT or _git("status", "--porcelain", "--untracked-files=all"):
        raise DemoDenied("clean checkout root required")
    identities = _git("rev-parse", "HEAD", "HEAD^{tree}").decode().splitlines()
    if len(identities) != 2 or any(_HEX40.fullmatch(item) is None for item in identities):
        raise DemoDenied("local Git identity unavailable")
    return identities[0], identities[1]


def _installed() -> None:
    """Refuse a stale or editable installed runtime despite a clean source tree."""
    if Path(sys.executable) not in {ROOT / ".venv/bin/python", ROOT / ".venv314/bin/python"}:
        raise DemoDenied("owned installed Python environment required")
    from verify_laboratory import check_installed

    check_installed(
        Path(sys.executable),
        {"PATH": os.defpath, "LANG": "C.UTF-8", "PYTHONNOUSERSITE": "1",
         "PYTHONDONTWRITEBYTECODE": "1"},
        time.monotonic() + 15,
    )


def _sports_source(index: int) -> bytes:
    """Produce the exact closed bytes of one public synthetic sports case."""
    forecast_at = START + timedelta(hours=10 * index)
    case_id = f"synthetic_sports_{index}"
    return canonical({
        "format_version": 1,
        "synthetic": True,
        "case_id": case_id,
        "quote_at": (forecast_at - timedelta(hours=1)).isoformat(),
        "event_start": (forecast_at + timedelta(hours=2)).isoformat(),
        "baseline_probability": 0.4,
    }).encode("utf-8")


def _round(index: int, label: int) -> SyntheticRound:
    forecast_at = START + timedelta(hours=10 * index)
    case_id = f"synthetic_sports_{index}"
    sample = sports_sample_from_sources(
        (_sports_source(index),),
        tenant_id="synthetic_demo", mission_id=f"sports_round_{index}",
        forecast_at=forecast_at, cutoff=forecast_at + timedelta(hours=1),
    )
    frozen = freeze_sports(sample, (CandidateForecast(
        candidate_id="fixed_synthetic_candidate",
        predictions=(CaseProbability(case_id=case_id, probability=0.5),),
    ),))
    results = SportsOutcomeSample(
        forecast_sha256=forecast_digest(frozen),
        outcomes=(SportsResolvedCase(
            case_id=case_id, outcome=label,
            resolved_at=forecast_at + timedelta(hours=3),
        ),),
    )
    return SyntheticRound(sample=sample, frozen=frozen, results=results)


def _ad_source() -> bytes:
    """Produce the exact closed bytes of the public synthetic target case."""
    return canonical({
        "format_version": 1,
        "synthetic": True,
        "case_id": "synthetic_ad_0",
        "exposure_at": (START + timedelta(hours=17)).isoformat(),
        "baseline_probability": 0.4,
    }).encode("utf-8")


def _fixture() -> tuple[IntegratedLabPlan, IntegratedLabReceipt]:
    """Two resolved source rounds, then one frozen and resolved target."""
    target = SyntheticAdSample(
        tenant_id="synthetic_demo", mission_id="ad_target",
        forecast_at=START + timedelta(hours=15),
        cutoff=START + timedelta(hours=16),
        cases=(parse_synthetic_ad_case(_ad_source()),),
    )
    plan = freeze_integrated((_round(0, 0), _round(1, 1)), target)
    results = SyntheticAdOutcomes(
        forecast_sha256=plan.transfer.target_forecast_sha256,
        outcomes=(SyntheticAdResult(
            case_id="synthetic_ad_0", outcome=1,
            resolved_at=START + timedelta(hours=19),
        ),),
    )
    receipt = complete_integrated(plan, results, now=START + timedelta(hours=20))
    return plan, receipt


def packet_bytes(commit: str, tree: str) -> bytes:
    """Return deterministic, revalidated fixture bytes without external I/O."""
    if _HEX40.fullmatch(commit) is None or _HEX40.fullmatch(tree) is None:
        raise DemoDenied("exact local Git identities required")
    plan, receipt = _fixture()
    if (
        IntegratedLabPlan.model_validate_json(plan.model_dump_json()) != plan
        or IntegratedLabReceipt.model_validate_json(receipt.model_dump_json()) != receipt
        or receipt.plan != plan
    ):
        raise DemoDenied("synthetic packet did not replay")
    payload = {
        "format_version": 1,
        "synthetic": True,
        "source_commit": commit,
        "source_tree": tree,
        "plan": plan.model_dump(mode="json"),
        "receipt": receipt.model_dump(mode="json"),
        "disposition": "NO_DISCOVERY",
        "qualification": "UNQUALIFIED_LABORATORY",
        "certification": "HELD",
    }
    return (canonical(payload) + "\n").encode("utf-8")


def _output(path: Path) -> Path:
    artifacts = ROOT / "artifacts"
    if (
        not path.is_absolute()
        or not artifacts.is_dir()
        or artifacts.is_symlink()
        or artifacts.resolve() != artifacts
        or path.parent != artifacts
        or path.suffix != ".json"
        or path.name.startswith(".")
        or path.exists()
        or path.is_symlink()
    ):
        raise DemoDenied("fresh JSON output directly under checkout artifacts required")
    return path


def _publish(path: Path, body: bytes, identity: tuple[str, str]) -> None:
    """Flush a private staging file, recheck the source, then link exclusively."""
    descriptor, staged_name = tempfile.mkstemp(prefix=".integrated-", dir=path.parent)
    staged = Path(staged_name)
    linked = False
    try:
        with os.fdopen(descriptor, "wb") as writer:
            writer.write(body)
            writer.flush()
            os.fsync(writer.fileno())
        if _source_identity() != identity:
            raise DemoDenied("source changed before packet publication")
        os.link(staged, path, follow_symlinks=False)
        linked = True
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    except BaseException:
        if linked:
            try:
                original = staged.stat()
                current = path.lstat()
                if (stat.S_ISREG(current.st_mode)
                        and (current.st_dev, current.st_ino)
                        == (original.st_dev, original.st_ino)):
                    path.unlink()
            except OSError:
                pass
        raise
    finally:
        staged.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        output = _output(args.output)
        identity = _source_identity()
        _installed()
        body = packet_bytes(*identity)
        _publish(output, body, identity)
        print(canonical({
            "state": "PASS_BUILDER_ONLY",
            "synthetic": True,
            "disposition": "NO_DISCOVERY",
            "certification": "HELD",
            "source_commit": identity[0],
            "source_tree": identity[1],
            "packet": str(output),
            "packet_sha256": hashlib.sha256(body).hexdigest(),
        }))
        return 0
    except (DemoDenied, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(canonical({"state": "FAILED", "error_type": type(exc).__name__,
                         "certification": "HELD"}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
