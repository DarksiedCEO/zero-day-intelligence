"""Injected sustained-driver contracts, not native soak execution evidence."""

import importlib.util
import json
import sys
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest


def load():
    path = Path(__file__).resolve().parents[1] / "tools/soak_phased_laboratory.py"
    assert path.is_file(), "the actual phased API soak driver is not implemented"
    spec = importlib.util.spec_from_file_location("soak_phased_laboratory", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "changes",
    [
        {"duration_seconds": True},
        {"duration_seconds": float("nan")},
        {"duration_seconds": float("inf")},
        {"duration_seconds": 0},
        {"duration_seconds": 32401},
        {"max_cycles": True},
        {"max_cycles": 1},
        {"max_cycles": 10001},
        {"seed": True},
        {"seed": 2**63},
        {"window_seconds": 1},
        {"window_seconds": 31},
        {"deadline_utc": datetime(2026, 1, 1)},
    ],
)
def test_invalid_requests_never_admit_a_soak(changes):
    tool = load()
    values = dict(duration_seconds=60, max_cycles=2, seed=7, window_seconds=2, deadline_utc=None)
    with pytest.raises(ValueError):
        tool.make_options(**(values | changes))


def setup_run(tmp_path, monkeypatch):
    tool = load()
    output = tmp_path / "soak"
    now = [datetime(2026, 11, 29, 18, tzinfo=UTC)]
    events, indices, deadlines, database_reads = [], [], [], []
    controls = SimpleNamespace(
        fail_at=None,
        oversized=False,
        source_drift=False,
        shutdown_fault=False,
        startup_jump=False,
        metadata_fault=False,
    )
    pin = {"commit": "a" * 40, "tree": "b" * 40, "files": {"fake": "c" * 64}}
    monkeypatch.setattr(tool, "utc_now", lambda: now[0])
    # Scope injected time consistently across the reused canonical CLI helpers.
    # The production driver never replaces these module clocks.
    monkeypatch.setattr(sys.modules[tool.phase_clock.__module__], "utc_now", lambda: now[0])
    monkeypatch.setattr(tool, "validate_artifact_root", lambda _: output)
    monkeypatch.setattr(tool, "fingerprint", lambda **kwargs: dict(pin))

    def unchanged(*args, **kwargs):
        if controls.source_drift:
            raise ValueError("synthetic source drift")

    monkeypatch.setattr(tool, "unchanged", unchanged)
    owned = output / "server/run-control"

    class Config:
        owned_root = owned

        @contextmanager
        def connect(self):
            class Database:
                def execute(self, sql):
                    database_reads.append(sql)
                    return SimpleNamespace(
                        fetchone=lambda: (
                            tool.MAX_DATABASE_BYTES + 1 if controls.oversized else 8192,
                        )
                    )

            yield Database()

    @contextmanager
    def server(*args, **kwargs):
        events.append("server_start")
        owned.mkdir(parents=True)
        if controls.startup_jump:
            now[0] += timedelta(hours=1)
        try:
            yield Config()
        finally:
            record = {
                "lifecycle_version": 2,
                "server_started": True,
                "stopped": True,
                "faults": [],
                "processes": [
                    {
                        "parent_owned": True,
                        "pid": 47,
                        "started": True,
                        "ready": True,
                        "reaped": True,
                        "returncode": 0,
                        "shutdown": {
                            "method": "Popen.send_signal",
                            "signal": 2,
                            "attempted": True,
                            "forced": False,
                        },
                    }
                ],
            }
            (owned / "lifecycle.json").write_text(json.dumps(record))
            events.append("server_stop")
            if controls.shutdown_fault:
                raise ValueError("synthetic shutdown fault")

    monkeypatch.setattr(tool, "owned_postgres", server)
    monkeypatch.setattr(tool, "PostgresLedger", lambda *args, **kwargs: object())
    monkeypatch.setattr(tool, "PostgresForecastBook", lambda *args, **kwargs: object())
    monkeypatch.setattr(tool, "PhasedController", lambda *args, **kwargs: object())
    monkeypatch.setattr(tool, "check_replay", lambda *args, **kwargs: {"exact_replay_checks": 1})

    def run_case(controller, index, kind, options, deadline):
        if controls.fail_at == len(indices):
            raise ValueError("synthetic case failure")
        indices.append(index)
        deadlines.append(deadline)
        events.append(kind)
        return {
            "index": index,
            "fixture": kind,
            "outcome": "HELD" if kind == "positive" else "NO_DISCOVERY",
            "certification": "HELD",
            "qualification": "UNQUALIFIED_LABORATORY",
        }

    monkeypatch.setattr(tool, "run_case", run_case)
    args = [
        "--output",
        "unused",
        "--pg-bin",
        "unused",
        "--duration-seconds",
        "60",
        "--max-cycles",
        "2",
        "--window-seconds",
        "2",
    ]
    return tool, args, output, now, events, indices, deadlines, database_reads, controls


def test_actual_case_delegate_alternates_and_preserves_metrics(tmp_path, monkeypatch):
    tool, args, output, now, events, indices, deadlines, reads, controls = setup_run(
        tmp_path, monkeypatch
    )
    assert tool.main(args) == 0
    assert [v for v in events if v in {"positive", "negative"}] == ["negative", "positive"]
    assert indices[1] == indices[0] + 1 and len(set(indices)) == 2
    assert events[-1] == "server_stop"
    summary = json.loads((output / "summary.json").read_text())
    assert summary["cycles"] == 2 and summary["actual_resolved_cases"] == 48
    assert summary["fixtures_observed"] == ["negative", "positive"]
    assert summary["exact_replay_checks"] == 1
    assert summary["cycle_latency_before_emission_seconds"]["count"] == 2
    assert "cycle_latency_seconds" not in summary
    records = [json.loads(line) for line in (output / "cycles.jsonl").read_text().splitlines()]
    assert len(records) == 2
    for record in records:
        assert record["cycle_elapsed_before_emission_seconds"] >= record["run_case_elapsed_seconds"]
        assert "cycle_elapsed_seconds" not in record
    assert summary["certification"] == "HELD" and summary["source_unchanged"] is True
    assert reads == ["SELECT pg_database_size(current_database())"]


def test_database_size_is_sampled_first_and_every_tenth_case(tmp_path, monkeypatch):
    tool, args, output, now, events, indices, deadlines, reads, controls = setup_run(
        tmp_path, monkeypatch
    )
    assert tool.main([*args, "--max-cycles", "12"]) == 0
    assert len(indices) == 12 and len(reads) == 2
    records = [json.loads(line) for line in (output / "cycles.jsonl").read_text().splitlines()]
    assert [r["cycle_ordinal"] for r in records if r["database_bytes"] is not None] == [0, 10]


def test_replay_sequences_run_first_and_every_twenty_fifth_cycle(tmp_path, monkeypatch):
    tool, args, output, now, events, indices, deadlines, reads, controls = setup_run(
        tmp_path, monkeypatch
    )
    assert tool.main([*args, "--max-cycles", "26"]) == 0
    summary = json.loads((output / "summary.json").read_text())
    assert summary["exact_replay_checks"] == 2
    assert "model_dispatch_count" not in summary


def test_case_admission_never_exceeds_120_second_local_budget(tmp_path, monkeypatch):
    tool, args, output, now, events, indices, deadlines, reads, controls = setup_run(
        tmp_path, monkeypatch
    )
    before = tool.time.monotonic()
    assert tool.main([*args, "--duration-seconds", "3000"]) == 0
    assert all(0 < deadline - before < 121 for deadline in deadlines)


def test_new_case_controllers_retain_one_shared_storage_and_role_owner(tmp_path, monkeypatch):
    tool, args, output, now, events, indices, deadlines, reads, controls = setup_run(
        tmp_path, monkeypatch
    )
    constructions = []

    def controller(ledger, book, sandbox, **kwargs):
        value = object()
        constructions.append((value, ledger, book, kwargs))
        return value

    monkeypatch.setattr(tool, "PhasedController", controller)
    assert tool.main(args) == 0
    assert constructions[0][0] is not constructions[1][0]
    assert constructions[0][1] is constructions[1][1]
    assert constructions[0][2] is constructions[1][2]
    for role in ("submission_authority", "resolution_authority", "scoring_authority"):
        assert constructions[0][3][role] is constructions[1][3][role]


def test_first_failure_stops_without_retry_and_preserves_completed_count(tmp_path, monkeypatch):
    tool, args, output, now, events, indices, deadlines, reads, controls = setup_run(
        tmp_path, monkeypatch
    )
    controls.fail_at = 1
    assert tool.main(args) == 1
    report = json.loads((output / "summary.json").read_text())
    assert report["cycles"] == 1 and report["state"] == "FAILED"
    assert len(indices) == 1 and events[-1] == "server_stop"


@pytest.mark.parametrize("fixtures", [[], ["positive"], ["positive", "positive"]])
def test_zero_one_or_single_fixture_execution_never_passes(tmp_path, monkeypatch, fixtures):
    tool, args, output, now, events, indices, deadlines, reads, controls = setup_run(
        tmp_path, monkeypatch
    )

    def partial(options, execute, monotonic, emit, **kwargs):
        for ordinal, kind in enumerate(fixtures):
            emit(
                {
                    "index": ordinal,
                    "cycle_ordinal": ordinal,
                    "fixture": kind,
                    "outcome": "HELD",
                    "cycle_elapsed_before_emission_seconds": 0.1,
                    "exact_replay_checks": 0,
                    "database_bytes": None,
                }
            )
        return {
            "state": "COMPLETED",
            "reason": "injected partial",
            "cycles": len(fixtures),
            "elapsed_seconds": 0.1,
        }

    monkeypatch.setattr(tool, "run_loop", partial)
    assert tool.main(args) == 1
    assert json.loads((output / "summary.json").read_text())["state"] == "FAILED"


@pytest.mark.parametrize("fault", ["oversized", "shutdown_fault", "source_drift"])
def test_resource_or_closure_failure_cannot_publish_success(tmp_path, monkeypatch, fault):
    tool, args, output, now, events, indices, deadlines, reads, controls = setup_run(
        tmp_path, monkeypatch
    )
    setattr(controls, fault, True)
    assert tool.main(args) == 1
    assert json.loads((output / "summary.json").read_text())["state"] == "FAILED"
    assert events[-1] == "server_stop"


def test_startup_clock_jump_never_constructs_mission_owners(tmp_path, monkeypatch):
    tool, args, output, now, events, indices, deadlines, reads, controls = setup_run(
        tmp_path, monkeypatch
    )
    cutoff = now[0] + timedelta(minutes=1)
    controls.startup_jump = True
    monkeypatch.setattr(tool, "PostgresLedger", lambda *_a, **_kw: pytest.fail("owner constructed"))
    assert tool.main([*args, "--deadline-utc", cutoff.isoformat()]) == 1
    assert not indices and events[-1] == "server_stop"


def test_existing_output_and_metadata_failure_do_not_publish_success(tmp_path, monkeypatch):
    tool, args, output, now, events, indices, deadlines, reads, controls = setup_run(
        tmp_path, monkeypatch
    )

    def unavailable(*args, **kwargs):
        raise OSError("synthetic metadata failure")

    monkeypatch.setattr(tool.ReportSink, "finish_heartbeat", unavailable)
    assert tool.main(args) == 1
    assert not (output / "summary.json").exists()
    (output / "summary.json").write_text("retained existing result")
    assert tool.main(args) == 1
    assert (output / "summary.json").read_text() == "retained existing result"


def test_diagnostic_capacity_stops_without_another_case(tmp_path, monkeypatch):
    tool, args, output, now, events, indices, deadlines, reads, controls = setup_run(
        tmp_path, monkeypatch
    )
    reporting = sys.modules[tool.ReportSink.__module__]
    monkeypatch.setattr(reporting, "MAX_OUTPUT_BYTES", 32768)
    monkeypatch.setattr(reporting, "REPORT_RESERVE_BYTES", 8192)
    original = tool.run_case

    def large(*args, **kwargs):
        return dict(original(*args, **kwargs), payload="x" * 30000)

    monkeypatch.setattr(tool, "run_case", large)
    assert tool.main(args) == 1
    assert len(indices) == 1
    assert json.loads((output / "summary.json").read_text())["state"] == "FAILED"


@pytest.mark.parametrize(
    "fault", [None, "head", "packet", "frozen", "tenant_id", "mission_id", "receipt_type"]
)
def test_exact_replay_uses_typed_exports_and_fresh_grants(fault):
    import hashlib

    tool = load()
    from run_phased_laboratory import public_inputs

    from zero_day.contracts import Outcome
    from zero_day.forecast_book import (
        CandidateForecast,
        CaseProbability,
        FrozenForecastBundle,
        OutcomeBundle,
        ResolvedOutcome,
        forecast_digest,
        outcome_digest,
        score_frozen,
    )
    from zero_day.phased_controller import (
        CompletionRequest,
        PhasedIntelligencePacket,
        PreparationReceipt,
        PreparationRequest,
        preparation_digest,
    )
    from zero_day.primitives import CandidateResult

    start = datetime(2026, 11, 29, 18, tzinfo=UTC)
    mission, observations, baseline, source = public_inputs(1, "positive", start, 2, 7)
    request = PreparationRequest(
        mission=mission,
        observations=observations,
        baseline=baseline,
        dataset_sha256=hashlib.sha256(source).hexdigest(),
        baseline_name="public-cutoff-half",
    )
    frozen = FrozenForecastBundle(
        tenant_id=mission.tenant_id,
        mission_id=mission.mission_id,
        cutoff=mission.cutoff,
        forecast_at=start,
        dataset_sha256=request.dataset_sha256,
        baseline_name=request.baseline_name,
        baseline=baseline,
        candidates=(
            CandidateForecast(
                candidate_id="candidate",
                predictions=tuple(
                    CaseProbability(case_id=p.case_id, probability=0.8) for p in baseline
                ),
            ),
        ),
    )
    outcomes = OutcomeBundle(
        tenant_id=mission.tenant_id,
        mission_id=mission.mission_id,
        forecast_sha256=forecast_digest(frozen),
        outcomes=tuple(
            ResolvedOutcome(case_id=p.case_id, outcome=1, resolved_at=start + timedelta(seconds=3))
            for p in baseline
        ),
    )
    complete = CompletionRequest(preparation=request, outcomes=outcomes)
    scores = score_frozen(frozen, outcomes)
    stages = (
        "STARTED",
        "SCOUTED",
        "SYNTHESIZED",
        "EXPERIMENTED",
        "CHALLENGED",
        "ARBITRATED",
        "HELD",
    )
    packet = PhasedIntelligencePacket(
        tenant_id=mission.tenant_id,
        mission_id=mission.mission_id,
        outcome=Outcome.HELD,
        reason="Public synthetic unit fixture",
        baseline_id=request.baseline_name,
        runtime_id="unit-control",
        code_sha256="a" * 64,
        primitive_registry_sha256="b" * 64,
        definition_sha256=preparation_digest(request),
        source_sha256=(request.dataset_sha256,),
        forecast_sha256=forecast_digest(frozen),
        outcomes_sha256=outcome_digest(outcomes),
        observations_count=24,
        hypotheses_count=1,
        evaluations=tuple(
            CandidateResult(hypothesis_id=s.candidate_id, summary=s.summary) for s in scores.scores
        ),
        concerns=("Public synthetic control",),
        stage_history=stages,
        ledger_head_sha256="e" * 64,
    )
    ready = PreparationReceipt(
        status="FROZEN",
        reason="Public synthetic unit fixture",
        tenant_id=mission.tenant_id,
        mission_id=mission.mission_id,
        definition_sha256=preparation_digest(request),
        forecast_sha256=forecast_digest(frozen),
        stage_history=stages,
        ledger_head_sha256="e" * 64,
    )
    grants = []

    class Controller:
        submission = object()

        def prepare(self, supplied, *, principals):
            assert supplied == request
            grants.append(principals)
            changes = {"ledger_head_sha256": "0" * 64} if fault == "head" else {}
            if fault in {"tenant_id", "mission_id"}:
                changes[fault] = "wrong_identity"
            if fault == "receipt_type":
                return SimpleNamespace(**ready.model_dump())
            return ready.model_copy(update=changes)

        def complete(self, supplied, *, principals):
            assert supplied == complete
            grants.append(principals)
            return packet.model_copy(update={"reason": "changed"} if fault == "packet" else {})

    controller = Controller()
    controller.book = SimpleNamespace(
        frozen=lambda *args, **kwargs: frozen.model_copy(
            update={"baseline_name": "changed"} if fault == "frozen" else {}
        )
    )
    record = {
        "preparation": request.model_dump(mode="json"),
        "completion": complete.model_dump(mode="json"),
        "packet": packet.model_dump(mode="json"),
        "frozen": frozen.model_dump(mode="json"),
    }
    if fault is not None:
        with pytest.raises(ValueError, match="replay"):
            tool.check_replay(controller, record, lambda: start + timedelta(seconds=3))
        if fault in {"tenant_id", "mission_id", "receipt_type"}:
            assert len(grants) == 1, "wrong preparation identity reached completion replay"
    else:
        result = tool.check_replay(controller, record, lambda: start + timedelta(seconds=3))
        assert result["exact_replay_checks"] == 1 and len(grants) == 2
        assert grants[0] is not grants[1]
