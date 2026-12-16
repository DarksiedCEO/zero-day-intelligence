"""Bounded serial endurance of the finite public-synthetic v3 source laboratory."""

from __future__ import annotations

import argparse
import hashlib
import math
import sys
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal, TypedDict

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import run_source_laboratory as finite  # noqa: E402
from postgres_lab import (  # noqa: E402
    owned_postgres,
    validate_artifact_root,
    validate_server_binaries,
)
from run_phased_laboratory import (  # noqa: E402
    DemoOptions,
    admit_window,
    lifecycle_receipt,
    phase_clock,
)
from soak_laboratory import (  # noqa: E402
    MAX_DATABASE_BYTES,
    MAX_OUTPUT_BYTES,
    BoundedHeartbeat,
    Options,
    ReportSink,
    fingerprint,
    parse_deadline_utc,
    require,
    run_loop,
    unchanged,
    utc_now,
)
from verify_laboratory import Options as VerificationOptions  # noqa: E402
from verify_laboratory import check_installed, selected_environment  # noqa: E402

from zero_day.evidence import BoundObservationReceipt, observation_digest  # noqa: E402
from zero_day.forecast_book import FrozenForecastBundle, OutcomeBundle, score_frozen  # noqa: E402
from zero_day.ledger import ZERO, Event, Stage, _digest, canonical  # noqa: E402
from zero_day.phased_controller import _PacketBuild  # noqa: E402
from zero_day.postgres import PostgresConfig  # noqa: E402
from zero_day.source_completion import SourceCompletionPacket, SourceCompletionRequest  # noqa: E402
from zero_day.source_controller import (  # noqa: E402
    SourcePreparationReceipt,
    SourcePreparationRequest,
    _definition,
    _validate_checkpoint,
)
from zero_day.source_gate import ObservationRef  # noqa: E402

MAX_WORK = 13200
MAX_CYCLES = 440
SOURCE_INTERVAL = 25
DATABASE_INTERVAL = 10


def options_for(
    duration: float,
    cycles: int,
    window: int,
    started_wall: datetime,
    deadline_utc: datetime | None,
) -> Options:
    requested = Options(duration, cycles, 7, window, deadline_utc=deadline_utc)
    require(duration <= MAX_WORK and 2 <= cycles <= MAX_CYCLES, "outside campaign bounds")
    wall_end = started_wall + timedelta(seconds=duration)
    if requested.deadline_utc is not None:
        wall_end = min(wall_end, requested.deadline_utc)
    return Options(duration, cycles, 7, window, deadline_utc=wall_end)


def absolute_limit(options: Options | DemoOptions) -> datetime:
    if options.deadline_utc is None:
        raise ValueError("source campaign requires its absolute UTC deadline")
    return options.deadline_utc


class OwnerClock:
    """One retained clock for setup and every serial case on the same importer/gate."""

    def __init__(self, deadline: float, options: DemoOptions) -> None:
        self.deadline = deadline
        self.options = options
        self._now: Callable[[], datetime] = phase_clock(deadline, options)

    def __call__(self) -> datetime:
        return self._now()

    @contextmanager
    def case(self) -> Iterator[tuple[float, DemoOptions]]:
        start = time.monotonic()
        wall = self()
        deadline = min(self.deadline, start + 120)
        absolute = min(absolute_limit(self.options), wall + timedelta(seconds=120))
        local = DemoOptions(120, self.options.window_seconds, 7, absolute)
        setup_clock = self._now
        self._now = phase_clock(deadline, local)
        try:
            yield deadline, local
        finally:
            self._now = setup_clock


def source_sample(index: int) -> bool:
    return index == 0 or (index + 1) % SOURCE_INTERVAL == 0


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def replay_hash(original: object, historical: object) -> str:
    packet = SourceCompletionPacket.model_validate_json(canonical(original))
    replay = SourceCompletionPacket.model_validate_json(canonical(historical))
    wire = packet.model_dump_json(warnings="error")
    require(
        wire == replay.model_dump_json(warnings="error")
        and canonical(original) == canonical(historical),
        "historical replay changed the retained packet",
    )
    return _hash(wire)


def source_array_digest(
    sources: Sequence[Mapping[str, object]],
    refs: Sequence[ObservationRef],
) -> str:
    require(len(sources) == len(refs) == 24, "expected 24 public sources")
    for source, ref in zip(sources, refs, strict=True):
        raw = source["raw_utf8"]
        if not isinstance(raw, str):
            raise ValueError("source export requires UTF-8 text")
        bound = BoundObservationReceipt.model_validate_json(canonical(source["binding"]))
        require(
            _hash(raw) == source["sha256"] == ref.source_sha256 == bound.span.source_sha256
            and (bound.span.start, bound.span.end, bound.span.quote) == (0, len(raw.encode()), raw)
            and ObservationRef.from_binding(ref.scope, bound) == ref
            and observation_digest(bound.observation) == ref.observation_sha256,
            "source export differs from admission binding",
        )
    return _hash(canonical(sources))


def project(
    record: dict[str, Any], index: int, kind: str, *, require_spawn: bool = True,
    legacy_definition: bool = False, require_unix_socket: bool = True,
) -> dict[str, Any]:
    """Audit the export boundary after the canonical finite case ran and reopened its mission."""
    prep = SourcePreparationRequest.model_validate_json(canonical(record["preparation"]))
    ready = SourcePreparationReceipt.model_validate_json(canonical(record["prepared"]))
    frozen = FrozenForecastBundle.model_validate_json(canonical(record["frozen"]))
    completion = SourceCompletionRequest.model_validate_json(canonical(record["completion"]))
    outcomes = OutcomeBundle.model_validate_json(canonical(record["outcomes"]))
    packet = SourceCompletionPacket.model_validate_json(canonical(record["packet"]))
    export = finite.export_models(
        {
            "preparation": prep,
            "prepared": ready,
            "frozen": frozen,
            "completion": completion,
            "outcomes": outcomes,
            "packet": packet,
        }
    )
    require(all(record[k] == v for k, v in export.items()), "typed export or digest differs")
    mission = prep.mission
    disposition = "HELD" if kind == "positive" else "NO_DISCOVERY"
    build: _PacketBuild = {
        "runtime_id": packet.runtime_id,
        "code_sha256": packet.code_sha256,
        "primitive_registry_sha256": packet.primitive_registry_sha256,
    }
    require(
        record["origin_build"] == build
        and _definition(prep, build, legacy=legacy_definition) == packet.definition_sha256,
        "declared build or original preparation definition differs",
    )
    require(
        record["index"] == index
        and record["fixture"] == kind
        and (mission.tenant_id, mission.mission_id) == (f"cycle-{index}", "discovery")
        and packet.arbitration.outcome.value == disposition
        and record["certification"] == packet.certification
        and record["qualification"] == packet.qualification
        and completion.preparation == prep
        and completion.outcomes == outcomes
        and ready.admission.forecast == frozen
        and ready.admission.receipt.manifest == prep.manifest
        and packet.manifest == prep.manifest
        and ready.definition_sha256 == completion.definition_sha256 == packet.definition_sha256
        and ready.checkpoint_sha256 == completion.checkpoint_sha256 == packet.checkpoint_sha256
        and ready.admission.admission_sha256
        == completion.admission_sha256
        == packet.evaluation.admission_sha256
        and score_frozen(frozen, outcomes) == packet.evaluation.score
        and record["canonical_scores_recomputed"] is True,
        "case identity, disposition or exported relationships differ",
    )
    replay = replay_hash(record["packet"], record["historical_packet"])
    require(replay == export["model_sha256"]["packet"], "replay digest differs")
    events = [Event(**(e | {"stage": Stage(e["stage"])})) for e in record["events"]]
    require(tuple(e.stage for e in events) == packet.stage_history, "mission events differ")
    head = ZERO
    for seq, e in enumerate(events, 1):
        require(
            e.sequence == seq
            and e.previous_sha256 == head
            and e.sha256
            == _digest(mission.tenant_id, mission.mission_id, packet.definition_sha256, e),
            "mission event chain differs",
        )
        head = e.sha256
    require(head == packet.ledger_head_sha256, "retained ledger head differs")
    _validate_checkpoint(prep, packet.definition_sha256, events[2], ready.admission)
    require(events[2].sha256 == packet.checkpoint_sha256, "source checkpoint head differs")
    finite.validate_worker(
        record["worker_capture"], prep, frozen, kind,
        require_spawn=require_spawn, require_unix_socket=require_unix_socket,
    )
    finite.validate_checkpoint_worker(record["worker_capture"], events)
    worker = record["worker_capture"]["workers"][0]
    require(
        worker["input_sha256"] == _hash(worker["input_raw"])
        and all(
            worker[name + "_sha256"] == _hash(worker["result"][name])
            for name in ("stdout", "stderr")
        ),
        "worker capture digest differs",
    )

    sources = record["sources"]
    sources_sha256 = source_array_digest(sources, prep.manifest.refs)
    kept = dict(record)
    del kept["historical_packet"]
    if not source_sample(index):
        del kept["sources"]
    kept.update(
        outcome=disposition,
        sources_sampled=source_sample(index),
        source_count=len(sources),
        sources_sha256=sources_sha256,
        exact_replay_checks=1,
        historical_packet_sha256=replay,
        ledger_head_sha256=head,
    )
    return kept


class DatabaseSample(TypedDict):
    ordinal: int
    phase: Literal["cycle", "final"]
    bytes: int
    observed_at: str


def database_sample(
    config: PostgresConfig,
    clock: Callable[[], datetime],
    ordinal: int,
    phase: Literal["cycle", "final"],
) -> DatabaseSample:
    clock()
    with config.connect() as db:
        row = db.execute("SELECT pg_catalog.pg_database_size(current_database())").fetchone()
        if row is None:
            raise ValueError("database sample missing")
        size = row[0]
    observed = clock()
    require(type(size) is int and 0 <= size <= MAX_DATABASE_BYTES, "database sample outside bounds")
    return {"ordinal": ordinal, "phase": phase, "bytes": size, "observed_at": observed.isoformat()}


def campaign(
    config: PostgresConfig,
    options: Options,
    started: float,
    clock: OwnerClock,
    source: dict[str, Any],
    sink: ReportSink,
    report: dict[str, Any],
) -> None:
    owners = finite.make_owners(config, clock)
    admit_window(clock.deadline, clock.options, remaining_controls=2)
    report["schema"] = owners.schema
    fixtures: set[str] = set()
    samples: list[DatabaseSample] = report["database_samples"]
    publication_clock: Callable[[], datetime] = clock

    def check_source(
        index: int,
        phase: Literal["before", "after"],
        case_deadline: float,
        local: DemoOptions,
    ) -> None:
        try:
            unchanged(source, deadline=case_deadline, deadline_utc=local.deadline_utc)
        except Exception:
            report["failed_case_source_check"] = {"ordinal": index + 1, "phase": phase}
            raise

    def execute(index: int, _global_deadline: float) -> dict[str, Any]:
        nonlocal publication_clock
        start = time.monotonic()
        wall = clock()
        kind = "negative" if index % 2 else "positive"
        with clock.case() as (case_deadline, local):
            check_source(index, "before", case_deadline, local)
            actual = finite.run_case(owners, index, kind, local, case_deadline)
            clock()
            record = project(actual, index, kind)
            sample = None
            if index == 0 or (index + 1) % DATABASE_INTERVAL == 0:
                sample = database_sample(config, clock, index + 1, "cycle")
            check_source(index, "after", case_deadline, local)
            completed = clock()
            elapsed = time.monotonic() - start
            require(math.isfinite(elapsed) and elapsed >= 0, "invalid cycle latency")
            record.update(
                cycle_ordinal=index + 1,
                cycle_started_at=wall.isoformat(),
                cycle_completed_at=completed.isoformat(),
                case_deadline_utc=absolute_limit(local).isoformat(),
                cycle_elapsed_before_emission_seconds=elapsed,
                database_sample=sample,
            )
            publication_clock = phase_clock(case_deadline, local)
            return record

    def emit(record: dict[str, Any]) -> None:
        publication_clock()
        sink.event(record)
        report["cycles"] += 1
        fixtures.add(record["fixture"])
        report["fixtures_observed"] = sorted(fixtures)
        report["exact_replay_checks"] += record["exact_replay_checks"]
        if record["database_sample"] is not None:
            samples.append(record["database_sample"])
        # Optional operator progress. All authoritative data is already in the sink.
        sink.heartbeat.emit(
            {
                "event": "source_progress",
                "ordinal": record["cycle_ordinal"],
                "outcome": record["outcome"],
                "fixture": record["fixture"],
                "cycle_seconds": record["cycle_elapsed_before_emission_seconds"],
                "latest_sample": samples[-1] if samples else None,
            }
        )

    loop = run_loop(options, execute, time.monotonic, emit, started_at=started, wall_now=utc_now)
    last = loop.pop("last")
    if last and "cycle_ordinal" in last:
        last = {
            key: last[key] for key in ("cycle_ordinal", "fixture", "outcome", "ledger_head_sha256")
        }
    require(loop["cycles"] == report["cycles"], "published count differs from completed cases")
    report.update(loop, last=last, loop_stop_reason=loop["reason"])
    report["elapsed_through_loop_return_seconds"] = report.pop("elapsed_seconds")
    if report["state"] == "COMPLETED":
        require(
            report["cycles"] >= 2
            and report["exact_replay_checks"] == report["cycles"]
            and fixtures == {"positive", "negative"},
            "both complete published controls required",
        )
        samples.append(database_sample(config, clock, report["cycles"], "final"))
        report["execution_finished_at"] = clock().isoformat()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pg-bin", type=Path, required=True)
    parser.add_argument("--duration-seconds", type=float, required=True)
    parser.add_argument("--max-cycles", type=int, default=MAX_CYCLES)
    parser.add_argument("--window-seconds", type=int, default=30)
    parser.add_argument("--deadline-utc", type=parse_deadline_utc)
    args = parser.parse_args(argv)
    started, wall = time.monotonic(), utc_now()
    heartbeat = BoundedHeartbeat()
    server_run = source = sink = None
    report: dict[str, Any] = dict(
        state="FAILED",
        reason="setup_failed",
        cycles=0,
        fixtures_observed=[],
        exact_replay_checks=0,
        database_samples=[],
        server_stopped=False,
        source_unchanged=False,
        requested_duration_seconds=args.duration_seconds,
        requested_max_cycles=args.max_cycles,
        window_seconds=args.window_seconds,
        started_at=wall.isoformat(),
        source_interval=SOURCE_INTERVAL,
        sampled_database_limit_bytes=MAX_DATABASE_BYTES,
        diagnostic_limit_bytes=MAX_OUTPUT_BYTES,
        certification="HELD",
        qualification="UNQUALIFIED_LABORATORY",
    )
    try:
        options = options_for(
            args.duration_seconds, args.max_cycles, args.window_seconds, wall, args.deadline_utc
        )
        absolute = absolute_limit(options)
        report["deadline_utc"] = absolute.isoformat()
        deadline = started + min(options.duration_seconds, (absolute - wall).total_seconds())
        demo = DemoOptions(120, options.window_seconds, 7, options.deadline_utc)
        clock = OwnerClock(deadline, demo)
        output = validate_artifact_root(args.output)
        output.mkdir(parents=True, exist_ok=False, mode=0o700)
        sink = ReportSink(output, heartbeat)
        admit_window(deadline, demo, remaining_controls=2)
        source = fingerprint(deadline=deadline, deadline_utc=options.deadline_utc)
        clock()
        report["installed"] = check_installed(
            finite.current_python(),
            selected_environment(VerificationOptions()),
            deadline,
        )
        binaries = validate_server_binaries(args.pg_bin)
        admit_window(deadline, demo, remaining_controls=2)
        with owned_postgres(binaries, artifact_root=output / "server") as config:
            server_run = config.owned_root
            admit_window(deadline, demo, remaining_controls=2)
            campaign(config, options, started, clock, source, sink, report)
    except (KeyboardInterrupt, SystemExit) as exc:
        report.update(
            state="INTERRUPTED", reason="handled_cancellation", error_type=type(exc).__name__
        )
    except Exception as exc:
        report.update(
            state="FAILED", reason="execution_or_shutdown_failed", error_type=type(exc).__name__
        )
        if isinstance(exc, ValueError):
            report["error"] = str(exc)[:1024]
    if server_run is not None:
        try:
            report["lifecycle_sha256"] = lifecycle_receipt(server_run)
            report["server_stopped"] = True
        except Exception as exc:
            report.update(
                state="FAILED", reason="lifecycle_unconfirmed", lifecycle_error=type(exc).__name__
            )
    try:
        if source is not None:
            inspection = time.monotonic() + 15
            unchanged(source, deadline=inspection)
            require(fingerprint(deadline=inspection) == source, "final source identity changed")
            report["source_unchanged"] = "failed_case_source_check" not in report
        if report["state"] == "COMPLETED":
            require(
                report["source_unchanged"]
                and report["server_stopped"]
                and report["cycles"] == report["exact_replay_checks"] >= 2
                and report["fixtures_observed"] == ["negative", "positive"]
                and report["database_samples"][-1]["phase"] == "final",
                "mandatory campaign completion evidence missing",
            )
        recorded = utc_now()
        report.update(
            recorded_before_publication_at=recorded.isoformat(),
            wall_elapsed_before_publication_seconds=(recorded - wall).total_seconds(),
            elapsed_before_publication_seconds=time.monotonic() - started,
        )
    except Exception as exc:
        report.update(
            state="FAILED", reason="final_inspection_failed", inspection_error=type(exc).__name__
        )
    report.update(
        source=source,
        server_run=str(server_run) if server_run else None,
        argv=sys.argv if argv is None else [str(Path(__file__)), *argv],
    )
    published = False
    if sink is not None:
        try:
            sink.finish(report)
            published = True
        except Exception as exc:
            report.update(
                state="FAILED", reason="evidence_finalization_failed", error_type=type(exc).__name__
            )
    terminal = {k: report[k] for k in ("state", "reason", "cycles")} | {"published": published}
    try:
        terminal["recorded_after_publication_attempt_at"] = utc_now().isoformat()
        terminal["elapsed_before_terminal_stdout_seconds"] = time.monotonic() - started
    except Exception as exc:
        terminal["timing_error"] = type(exc).__name__
    try:
        heartbeat.emit(terminal)
    except Exception:  # noqa: S110 -- auxiliary stdout cannot reverse exclusive publication
        pass
    return 0 if published and report["state"] == "COMPLETED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
