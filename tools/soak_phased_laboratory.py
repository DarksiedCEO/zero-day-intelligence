"""Sustained public-synthetic stress through the actual PhasedController API.

No provider, paid call, independent holdout, predictive-skill or certification
claim. Cooperative work budgets permit in-flight phase/shutdown grace;
filesystem publication has byte/entry caps rather than an elapsed deadline.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
import uuid
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from postgres_lab import owned_postgres, validate_artifact_root  # noqa: E402
from run_phased_laboratory import (  # noqa: E402
    DemoOptions,
    admit_window,
    lifecycle_receipt,
    phase_clock,
    run_case,
)
from soak_laboratory import (  # noqa: E402
    MAX_DATABASE_BYTES,
    MAX_OUTPUT_BYTES,
    BoundedHeartbeat,
    Options,
    ReportSink,
    check_deadline,
    fingerprint,
    parse_deadline_utc,
    require,
    run_loop,
    unchanged,
    utc_now,
)

from zero_day.controller import laboratory_principals  # noqa: E402
from zero_day.forecast_book import (  # noqa: E402
    FrozenForecastBundle,
    ResolutionAuthority,
    ScoringAuthority,
    SubmissionAuthority,
    forecast_digest,
)
from zero_day.isolation import SandboxRunner  # noqa: E402
from zero_day.phased_controller import (  # noqa: E402
    CompletionRequest,
    PhasedController,
    PhasedIntelligencePacket,
    PreparationReceipt,
    PreparationRequest,
)
from zero_day.postgres import PostgresLedger  # noqa: E402
from zero_day.postgres_forecast_book import PostgresForecastBook  # noqa: E402

REPLAY_INTERVAL = 25


def make_options(
    duration_seconds: float,
    max_cycles: int,
    seed: int,
    window_seconds: int,
    deadline_utc: datetime | None = None,
) -> Options:
    value = Options(duration_seconds, max_cycles, seed, window_seconds, deadline_utc=deadline_utc)
    if value.max_cycles < 2:
        raise ValueError("phased soak requires capacity for at least two controls")
    return value


def check_replay(
    controller: PhasedController, record: dict[str, Any], clock: Callable[[], datetime]
) -> dict[str, Any]:
    """Exercise exact public API replays; this does not count model dispatches."""
    preparation = PreparationRequest.model_validate_json(json.dumps(record["preparation"]))
    completion = CompletionRequest.model_validate_json(json.dumps(record["completion"]))
    packet = PhasedIntelligencePacket.model_validate_json(json.dumps(record["packet"]))
    frozen = FrozenForecastBundle.model_validate_json(json.dumps(record["frozen"]))
    require(completion.preparation == preparation, "replay preparation binding changed")
    ready = controller.prepare(
        preparation, principals=laboratory_principals(preparation.mission, now=clock())
    )
    clock()
    require(
        isinstance(ready, PreparationReceipt)
        and ready.status == "FROZEN"
        and ready.tenant_id == preparation.mission.tenant_id
        and ready.mission_id == preparation.mission.mission_id
        and ready.forecast_sha256 == packet.forecast_sha256
        and ready.definition_sha256 == packet.definition_sha256
        and ready.stage_history == packet.stage_history
        and ready.ledger_head_sha256 == packet.ledger_head_sha256,
        "prepare replay changed a retained forecast or terminal ledger head",
    )
    replayed = controller.complete(
        completion, principals=laboratory_principals(preparation.mission, now=clock())
    )
    clock()
    require(
        replayed.model_dump_json() == packet.model_dump_json(),
        "completion replay changed the exact retained packet",
    )
    retained = controller.book.frozen(
        preparation.mission.tenant_id,
        preparation.mission.mission_id,
        authority=controller.submission,
    )
    clock()
    require(
        retained == frozen and forecast_digest(retained) == packet.forecast_sha256,
        "replay changed the exact frozen forecast",
    )
    return {
        "exact_replay_checks": 1,
        "replay_ledger_head_sha256": packet.ledger_head_sha256,
        "replay_frozen_sha256": forecast_digest(retained),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pg-bin", type=Path, required=True)
    parser.add_argument("--duration-seconds", type=float, required=True)
    parser.add_argument("--max-cycles", type=int, default=10000)
    parser.add_argument("--window-seconds", type=int, default=10)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--deadline-utc", type=parse_deadline_utc)
    args = parser.parse_args(argv)
    started, started_wall = time.monotonic(), utc_now()
    heartbeat = BoundedHeartbeat()
    sink, source, server_run, options = None, None, None, None
    fixtures: set[str] = set()
    latencies: list[float] = []
    database_samples: list[dict[str, Any]] = []
    replay_checks = 0
    run_id = uuid.uuid4()
    index_base = run_id.int << 14  # Disjoint 16384-index block per run UUID.
    schema = "genesis_phased_soak_" + run_id.hex
    report: dict[str, Any] = {
        "state": "FAILED",
        "reason": "setup_failed",
        "cycles": 0,
        "source_unchanged": False,
        "server_stopped": False,
    }
    try:
        options = make_options(
            args.duration_seconds,
            args.max_cycles,
            args.seed,
            args.window_seconds,
            args.deadline_utc,
        )
        global_deadline = started + options.duration_seconds
        demo_options = DemoOptions(120, options.window_seconds, options.seed, options.deadline_utc)
        output = validate_artifact_root(args.output)
        output.mkdir(parents=True, exist_ok=False)
        output.chmod(0o700)
        sink = ReportSink(output, heartbeat)
        admit_window(global_deadline, demo_options, remaining_controls=2)
        source = fingerprint(deadline=global_deadline, deadline_utc=options.deadline_utc)
        admit_window(global_deadline, demo_options, remaining_controls=2)
        with owned_postgres(args.pg_bin, artifact_root=output / "server") as config:
            server_run = config.owned_root
            admit_window(global_deadline, demo_options, remaining_controls=2)
            submission, resolution, scoring = (
                SubmissionAuthority(),
                ResolutionAuthority(),
                ScoringAuthority(),
            )
            ledger = PostgresLedger(config, schema=schema)
            book = PostgresForecastBook(
                config,
                schema=schema,
                submission_authority=submission,
                resolution_authority=resolution,
                scoring_authority=scoring,
            )

            def execute(ordinal: int, deadline: float) -> dict[str, Any]:
                cycle_started = time.monotonic()
                case_deadline = min(deadline, cycle_started + 120)
                clock = phase_clock(case_deadline, demo_options)
                cycle_started_at = clock()
                unchanged(source, deadline=case_deadline, deadline_utc=options.deadline_utc)
                admit_window(case_deadline, demo_options, remaining_controls=1)
                controller = PhasedController(
                    ledger,
                    book,
                    SandboxRunner(),
                    submission_authority=submission,
                    resolution_authority=resolution,
                    scoring_authority=scoring,
                    clock=clock,
                )
                kind = "positive" if (ordinal + options.seed) % 2 == 0 else "negative"
                case_started = time.monotonic()
                record = run_case(
                    controller, index_base + ordinal, kind, demo_options, case_deadline
                )
                clock()
                require(
                    record["index"] == index_base + ordinal and record["fixture"] == kind,
                    "delegated case identity changed",
                )
                record["run_case_elapsed_seconds"] = time.monotonic() - case_started
                record["exact_replay_checks"] = 0
                if ordinal == 0 or (ordinal + 1) % REPLAY_INTERVAL == 0:
                    record.update(check_replay(controller, record, clock))
                record["database_bytes"] = None
                if ordinal % 10 == 0:
                    clock()
                    with config.connect() as db:
                        row = db.execute("SELECT pg_database_size(current_database())").fetchone()
                        size = row[0] if row is not None else None
                    clock()
                    require(
                        type(size) is int and 0 <= size <= MAX_DATABASE_BYTES,
                        "sampled owned database size exceeded its boundary",
                    )
                    record["database_bytes"] = size
                unchanged(source, deadline=case_deadline, deadline_utc=options.deadline_utc)
                record["cycle_completed_at"] = clock().isoformat()
                elapsed = time.monotonic() - cycle_started
                require(math.isfinite(elapsed) and elapsed >= 0, "invalid cycle latency")
                record.update(
                    cycle_ordinal=ordinal,
                    cycle_started_at=cycle_started_at.isoformat(),
                    cycle_elapsed_before_emission_seconds=elapsed,
                    requested_case_work_seconds=120,
                )
                return record

            def emit(record: dict[str, Any]) -> None:
                nonlocal replay_checks
                sink.event(record)
                fixtures.add(record["fixture"])
                latencies.append(record["cycle_elapsed_before_emission_seconds"])
                replay_checks += record["exact_replay_checks"]
                if record["database_bytes"] is not None:
                    database_samples.append(
                        {
                            "cycle_ordinal": record["cycle_ordinal"],
                            "database_bytes": record["database_bytes"],
                        }
                    )

            loop = run_loop(
                options, execute, time.monotonic, emit, started_at=started, wall_now=utc_now
            )
            loop["elapsed_through_loop_return_seconds"] = loop.pop("elapsed_seconds")
            report.update(loop)
            if report["state"] == "COMPLETED":
                require(
                    report["cycles"] == len(latencies)
                    and report["cycles"] >= 2
                    and fixtures == {"positive", "negative"},
                    "soak did not retain both public controls and two complete cycles",
                )
                check_deadline(global_deadline, options.deadline_utc, wall_now=utc_now)
                report["execution_finished_at"] = utc_now().isoformat()
    except (KeyboardInterrupt, SystemExit) as exc:
        report.update(
            state="INTERRUPTED", reason="handled_cancellation", error_type=type(exc).__name__
        )
    except Exception as exc:
        report.update(
            state="FAILED",
            reason="execution_or_shutdown_failed",
            error_type=type(exc).__module__ + "." + type(exc).__qualname__,
        )
    if server_run is not None:
        try:
            report["lifecycle_sha256"] = lifecycle_receipt(server_run)
            report["server_stopped"] = True
        except Exception as exc:
            report.update(
                state="FAILED", reason="lifecycle_unconfirmed", lifecycle_error=type(exc).__name__
            )
    if source is not None:
        try:
            inspection_deadline = time.monotonic() + 15
            unchanged(source, deadline=inspection_deadline)
            require(
                fingerprint(deadline=inspection_deadline) == source,
                "source identity changed during phased soak",
            )
            report["source_unchanged"] = True
        except Exception as exc:
            report.update(
                state="FAILED",
                reason="source_identity_unconfirmed",
                source_error=type(exc).__name__,
            )
    recorded_wall = utc_now()
    report.update(
        source=source,
        schema=schema,
        index_namespace_uuid=run_id.hex,
        index_base=index_base,
        argv=sys.argv if argv is None else [str(Path(__file__)), *argv],
        seed=args.seed,
        requested_duration_seconds=args.duration_seconds,
        requested_max_cycles=args.max_cycles,
        fixtures_observed=sorted(fixtures),
        actual_resolved_cases=len(latencies) * 24,
        exact_replay_checks=replay_checks,
        replay_interval_cycles=REPLAY_INTERVAL,
        database_samples=database_samples,
        sampled_database_limit_bytes=MAX_DATABASE_BYTES,
        diagnostic_limit_bytes=MAX_OUTPUT_BYTES,
        cycle_latency_before_emission_seconds={
            "count": len(latencies),
            "min": min(latencies) if latencies else None,
            "max": max(latencies) if latencies else None,
            "mean": math.fsum(latencies) / len(latencies) if latencies else None,
        },
        started_at=started_wall.isoformat(),
        recorded_before_publication_at=recorded_wall.isoformat(),
        elapsed_before_publication_seconds=time.monotonic() - started,
        wall_elapsed_before_publication_seconds=(recorded_wall - started_wall).total_seconds(),
        deadline_utc=options.deadline_utc.isoformat() if options and options.deadline_utc else None,
        server_run=str(server_run) if server_run is not None else None,
        qualification="UNQUALIFIED_LABORATORY",
        certification="HELD",
        limitations=[
            "Known public synthetic controls; no provider, predictive skill "
            "or independent holdout.",
            "Each case admits at most 120 seconds within the global cooperative work budget; "
            "in-flight phases and owned shutdown allow grace. No hard real-time guarantee.",
            "One shared 15-second cooperative final source inspection. Filesystem publication "
            "has byte/entry caps but no hard elapsed deadline.",
            "Database size is sampled every tenth cycle, including the first; "
            "this is not a filesystem, WAL or continuous disk quota.",
            "API replay equality does not establish observed model-dispatch counts.",
        ],
    )
    publication_finished_at = None
    if sink is not None:
        try:
            sink.finish(report)
        except Exception as exc:
            report.update(
                state="FAILED",
                reason="evidence_finalization_failed",
                finalization_error=type(exc).__name__,
            )
        else:
            publication_finished_at = utc_now().isoformat()
    terminal = {key: report[key] for key in ("state", "reason", "cycles", "certification")}
    terminal.update(
        publication_finished_at=publication_finished_at,
        elapsed_before_terminal_stdout_seconds=time.monotonic() - started,
    )
    heartbeat.emit(terminal)
    return (
        0
        if (
            report["state"] == "COMPLETED"
            and report["cycles"] >= 2
            and fixtures == {"positive", "negative"}
            and report["server_stopped"]
            and report["source_unchanged"]
        )
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
