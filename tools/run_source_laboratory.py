"""Two finite public-source synthetic missions through the v3 preparation/completion API."""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import math
import secrets
import sys
import time
import uuid
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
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
    BoundedHeartbeat,
    ReportSink,
    fingerprint,
    parse_deadline_utc,
    public_inputs,
    require,
    unchanged,
    utc_now,
    wait_after,
)
from verify_laboratory import Options as VerificationOptions  # noqa: E402
from verify_laboratory import check_installed, selected_environment  # noqa: E402

from zero_day.completion_dispatch import CompletionDispatcher  # noqa: E402
from zero_day.completion_dispatch import _payload as completion_payload  # noqa: E402
from zero_day.completion_dispatch import _result as completion_result  # noqa: E402
from zero_day.contracts import Hypothesis, Observation, Outcome  # noqa: E402
from zero_day.controller import laboratory_principals  # noqa: E402
from zero_day.durable_source_gate import DurableSourceGate  # noqa: E402
from zero_day.evidence import EvidenceAuthority, observation_digest  # noqa: E402
from zero_day.forecast_book import (  # noqa: E402
    FrozenForecastBundle,
    OutcomeBundle,
    ResolutionAuthority,
    ResolvedOutcome,
    ScoringAuthority,
    SubmissionAuthority,
    forecast_digest,
    outcome_digest,
    score_frozen,
)
from zero_day.isolation import SandboxRunner  # noqa: E402
from zero_day.job_queue import Job, JobQueue, JobStatus  # noqa: E402
from zero_day.ledger import ORDER, Stage, canonical  # noqa: E402
from zero_day.phased_controller import _packet_build  # noqa: E402
from zero_day.postgres import PostgresConfig, PostgresLedger  # noqa: E402
from zero_day.postgres_evidence import PostgresEvidenceLedger  # noqa: E402
from zero_day.postgres_forecast_book import PostgresForecastBook  # noqa: E402
from zero_day.preparation_dispatch import PreparationDispatcher  # noqa: E402
from zero_day.preparation_dispatch import _payload as preparation_payload  # noqa: E402
from zero_day.preparation_dispatch import _result as preparation_result  # noqa: E402
from zero_day.source_completion import (  # noqa: E402
    SourceCompletion,
    SourceCompletionPacket,
    SourceCompletionRequest,
)  # noqa: E402
from zero_day.source_controller import (  # noqa: E402
    SourceController,
    SourcePreparationReceipt,
    SourcePreparationRequest,
    _Checkpoint,
    source_preparation_digest,
)  # noqa: E402
from zero_day.source_evaluation import SourceEvaluator  # noqa: E402
from zero_day.source_gate import ObservationRef, SourceManifest  # noqa: E402
from zero_day.source_import import SourceImporter  # noqa: E402


def current_python() -> Path:
    path = Path(sys.executable).absolute()
    require(
        path in {ROOT / ".venv/bin/python", ROOT / ".venv314/bin/python"},
        "run with the current checkout regular installed virtual environment",
    )
    return path


@contextmanager
def capture_worker(sandbox: SandboxRunner) -> Iterator[dict[str, Any]]:
    """Capture the Synthesizer packet while delegating every sandbox call."""
    startup, run = sandbox.self_test, sandbox.run
    capture: dict[str, Any] = {"startups": [], "workers": []}
    pending_startup: dict[str, Any] | None = None

    def self_test(*a: Any, **kw: Any) -> Any:
        nonlocal pending_startup
        result = startup(*a, **kw)
        pending_startup = dataclasses.asdict(result)
        return result

    def observed(argv: list[str], **kw: Any) -> Any:
        nonlocal pending_startup
        cognitive = len(argv) == 4 and argv[1] == "-I" and Path(argv[2]).name == "worker.py"
        raw = Path(argv[3]).read_text() if cognitive else ""
        action = None
        if cognitive:
            try:
                request = json.loads(raw)
            except json.JSONDecodeError:
                request = None
            if type(request) is dict:
                action = request.get("action")
        started, wall = time.monotonic(), utc_now()
        result = run(argv, **kw)
        if action == "synthesize":
            if pending_startup is not None:
                capture["startups"].append(pending_startup)
                pending_startup = None
            capture["workers"].append(
                {
                    "argv": list(argv),
                    "input_raw": raw,
                    "input_sha256": hashlib.sha256(raw.encode()).hexdigest(),
                    "read_roots": [str(p) for p in kw["read_roots"]],
                    "result": dataclasses.asdict(result),
                    "stdout_sha256": hashlib.sha256(result.stdout.encode()).hexdigest(),
                    "stderr_sha256": hashlib.sha256(result.stderr.encode()).hexdigest(),
                    "started_at": wall.isoformat(),
                    "returned_at": utc_now().isoformat(),
                    "elapsed_through_sandbox_return_seconds": time.monotonic() - started,
                }
            )
        return result

    for name, method in (("self_test", self_test), ("run", observed)):
        setattr(sandbox, name, method)
    try:
        yield capture
    finally:
        for name, method in (("self_test", startup), ("run", run)):
            setattr(sandbox, name, method)


def make_owners(config: PostgresConfig, clock: Callable[[], datetime]) -> SimpleNamespace:
    schema = "genesis_source_cli_" + uuid.uuid4().hex
    ea, sa, ra, sc = (
        EvidenceAuthority(),
        SubmissionAuthority(),
        ResolutionAuthority(),
        ScoringAuthority(),
    )
    clock()
    evidence = PostgresEvidenceLedger(config, schema=schema, authority=ea)
    clock()
    book = PostgresForecastBook(
        config,
        schema=schema,
        submission_authority=sa,
        resolution_authority=ra,
        scoring_authority=sc,
    )
    clock()
    gate = DurableSourceGate(
        evidence, book, evidence_authority=ea, submission_authority=sa, clock=clock
    )
    clock()
    ledger = PostgresLedger(config, schema=schema)
    sandbox = SandboxRunner()
    prepare = SourceController(ledger, gate, sandbox)
    evaluator = SourceEvaluator(gate, resolution_authority=ra, scoring_authority=sc)
    return SimpleNamespace(
        schema=schema,
        evidence=evidence,
        book=book,
        gate=gate,
        ledger=ledger,
        sandbox=sandbox,
        prepare=prepare,
        complete=SourceCompletion(prepare, evaluator),
        evaluator=evaluator,
        importer=SourceImporter(evidence, clock=clock),
        ea=ea,
        sa=sa,
    )


def import_public_sources(
    owners: SimpleNamespace, index: int, kind: str, now: Callable[[], datetime]
) -> tuple[SourceManifest, list[dict[str, Any]]]:
    require(kind in {"positive", "negative"}, "fixed public fixture required")
    records = []
    refs = []
    for number in range(24):
        now()
        identity = f"source-{index}-{number:02d}"
        raw = canonical(
            {
                "format_version": 1,
                "synthetic": True,
                "statement": f"Public synthetic engineering source {index}:{number}.",
                "value": 0.8 if kind == "positive" else 0.5,
                "baseline_probability": 0.5,
            }
        ).encode()
        digest = hashlib.sha256(raw).hexdigest()
        receipt = owners.importer.import_bound_bytes(
            identity, f"cycle-{index}", f"obs-{number:02d}", raw, digest, authority=owners.ea
        )
        ref = ObservationRef.from_binding(owners.gate.scope, receipt)
        require(ref.source_sha256 == digest, "source import changed exact source bytes")
        refs.append(ref)
        records.append(
            {"raw_utf8": raw.decode(), "sha256": digest, "binding": receipt.model_dump(mode="json")}
        )
    return SourceManifest(refs=tuple(refs)), records


def validate_worker(
    capture: dict[str, Any],
    preparation: SourcePreparationRequest,
    frozen: FrozenForecastBundle,
    kind: str,
    *,
    require_spawn: bool = True,
    require_unix_socket: bool = True,
) -> None:
    require(
        len(capture["startups"]) == len(capture["workers"]) == 1,
        "one actual startup and dispatch required",
    )
    startup = capture["startups"][0]
    checks = startup["checks"]
    require(
        startup["backend"] == "macos-seatbelt" and checks and all(c["passed"] for c in checks),
        "actual sandbox controls did not pass",
    )
    names = {c["name"] for c in checks}
    require(
        {
            "authorized-execution",
            "deny-parent-process-environment",
            *(("deny-process-spawn",) if require_spawn else ()),
            "deny-outside-write",
            "deny-loopback-network",
            *(("deny-unix-socket",) if require_unix_socket else ()),
        }
        <= names,
        "required startup controls missing",
    )
    denied = {Path(n.removeprefix("deny-read:")).name for n in names if n.startswith("deny-read:")}
    require(
        {"fixtures.py", "synthetic-credentials", "synthetic-answer-key"} <= denied,
        "required synthetic canary denials missing",
    )
    worker = capture["workers"][0]
    request = json.loads(worker["input_raw"])
    require(
        worker["result"]["returncode"] == 0 and worker["read_roots"] == [],
        "worker execution failed",
    )
    require(
        set(request) == {"action", "mission", "observations"}
        and request["action"] == "synthesize"
        and request["mission"] == {"max_candidates": 3, "max_generations": 1},
        "unexpected worker input",
    )
    observations = tuple(
        Observation.model_validate_json(json.dumps(o)) for o in request["observations"]
    )
    require(
        tuple(o.observation_id for o in observations)
        == tuple(r.observation_id for r in preparation.manifest.refs)
        and tuple(o.source_sha256 for o in observations)
        == tuple(r.source_sha256 for r in preparation.manifest.refs),
        "worker observation provenance differs",
    )
    require(
        tuple(observation_digest(o) for o in observations)
        == tuple(r.observation_sha256 for r in preparation.manifest.refs),
        "worker observation content differs from source binding",
    )
    response = json.loads(worker["result"]["stdout"])
    require(set(response) == {"hypotheses"}, "unexpected worker reply envelope")
    hypotheses = tuple(
        Hypothesis.model_validate_json(json.dumps(h)) for h in response["hypotheses"]
    )
    require(
        tuple(h.hypothesis_id for h in hypotheses)
        == tuple(c.candidate_id for c in frozen.candidates)
        and all(
            all(p.probability == h.probability for p in c.predictions)
            for h, c in zip(hypotheses, frozen.candidates, strict=True)
        ),
        "frozen predictions differ from actual worker reply",
    )

    expected = (0.8, 1 - 0.8, 0.5) if kind == "positive" else (0.5,)
    require(
        len(hypotheses) == len(expected)
        and all(
            math.isclose(h.probability, p, rel_tol=0, abs_tol=1e-15)
            for h, p in zip(hypotheses, expected, strict=True)
        ),
        "actual worker probabilities differ from the public source control",
    )


def validate_checkpoint_worker(capture: dict[str, Any], events: list[Any]) -> None:
    require(
        len(events) >= 3 and events[2].stage is Stage.SYNTHESIZED,
        "canonical synthesis checkpoint missing",
    )
    checkpoint = _Checkpoint.model_validate_json(events[2].payload_json)
    response = json.loads(capture["workers"][0]["result"]["stdout"])
    hypotheses = tuple(
        Hypothesis.model_validate_json(json.dumps(h)) for h in response["hypotheses"]
    )
    require(
        hypotheses == checkpoint.synthesis.hypotheses,
        "raw worker claims differ from canonical synthesis checkpoint",
    )


def export_models(models: Mapping[str, BaseModel]) -> dict[str, Any]:
    """Revalidate the finite export contracts; consistency does not authenticate origin."""
    allowed = (
        SourcePreparationRequest,
        SourcePreparationReceipt,
        FrozenForecastBundle,
        SourceCompletionRequest,
        OutcomeBundle,
        SourceCompletionPacket,
    )
    bodies: dict[str, Any] = {}
    hashes: dict[str, str] = {}
    for name, model in models.items():
        require(type(model) in allowed, "unsupported source demonstration export contract")
        wire = model.model_dump_json(warnings="error")
        validated = type(model).model_validate_json(wire)
        require(
            validated.model_dump_json(warnings="error") == wire,
            "source export does not roundtrip identically",
        )
        bodies[name] = json.loads(wire)
        hashes[name] = hashlib.sha256(wire.encode()).hexdigest()
    return {**bodies, "model_sha256": hashes}


def queue_receipt(
    job: Job, expected_payload: dict[str, Any], expected_result: dict[str, str]
) -> dict[str, Any]:
    """Retain exact durable acknowledgements, excluding leases and secret keys."""
    require(
        job.status is JobStatus.SUCCEEDED
        and job.attempts == job.max_attempts == 1
        and job.payload_json == canonical(expected_payload)
        and job.result_json == canonical(expected_result)
        and job.error_code is None,
        "queue acknowledgement differs from one-attempt durable result",
    )
    return {
        "job_id": job.job_id,
        "status": job.status.value,
        "attempts": job.attempts,
        "max_attempts": job.max_attempts,
        "payload_json": job.payload_json,
        "result_json": job.result_json,
        "error_code": job.error_code,
    }


def run_case(
    owners: SimpleNamespace,
    index: int,
    kind: str,
    options: DemoOptions,
    deadline: float,
    dispatch_mode: str = "direct",
) -> dict[str, Any]:
    require(dispatch_mode in {"direct", "queued"}, "unsupported dispatch mode")
    admit_window(deadline, options, remaining_controls=1)
    now = phase_clock(deadline, options)
    manifest, sources = import_public_sources(owners, index, kind, now)
    # Import time must not silently consume the future prediction window.
    mission, _, baseline, _ = public_inputs(index, kind, now(), options.window_seconds, 7)
    mission = mission.model_copy(
        update={"max_steps": 7, "max_candidates": 3, "max_generations": 1, "max_counterqueries": 0}
    )
    preparation = SourcePreparationRequest(
        format_version=3,
        mission=mission,
        manifest=manifest,
        baseline_name="public-synthetic-cutoff-half",
        baseline=baseline,
    )
    build = _packet_build()
    definition = source_preparation_digest(preparation)
    now()
    queue = (
        JobQueue(owners.ledger.config, schema=owners.schema) if dispatch_mode == "queued" else None
    )
    preparation_ack = None
    with capture_worker(owners.sandbox) as capture:
        if queue is None:
            prepared = owners.prepare.prepare(
                preparation, principals=laboratory_principals(mission, now=now())
            )
        else:
            preparation_dispatcher = PreparationDispatcher(queue, owners.prepare, clock=now)
            preparation_dispatcher.enqueue(
                preparation, principals=laboratory_principals(mission, now=now())
            )
            acknowledged = preparation_dispatcher.run_once(
                preparation,
                "source-lab-preparation",
                principals=laboratory_principals(mission, now=now()),
            )
            if acknowledged is None:
                raise ValueError("preparation queue claim unavailable")
            prepared = owners.prepare.historical(
                preparation, principals=laboratory_principals(mission, now=now())
            )
            persisted = queue.inspect(mission.tenant_id, mission.mission_id, acknowledged.job_id)
            require(persisted == acknowledged, "preparation queue readback differs")
            preparation_ack = queue_receipt(
                acknowledged, preparation_payload(preparation), preparation_result(prepared)
            )
    prepared_at = now()
    frozen = owners.book.frozen(mission.tenant_id, mission.mission_id, authority=owners.sa)
    require(
        type(frozen) is FrozenForecastBundle
        and prepared.definition_sha256 == definition
        and prepared.admission.forecast == frozen
        and frozen.dataset_sha256 == manifest.sha256()
        and frozen.cutoff == mission.cutoff
        and frozen.baseline == baseline
        and frozen.baseline_name == preparation.baseline_name
        and frozen.forecast_at <= prepared_at <= mission.cutoff,
        "prepared source forecast differs from its definition or timing",
    )
    validate_worker(capture, preparation, frozen, kind)
    now()
    resolved = wait_after(
        mission.cutoff,
        deadline,
        deadline_utc=options.deadline_utc,
        utc_now=utc_now,
        monotonic=time.monotonic,
    )
    require(mission.cutoff < resolved <= now(), "actual post-cutoff UTC resolution required")
    # Fixtures publicly predetermine the labels; public_inputs already created
    # fixed sample/observation objects (discarded above). The actual OutcomeBundle
    # and resolution timestamps materialize here, after freeze and strict wait.
    outcomes = OutcomeBundle(
        tenant_id=mission.tenant_id,
        mission_id=mission.mission_id,
        forecast_sha256=forecast_digest(frozen),
        outcomes=tuple(
            ResolvedOutcome(
                case_id=p.case_id, outcome=1 if kind == "positive" else i % 2, resolved_at=resolved
            )
            for i, p in enumerate(baseline)
        ),
    )
    completion = SourceCompletionRequest(
        format_version=3,
        preparation=preparation,
        definition_sha256=definition,
        checkpoint_sha256=prepared.checkpoint_sha256,
        admission_sha256=prepared.admission.admission_sha256,
        outcomes=outcomes,
    )
    completion_ack = None
    if queue is None:
        packet = owners.complete.complete(
            completion, principals=laboratory_principals(mission, now=now())
        )
    else:
        # A process-local key binds the trusted request without disclosing its labels
        # through the queue. It is deliberately never written to the artifact.
        binding_key = secrets.token_bytes(32)
        completion_dispatcher = CompletionDispatcher(
            queue, owners.complete, clock=now, binding_key=binding_key
        )
        completion_dispatcher.enqueue(
            completion, principals=laboratory_principals(mission, now=now())
        )
        acknowledged = completion_dispatcher.run_once(
            completion,
            "source-lab-completion",
            principals=laboratory_principals(mission, now=now()),
        )
        if acknowledged is None:
            raise ValueError("completion queue claim unavailable")
        packet = owners.complete.historical_completion(
            completion, principals=laboratory_principals(mission, now=now())
        )
        persisted = queue.inspect(mission.tenant_id, mission.mission_id, acknowledged.job_id)
        require(persisted == acknowledged, "completion queue readback differs")
        completion_ack = queue_receipt(
            acknowledged,
            completion_payload(completion, binding_key),
            completion_result(packet, completion, binding_key),
        )
    completed_at = now()
    # Reopen ledger/controller wrappers and their database connections. Gate,
    # book and evaluator owners are retained; this is not a fresh-process replay.
    reopened = SourceController(
        PostgresLedger(owners.ledger.config, schema=owners.schema), owners.gate, SandboxRunner()
    )
    evaluator = owners.evaluator
    historical = SourceCompletion(reopened, evaluator).historical_completion(
        completion, principals=laboratory_principals(mission, now=now())
    )
    events = owners.ledger.history(mission.tenant_id, mission.mission_id)
    validate_checkpoint_worker(capture, events)
    now()
    expected = Outcome.HELD if kind == "positive" else Outcome.NO_DISCOVERY
    require(
        type(packet) is SourceCompletionPacket
        and historical == packet
        and packet.arbitration.outcome is expected
        and packet.definition_sha256 == definition
        and packet.checkpoint_sha256 == prepared.checkpoint_sha256
        and packet.manifest == manifest
        and packet.evaluation.admission_sha256 == prepared.admission.admission_sha256
        and packet.evaluation.forecast_sha256 == forecast_digest(frozen)
        and packet.evaluation.outcomes_sha256 == outcome_digest(outcomes)
        and packet.evaluation.score == score_frozen(frozen, outcomes)
        and all(getattr(packet, k) == v for k, v in build.items())
        and packet.stage_history == (*ORDER, Stage(expected.value))
        and tuple(e.stage for e in events) == packet.stage_history
        and events[-1].sha256 == packet.ledger_head_sha256
        and not owners.ledger.has_pending(mission.tenant_id, mission.mission_id),
        "completion/reopen differs from canonical scores, origin build or persisted mission",
    )
    exports = {
        "preparation": preparation,
        "prepared": prepared,
        "frozen": frozen,
        "completion": completion,
        "outcomes": outcomes,
        "packet": packet,
    }
    receipt = {
        **export_models(exports),
        "index": index,
        "fixture": kind,
        "sources": sources,
        "origin_build": build,
        "origin_build_limit": "Observed build; packet fields alone do not authenticate origin.",
        "historical_packet": historical.model_dump(mode="json"),
        "worker_capture": capture,
        "events": [dataclasses.asdict(e) for e in events],
        "prepared_at": prepared_at.isoformat(),
        "resolved_at": resolved.isoformat(),
        "completed_at": completed_at.isoformat(),
        "canonical_scores_recomputed": True,
        "certification": "HELD",
        "qualification": "UNQUALIFIED_LABORATORY",
    }
    if queue is not None:
        receipt["dispatch_mode"] = "queued"
        receipt["queue_acknowledgements"] = {
            "preparation": preparation_ack,
            "completion": completion_ack,
        }
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pg-bin", type=Path, required=True)
    parser.add_argument("--duration-seconds", type=float, default=120)
    parser.add_argument("--window-seconds", type=int, default=10)
    parser.add_argument("--deadline-utc", type=parse_deadline_utc)
    parser.add_argument("--dispatch-mode", choices=("direct", "queued"), default="direct")
    args = parser.parse_args(argv)
    started, wall = time.monotonic(), utc_now()
    heartbeat = BoundedHeartbeat()
    sink = source = server_run = options = None
    report: dict[str, Any] = {
        "state": "FAILED",
        "reason": "setup_failed",
        "cycles": 0,
        "source_unchanged": False,
        "server_stopped": False,
    }
    try:
        options = DemoOptions(args.duration_seconds, args.window_seconds, 7, args.deadline_utc)
        deadline = started + options.duration_seconds
        output = validate_artifact_root(args.output)
        output.mkdir(parents=True, exist_ok=False)
        output.chmod(0o700)
        sink = ReportSink(output, heartbeat)
        admit_window(deadline, options, remaining_controls=2)
        source = fingerprint(deadline=deadline, deadline_utc=options.deadline_utc)
        report["installed"] = check_installed(
            current_python(), selected_environment(VerificationOptions()), deadline
        )
        args.pg_bin = validate_server_binaries(args.pg_bin)
        admit_window(deadline, options, remaining_controls=2)
        with owned_postgres(args.pg_bin, artifact_root=output / "server") as config:
            server_run = config.owned_root
            admit_window(deadline, options, remaining_controls=2)
            owners = make_owners(config, phase_clock(deadline, options))
            for index, kind in enumerate(("positive", "negative")):
                if args.dispatch_mode == "direct":
                    sink.event(run_case(owners, index, kind, options, deadline))
                else:
                    sink.event(run_case(owners, index, kind, options, deadline, args.dispatch_mode))
                report["cycles"] += 1
            report["execution_finished_at"] = phase_clock(deadline, options)().isoformat()
            report.update(state="COMPLETED", reason="both_source_bound_public_controls")
    except (KeyboardInterrupt, SystemExit) as exc:
        report.update(
            state="INTERRUPTED", reason="handled_cancellation", error_type=type(exc).__name__
        )
    except Exception as exc:
        report.update(
            state="FAILED", reason="execution_or_shutdown_failed", error_type=type(exc).__name__
        )
    if server_run is not None:
        try:
            report["lifecycle_sha256"] = lifecycle_receipt(server_run)
            report["server_stopped"] = True
        except Exception as exc:
            report.update(
                state="FAILED", reason="lifecycle_unconfirmed", error_type=type(exc).__name__
            )
    if source is not None:
        try:
            inspection = time.monotonic() + 15
            unchanged(source, deadline=inspection)
            require(fingerprint(deadline=inspection) == source, "source identity changed")
            report["source_unchanged"] = True
        except Exception as exc:
            report.update(
                state="FAILED", reason="source_identity_unconfirmed", error_type=type(exc).__name__
            )
    recorded = utc_now()
    report.update(
        source=source,
        server_run=str(server_run) if server_run else None,
        argv=sys.argv if argv is None else [str(Path(__file__)), *argv],
        requested_work_seconds=args.duration_seconds,
        started_at=wall.isoformat(),
        recorded_before_publication_at=recorded.isoformat(),
        elapsed_before_publication_seconds=time.monotonic() - started,
        wall_elapsed_before_publication_seconds=(recorded - wall).total_seconds(),
        deadline_utc=options.deadline_utc.isoformat() if options and options.deadline_utc else None,
        certification="HELD",
        qualification="UNQUALIFIED_LABORATORY",
    )
    published = None
    publication_committed = False
    publication_clock_error = None
    if sink is not None:
        try:
            sink.finish(report)
        except Exception as exc:
            report.update(
                state="FAILED", reason="evidence_finalization_failed", error_type=type(exc).__name__
            )
        else:
            publication_committed = True
            try:
                published = utc_now().isoformat()
            except Exception as exc:
                publication_clock_error = type(exc).__name__
    terminal_elapsed = None
    terminal_timing_error = None
    try:
        terminal_elapsed = time.monotonic() - started
    except Exception as exc:
        terminal_timing_error = type(exc).__name__
    terminal = {
        "state": report["state"],
        "reason": report["reason"],
        "cycles": report["cycles"],
        "publication_finished_at": published,
        "publication_clock_error": publication_clock_error,
        "elapsed_before_terminal_stdout_seconds": terminal_elapsed,
        "terminal_timing_error": terminal_timing_error,
    }
    try:
        heartbeat.emit(terminal)
    except Exception:  # noqa: S110 -- best-effort output after the commit point
        pass
    return (
        0
        if (
            report["state"] == "COMPLETED"
            and report["cycles"] == 2
            and report["source_unchanged"]
            and report["server_stopped"]
            and publication_committed
        )
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
