"""Two public-synthetic controls through the phased API; no provider or certification.

The requested work budget is at most 120 seconds. In-flight phases and owned
shutdown allow grace. Evidence publication is byte/entry bounded, not subject to
a hard elapsed deadline. This is not a hard wall-clock process supervisor.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import stat
import sys
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from postgres_lab import LIFECYCLE_VERSION, owned_postgres, validate_artifact_root  # noqa: E402
from soak_laboratory import (  # noqa: E402
    BoundedHeartbeat,
    ReportSink,
    check_deadline,
    fingerprint,
    normalize_deadline,
    parse_deadline_utc,
    public_inputs,
    require,
    unchanged,
    utc_now,
    wait_after,
)

from zero_day.contracts import Outcome  # noqa: E402
from zero_day.controller import laboratory_principals  # noqa: E402
from zero_day.forecast_book import (  # noqa: E402
    FrozenForecastBundle,
    OutcomeBundle,
    ResolutionAuthority,
    ResolvedOutcome,
    ScoringAuthority,
    SubmissionAuthority,
    forecast_digest,
    outcome_digest,
)
from zero_day.isolation import SandboxRunner  # noqa: E402
from zero_day.phased_controller import (  # noqa: E402
    CompletionRequest,
    PhasedController,
    PhasedIntelligencePacket,
    PreparationReceipt,
    PreparationRequest,
    preparation_digest,
)
from zero_day.postgres import PostgresLedger  # noqa: E402
from zero_day.postgres_forecast_book import PostgresForecastBook  # noqa: E402


@dataclass(frozen=True)
class DemoOptions:
    duration_seconds: float = 90
    window_seconds: int = 10
    seed: int = 7
    deadline_utc: datetime | None = None

    def __post_init__(self) -> None:
        if (type(self.duration_seconds) not in (int, float)
                or not math.isfinite(self.duration_seconds)
                or not 0 < self.duration_seconds <= 120):
            raise ValueError("requested work duration must be finite in (0,120]")
        if type(self.window_seconds) is not int or not 2 <= self.window_seconds <= 30:
            raise ValueError("window must be an integer in [2,30]")
        if type(self.seed) is not int or not -(2**63) <= self.seed < 2**63:
            raise ValueError("seed must be a signed64 integer")
        if self.deadline_utc is not None:
            object.__setattr__(self, "deadline_utc", normalize_deadline(self.deadline_utc))


def phase_clock(deadline: float, options: DemoOptions) -> Callable[[], datetime]:
    """An instance-local real clock; never replace the runtime's global clock."""
    def now() -> datetime:
        current = utc_now()
        check_deadline(deadline, options.deadline_utc, wall_now=lambda: current)
        return current
    return now


def admit_window(deadline: float, options: DemoOptions, *, remaining_controls: int) -> None:
    current = phase_clock(deadline, options)()
    needed = remaining_controls * (options.window_seconds + 6)
    require(deadline - time.monotonic() >= needed, "insufficient monotonic control window")
    require(
        options.deadline_utc is None
        or (options.deadline_utc - current).total_seconds() >= needed,
        "insufficient absolute UTC control window",
    )


def run_case(
    controller: PhasedController, index: int, kind: str, options: DemoOptions, deadline: float
) -> dict[str, Any]:
    admit_window(deadline, options, remaining_controls=1)
    now = phase_clock(deadline, options)
    observed_at = now()
    mission, observations, baseline, source = public_inputs(
        index, kind, observed_at, options.window_seconds, options.seed
    )
    source_sha256 = hashlib.sha256(source).hexdigest()
    preparation = PreparationRequest(
        mission=mission, observations=observations, dataset_sha256=source_sha256,
        baseline_name="public-synthetic-cutoff-half", baseline=baseline,
    )
    now()
    definition = preparation_digest(preparation)
    prepared = controller.prepare(
        preparation, principals=laboratory_principals(mission, now=now())
    )
    prepared_at = now()
    require(
        type(prepared) is PreparationReceipt and prepared.status == "FROZEN"
        and prepared.forecast_sha256 is not None
        and prepared.stage_history == ("STARTED", "SCOUTED", "SYNTHESIZED")
        and prepared.tenant_id == mission.tenant_id and prepared.mission_id == mission.mission_id
        and prepared.certification == "HELD"
        and prepared.qualification == "UNQUALIFIED_LABORATORY"
        and prepared.definition_sha256 == definition
        and prepared_at <= mission.cutoff,
        "preparation did not freeze a scoped laboratory forecast before cutoff",
    )
    if prepared.forecast_sha256 is None:
        raise ValueError("preparation has no frozen forecast digest")
    now()
    # Export through the canonical forecast-only read. This contains the exact
    # frozen predictions needed for later score_frozen reproduction, not labels.
    frozen = controller.book.frozen(
        mission.tenant_id, mission.mission_id, authority=controller.submission
    )
    now()
    require(
        type(frozen) is FrozenForecastBundle
        and forecast_digest(frozen) == prepared.forecast_sha256
        and frozen.tenant_id == mission.tenant_id and frozen.mission_id == mission.mission_id
        and frozen.cutoff == mission.cutoff and frozen.dataset_sha256 == source_sha256
        and frozen.baseline_name == preparation.baseline_name and frozen.baseline == baseline
        and frozen.forecast_at <= prepared_at <= frozen.cutoff
        and all(item.observed_at <= frozen.forecast_at for item in observations),
        "frozen export differs from the prepared scope, provenance or timing",
    )
    resolved_at = wait_after(
        mission.cutoff, deadline, deadline_utc=options.deadline_utc,
        utc_now=utc_now, monotonic=time.monotonic,
    )
    require(mission.cutoff < resolved_at <= now(), "resolution time is not actual post-cutoff UTC")
    outcomes = OutcomeBundle(
        tenant_id=mission.tenant_id, mission_id=mission.mission_id,
        forecast_sha256=prepared.forecast_sha256,
        outcomes=tuple(
            ResolvedOutcome(case_id=p.case_id, outcome=1 if kind == "positive" else i % 2,
                            resolved_at=resolved_at)
            for i, p in enumerate(baseline)
        ),
    )
    completion = CompletionRequest(preparation=preparation, outcomes=outcomes)
    packet = controller.complete(
        completion, principals=laboratory_principals(mission, now=now())
    )
    completed_at = now()
    expected = Outcome.HELD if kind == "positive" else Outcome.NO_DISCOVERY
    stages = ("STARTED", "SCOUTED", "SYNTHESIZED", "EXPERIMENTED", "CHALLENGED",
              "ARBITRATED", expected.value)
    require(
        type(packet) is PhasedIntelligencePacket and packet.outcome is expected
        and packet.certification == "HELD" and packet.qualification == "UNQUALIFIED_LABORATORY"
        and packet.synthetic is True and packet.persistence_backend == "postgresql-laboratory"
        and packet.tenant_id == mission.tenant_id and packet.mission_id == mission.mission_id
        and packet.baseline_id == preparation.baseline_name and packet.stage_history == stages
        and packet.forecast_sha256 == prepared.forecast_sha256
        and packet.definition_sha256 == definition
        and packet.outcomes_sha256 == outcome_digest(outcomes)
        and packet.source_sha256 == (source_sha256,)
        and packet.ledger_head_sha256 is not None
        and packet.observations_count == 24
        and packet.hypotheses_count == len(packet.evaluations) == len(frozen.candidates)
        and 1 <= len(frozen.candidates) <= 8
        and tuple(result.hypothesis_id for result in packet.evaluations)
        == tuple(candidate.candidate_id for candidate in frozen.candidates)
        and all(result.summary.count == 24 for result in packet.evaluations),
        "completion did not retain the expected scoped laboratory gates and evidence",
    )
    return {
        "index": index, "fixture": kind, "outcome": expected.value,
        "observed_at": observed_at.isoformat(), "prepared_at": prepared_at.isoformat(),
        "cutoff": mission.cutoff.isoformat(), "resolved_at": resolved_at.isoformat(),
        "completed_at": completed_at.isoformat(), "source_sha256": source_sha256,
        "preparation_sha256": hashlib.sha256(preparation.model_dump_json().encode()).hexdigest(),
        "completion_sha256": hashlib.sha256(completion.model_dump_json().encode()).hexdigest(),
        "packet_sha256": hashlib.sha256(packet.model_dump_json().encode()).hexdigest(),
        "preparation": preparation.model_dump(mode="json"),
        "prepared": prepared.model_dump(mode="json"),
        "frozen": frozen.model_dump(mode="json"),
        "completion": completion.model_dump(mode="json"),
        "packet": packet.model_dump(mode="json"), "certification": "HELD",
        "qualification": "UNQUALIFIED_LABORATORY",
    }


def lifecycle_receipt(run: Path) -> str:
    import json

    path = run / "lifecycle.json"
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= 1024 * 1024,
            "unsafe lifecycle receipt")
    raw = path.read_bytes()
    record = json.loads(raw)
    require(record["lifecycle_version"] == LIFECYCLE_VERSION
            and type(record["lifecycle_version"]) is int
            and record["server_started"] is True and record["stopped"] is True
            and record["faults"] == [] and len(record["processes"]) == 1,
            "owned server completion is unconfirmed")
    process = record["processes"][0]
    require(
        all(process[field] is True for field in ("parent_owned", "started", "ready", "reaped"))
        and type(process["pid"]) is int and process["pid"] > 1
        and type(process["returncode"]) is int and process["returncode"] == 0
        and process["shutdown"] == {"method": "Popen.send_signal", "signal": 2,
                                    "attempted": True, "forced": False}
        and type(process["shutdown"]["signal"]) is int,
        "owned server did not finish with normal unforced reaping",
    )
    return hashlib.sha256(raw).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pg-bin", type=Path, required=True)
    parser.add_argument("--duration-seconds", type=float, default=90)
    parser.add_argument("--window-seconds", type=int, default=10)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--deadline-utc", type=parse_deadline_utc)
    args = parser.parse_args(argv)
    started, started_wall = time.monotonic(), utc_now()
    heartbeat = BoundedHeartbeat()
    sink, source, server_run, options = None, None, None, None
    report: dict[str, Any] = {
        "state": "FAILED", "reason": "setup_failed", "cycles": 0,
        "source_unchanged": False, "server_stopped": False,
    }
    schema = "genesis_phased_demo_" + uuid.uuid4().hex
    try:
        options = DemoOptions(
            args.duration_seconds, args.window_seconds, args.seed, args.deadline_utc
        )
        deadline = started + options.duration_seconds
        output = validate_artifact_root(args.output)
        output.mkdir(parents=True, exist_ok=False)
        output.chmod(0o700)
        sink = ReportSink(output, heartbeat)
        admit_window(deadline, options, remaining_controls=2)
        source = fingerprint(deadline=deadline, deadline_utc=options.deadline_utc)
        admit_window(deadline, options, remaining_controls=2)
        require(LIFECYCLE_VERSION == 2, "reviewed lifecycle version 2 required")
        with owned_postgres(args.pg_bin, artifact_root=output / "server") as config:
            server_run = config.owned_root
            # Readiness/setup can consume the remaining budget. Do not begin new
            # mission/schema I/O until both control windows are admitted again.
            admit_window(deadline, options, remaining_controls=2)
            submission, resolution, scoring = (
                SubmissionAuthority(), ResolutionAuthority(), ScoringAuthority()
            )
            controller = PhasedController(
                PostgresLedger(config, schema=schema),
                PostgresForecastBook(config, schema=schema, submission_authority=submission,
                                     resolution_authority=resolution, scoring_authority=scoring),
                SandboxRunner(), submission_authority=submission, resolution_authority=resolution,
                scoring_authority=scoring, clock=phase_clock(deadline, options),
            )
            for index, kind in enumerate(("positive", "negative")):
                record = run_case(controller, index, kind, options, deadline)
                sink.event(record)
                report["cycles"] += 1
            report["execution_finished_at"] = phase_clock(deadline, options)().isoformat()
            report.update(state="COMPLETED", reason="both_public_synthetic_controls")
    except (KeyboardInterrupt, SystemExit) as exc:
        report.update(state="INTERRUPTED", reason="handled_cancellation",
                      error_type=type(exc).__name__)
    except Exception as exc:
        report.update(state="FAILED", reason="execution_or_shutdown_failed",
                      error_type=type(exc).__module__ + "." + type(exc).__qualname__)
    if server_run is not None:
        try:
            report["lifecycle_sha256"] = lifecycle_receipt(server_run)
            report["server_stopped"] = True
        except Exception as exc:
            report.update(state="FAILED", reason="lifecycle_unconfirmed",
                          lifecycle_error=type(exc).__name__)
    if source is not None:
        try:
            # Work has stopped. This separate bounded finalization allowance
            # verifies the actual source even if a work cutoff expired in cleanup.
            inspection_deadline = time.monotonic() + 15
            unchanged(source, deadline=inspection_deadline)
            require(fingerprint(deadline=inspection_deadline) == source,
                    "source identity changed during demonstration")
            report["source_unchanged"] = True
        except Exception as exc:
            report.update(state="FAILED", reason="source_identity_unconfirmed",
                          source_error=type(exc).__name__)
    recorded_wall = utc_now()
    report.update(
        source=source, schema=schema, seed=args.seed,
        argv=sys.argv if argv is None else [str(Path(__file__)), *argv],
        requested_work_seconds=args.duration_seconds,
        elapsed_before_publication_seconds=time.monotonic() - started,
        started_at=started_wall.isoformat(),
        recorded_before_publication_at=recorded_wall.isoformat(),
        wall_elapsed_before_publication_seconds=(recorded_wall - started_wall).total_seconds(),
        deadline_utc=options.deadline_utc.isoformat() if options and options.deadline_utc else None,
        server_run=str(server_run) if server_run is not None else None,
        qualification="UNQUALIFIED_LABORATORY", certification="HELD",
        limitations=[
            "Known public synthetic outcomes; no provider, predictive skill or hidden holdout.",
            "Trusted controller/host; no independent assurance or signed evidence.",
            "At most 120 seconds requested work, plus in-flight phase and shutdown grace; "
            "one shared cooperative 15-second final source-inspection allowance. "
            "Filesystem publication has byte/entry caps, not a hard elapsed deadline.",
        ],
    )
    publication_finished_at = None
    if sink is not None:
        try:
            sink.finish(report)
        except Exception as exc:
            report.update(state="FAILED", reason="evidence_finalization_failed",
                          finalization_error=type(exc).__name__)
        else:
            publication_finished_at = utc_now().isoformat()
    terminal = {k: report[k] for k in ("state", "reason", "cycles", "certification")}
    terminal.update(
        publication_finished_at=publication_finished_at,
        elapsed_before_terminal_stdout_seconds=time.monotonic() - started,
    )
    heartbeat.emit(terminal)
    return 0 if (report["state"] == "COMPLETED" and report["cycles"] == 2
                 and report["source_unchanged"] and report["server_stopped"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
