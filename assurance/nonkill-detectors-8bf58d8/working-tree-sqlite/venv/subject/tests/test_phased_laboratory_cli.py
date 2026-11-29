"""Injected CLI controls; native pinned execution is a separate required run."""

import importlib.util
import json
import sys
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from zero_day.contracts import Outcome
from zero_day.evaluation import EvaluationSummary
from zero_day.forecast_book import (
    CandidateForecast,
    CaseProbability,
    FrozenForecastBundle,
    forecast_digest,
    outcome_digest,
)
from zero_day.phased_controller import (
    PhasedIntelligencePacket,
    PreparationReceipt,
    preparation_digest,
)
from zero_day.primitives import CandidateResult


def load():
    path = Path(__file__).resolve().parents[1] / "tools/run_phased_laboratory.py"
    assert path.is_file(), "the phased laboratory CLI is not implemented"
    spec = importlib.util.spec_from_file_location("run_phased_laboratory", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("changes", [
    {"duration_seconds": True}, {"duration_seconds": float("nan")},
    {"duration_seconds": float("inf")}, {"duration_seconds": 121}, {"duration_seconds": 0},
    {"window_seconds": True}, {"window_seconds": 1}, {"window_seconds": 31},
    {"seed": True}, {"seed": 2**63}, {"deadline_utc": datetime(2026, 1, 1)},
])
def test_options_reject_invalid_work_requests(changes):
    tool = load()
    with pytest.raises(ValueError):
        tool.DemoOptions(**(dict(duration_seconds=90, window_seconds=10, seed=7) | changes))


def setup_run(tmp_path, monkeypatch):
    tool = load()
    now = [datetime(2026, 11, 29, 18, tzinfo=UTC)]
    output = tmp_path / "run"
    owned = output / "server/run-control"
    source = {"commit": "a" * 40, "tree": "b" * 40, "files": {"source": "c" * 64}}
    events = []
    controls = SimpleNamespace(
        preparation_status="FROZEN", packet_fault=None, shutdown_fault=False,
        source_fault=False, lifecycle_fault=None, fail_negative=False,
        jump_after_complete=False,
        jump_during_startup=False, frozen_fault=None,
        shared_wrong_definition=False, frozen_candidate_count=1,
    )
    monkeypatch.setattr(tool, "utc_now", lambda: now[0])
    monkeypatch.setattr(tool, "validate_artifact_root", lambda _: output)
    monkeypatch.setattr(tool, "fingerprint", lambda **_: dict(source))

    def unchanged(*args, **kwargs):
        if controls.source_fault:
            raise ValueError("synthetic source drift")

    monkeypatch.setattr(tool, "unchanged", unchanged)

    @contextmanager
    def owned_server(*args, **kwargs):
        events.append("server_start")
        owned.mkdir(parents=True)
        try:
            if controls.jump_during_startup:
                now[0] += timedelta(hours=1)
            yield SimpleNamespace(owned_root=owned)
        finally:
            record = {
                "lifecycle_version": 2, "server_started": True, "stopped": True, "faults": [],
                "processes": [{"parent_owned": True, "pid": 47, "started": True,
                               "ready": True, "reaped": True, "returncode": 0,
                               "shutdown": {"method": "Popen.send_signal", "signal": 2,
                                            "attempted": True, "forced": False}}],
            }
            if controls.lifecycle_fault == "forced":
                record["processes"][0]["shutdown"]["forced"] = True
            if controls.lifecycle_fault == "boolean_returncode":
                record["processes"][0]["returncode"] = False
            (owned / "lifecycle.json").write_text(
                "{" if controls.lifecycle_fault == "malformed" else json.dumps(record)
            )
            events.append("server_stop")
            if controls.shutdown_fault:
                raise RuntimeError("synthetic shutdown fault")

    monkeypatch.setattr(tool, "owned_postgres", owned_server)
    monkeypatch.setattr(tool, "PostgresLedger", lambda *args, **kwargs: object())
    class Book:
        def __init__(self, *args, submission_authority, **kwargs):
            self.submission = submission_authority
            self.saved = {}

        def frozen(self, tenant, mission, *, authority):
            assert authority is self.submission
            events.append(("frozen", tenant, mission))
            value = self.saved[(tenant, mission)]
            if controls.frozen_fault == "digest":
                return value.model_copy(update={"baseline_name": "changed-baseline"})
            return value

    monkeypatch.setattr(tool, "PostgresForecastBook", Book)

    def wait(target, deadline, **kwargs):
        now[0] = target + timedelta(microseconds=1)
        return now[0]

    monkeypatch.setattr(tool, "wait_after", wait)

    class Controller:
        def __init__(self, *args, clock, **kwargs):
            self.clock = clock
            self.preparation_grants = {}
            self.book = args[1]
            self.submission = kwargs["submission_authority"]

        def prepare(self, request, *, principals):
            self.clock()
            assert "outcome" not in request.model_dump_json()
            self.preparation_grants[request.mission.tenant_id] = principals
            events.append(("prepare", request))
            frozen = FrozenForecastBundle(
                tenant_id=request.mission.tenant_id, mission_id=request.mission.mission_id,
                cutoff=request.mission.cutoff, forecast_at=self.clock(),
                dataset_sha256=request.dataset_sha256, baseline_name=request.baseline_name,
                baseline=request.baseline,
                candidates=tuple(CandidateForecast(
                    candidate_id=f"candidate-{n}",
                    predictions=tuple(CaseProbability(case_id=p.case_id, probability=0.8)
                                      for p in request.baseline),
                ) for n in range(controls.frozen_candidate_count)),
            )
            faults = {
                "scope": {"tenant_id": "other-tenant"},
                "dataset": {"dataset_sha256": "0" * 64},
                "baseline_name": {"baseline_name": "other-baseline"},
                "baseline": {"baseline": tuple(
                    p.model_copy(update={"probability": 0.4}) for p in frozen.baseline
                )},
                "cutoff": {"cutoff": frozen.cutoff + timedelta(seconds=1)},
                "time": {"forecast_at": frozen.forecast_at - timedelta(seconds=1)},
            }
            frozen = frozen.model_copy(update=faults.get(controls.frozen_fault, {}))
            self.book.saved[(request.mission.tenant_id, request.mission.mission_id)] = frozen
            return PreparationReceipt(
                status=controls.preparation_status, reason="injected control",
                tenant_id=request.mission.tenant_id, mission_id=request.mission.mission_id,
                definition_sha256="d" * 64 if controls.shared_wrong_definition
                else preparation_digest(request), forecast_sha256=forecast_digest(frozen),
                stage_history=("STARTED", "SCOUTED", "SYNTHESIZED"), ledger_head_sha256="e" * 64,
            )

        def complete(self, request, *, principals):
            self.clock()
            preparation = request.preparation
            assert principals is not self.preparation_grants[preparation.mission.tenant_id]
            assert all(
                r.resolved_at > preparation.mission.cutoff for r in request.outcomes.outcomes
            )
            events.append(("complete", request))
            kind = "positive" if request.outcomes.outcomes[0].outcome == 1 else "negative"
            if kind == "negative" and controls.fail_negative:
                raise ValueError("synthetic second control failure")
            expected = Outcome.HELD if kind == "positive" else Outcome.NO_DISCOVERY
            frozen = self.book.saved[
                (preparation.mission.tenant_id, preparation.mission.mission_id)
            ]
            evaluations = tuple(CandidateResult(
                hypothesis_id=candidate.candidate_id, summary=EvaluationSummary(
                    count=24, brier=0.0, baseline_brier=0.25, log_loss=0.0,
                    baseline_log_loss=0.69, brier_improvement=0.25,
                ),
            ) for candidate in frozen.candidates)
            packet = PhasedIntelligencePacket(
                tenant_id=preparation.mission.tenant_id, mission_id=preparation.mission.mission_id,
                outcome=expected, reason="injected contract control",
                baseline_id=preparation.baseline_name,
                runtime_id="injected-unit-control", code_sha256="a" * 64,
                primitive_registry_sha256="b" * 64,
                definition_sha256="d" * 64 if controls.shared_wrong_definition
                else preparation_digest(preparation),
                source_sha256=tuple(sorted({o.source_sha256 for o in preparation.observations})),
                forecast_sha256=request.outcomes.forecast_sha256,
                outcomes_sha256=outcome_digest(request.outcomes),
                observations_count=24, hypotheses_count=len(frozen.candidates),
                evaluations=evaluations,
                concerns=("Public synthetic unit control",),
                stage_history=("STARTED", "SCOUTED", "SYNTHESIZED", "EXPERIMENTED", "CHALLENGED",
                               "ARBITRATED", expected.value), ledger_head_sha256="e" * 64,
            )
            faults = {
                "outcome": {"outcome": Outcome.FAILED}, "empty": {"evaluations": ()},
                "forecast": {"forecast_sha256": "0" * 64},
                "definition": {"definition_sha256": "0" * 64},
                "resolution": {"outcomes_sha256": "0" * 64},
                "stages": {"stage_history": ("STARTED", "HELD")},
                "certification": {"certification": "CERTIFIED"},
                "candidate_id": {"evaluations": (
                    evaluations[0].model_copy(update={"hypothesis_id": "other-candidate"}),
                )},
                "duplicate_id": {"evaluations": (evaluations[0], evaluations[0])},
                "hypothesis_count": {"hypotheses_count": len(frozen.candidates) + 1},
                "drop_evaluation": {"evaluations": evaluations[:-1]},
                "reverse_evaluations": {"evaluations": tuple(reversed(evaluations))},
            }
            if controls.jump_after_complete:
                now[0] += timedelta(hours=1)
            return packet.model_copy(update=faults.get(controls.packet_fault, {}))

    monkeypatch.setattr(tool, "PhasedController", Controller)
    args = ["--output", "unused", "--pg-bin", "unused", "--duration-seconds", "90"]
    return tool, args, output, now, events, controls


def test_both_controls_are_required_and_published_only_after_shutdown(
    tmp_path, monkeypatch, capsys
):
    tool, args, output, now, events, controls = setup_run(tmp_path, monkeypatch)
    assert tool.main(args) == 0
    assert events[-1] == "server_stop"
    summary = json.loads((output / "summary.json").read_text())
    assert summary["state"] == "COMPLETED" and summary["cycles"] == 2
    assert summary["source_unchanged"] is True and summary["server_stopped"] is True
    assert summary["qualification"] == "UNQUALIFIED_LABORATORY"
    assert summary["certification"] == "HELD"
    records = [json.loads(line) for line in (output / "cycles.jsonl").read_text().splitlines()]
    assert [r["fixture"] for r in records] == ["positive", "negative"]
    assert [r["outcome"] for r in records] == ["HELD", "NO_DISCOVERY"]
    for record in records:
        frozen = FrozenForecastBundle.model_validate_json(json.dumps(record["frozen"]))
        assert forecast_digest(frozen) == record["prepared"]["forecast_sha256"]
        assert frozen.dataset_sha256 == record["source_sha256"]
        assert len(frozen.baseline) == 24 and len(frozen.candidates[0].predictions) == 24
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["state"] == "COMPLETED"


@pytest.mark.parametrize("fault", [
    "outcome", "empty", "forecast", "definition", "resolution", "stages", "certification",
])
def test_bad_completion_cannot_be_a_successful_demo(tmp_path, monkeypatch, capsys, fault):
    tool, args, output, now, events, controls = setup_run(tmp_path, monkeypatch)
    controls.packet_fault = fault
    assert tool.main(args) == 1
    assert json.loads((output / "summary.json").read_text())["state"] == "FAILED"
    assert events[-1] == "server_stop"


@pytest.mark.parametrize("status", ["HELD", "FAILED"])
def test_unfrozen_preparation_never_calls_completion(tmp_path, monkeypatch, status):
    tool, args, output, now, events, controls = setup_run(tmp_path, monkeypatch)
    controls.preparation_status = status
    assert tool.main(args) == 1
    assert not any(isinstance(e, tuple) and e[0] == "complete" for e in events)


def test_second_control_failure_preserves_first_count(tmp_path, monkeypatch):
    tool, args, output, now, events, controls = setup_run(tmp_path, monkeypatch)
    controls.fail_negative = True
    assert tool.main(args) == 1
    summary = json.loads((output / "summary.json").read_text())
    assert summary["cycles"] == 1 and summary["state"] == "FAILED"


@pytest.mark.parametrize(
    "fault", ["shutdown", "source", "forced", "boolean_returncode", "malformed"]
)
def test_post_execution_fault_prevents_success(tmp_path, monkeypatch, fault):
    tool, args, output, now, events, controls = setup_run(tmp_path, monkeypatch)
    if fault == "shutdown":
        controls.shutdown_fault = True
    elif fault == "source":
        controls.source_fault = True
    else:
        controls.lifecycle_fault = fault
    assert tool.main(args) == 1
    assert json.loads((output / "summary.json").read_text())["state"] == "FAILED"


def test_expired_absolute_cutoff_never_starts_database(tmp_path, monkeypatch):
    tool, args, output, now, events, controls = setup_run(tmp_path, monkeypatch)
    assert tool.main([*args, "--deadline-utc", now[0].isoformat()]) == 1
    assert "server_start" not in events


def test_wall_jump_during_wait_stops_completion_but_closes_server(tmp_path, monkeypatch):
    tool, args, output, now, events, controls = setup_run(tmp_path, monkeypatch)
    cutoff = now[0] + timedelta(minutes=1)

    def jumped(target, deadline, **kwargs):
        now[0] += timedelta(hours=1)
        return now[0]

    monkeypatch.setattr(tool, "wait_after", jumped)
    assert tool.main([*args, "--deadline-utc", cutoff.isoformat()]) == 1
    assert not any(isinstance(e, tuple) and e[0] == "complete" for e in events)
    assert events[-1] == "server_stop"


def test_work_finishing_after_absolute_cutoff_is_not_published_as_completed(tmp_path, monkeypatch):
    tool, args, output, now, events, controls = setup_run(tmp_path, monkeypatch)
    cutoff = now[0] + timedelta(minutes=1)
    controls.jump_after_complete = True
    assert tool.main([*args, "--deadline-utc", cutoff.isoformat()]) == 1
    summary = json.loads((output / "summary.json").read_text())
    assert summary["state"] == "FAILED" and summary["cycles"] == 0
    assert events[-1] == "server_stop"


def test_inadequate_work_budget_never_starts_database(tmp_path, monkeypatch):
    tool, args, output, now, events, controls = setup_run(tmp_path, monkeypatch)
    assert tool.main([*args[:-1], "10"]) == 1
    assert "server_start" not in events


def test_malformed_cutoff_is_a_cli_error_before_database(tmp_path, monkeypatch):
    tool, args, output, now, events, controls = setup_run(tmp_path, monkeypatch)
    with pytest.raises(SystemExit) as caught:
        tool.main([*args, "--deadline-utc", "2026-11-30T02:00:00+01:99"])
    assert caught.value.code == 2 and "server_start" not in events


def test_metadata_failure_cannot_leave_success_summary(tmp_path, monkeypatch):
    tool, args, output, now, events, controls = setup_run(tmp_path, monkeypatch)

    def unavailable(*args, **kwargs):
        raise OSError("synthetic mandatory metadata failure")

    monkeypatch.setattr(tool.ReportSink, "finish_heartbeat", unavailable)
    assert tool.main(args) == 1
    assert not (output / "summary.json").exists()


def test_existing_output_is_not_overwritten(tmp_path, monkeypatch):
    tool, args, output, now, events, controls = setup_run(tmp_path, monkeypatch)
    output.mkdir()
    (output / "summary.json").write_text("retained original")
    assert tool.main(args) == 1
    assert (output / "summary.json").read_text() == "retained original"
    assert "server_start" not in events


def test_unpinned_source_never_starts_database(tmp_path, monkeypatch):
    tool, args, output, now, events, controls = setup_run(tmp_path, monkeypatch)

    def dirty(**kwargs):
        raise ValueError("unpinned source")

    monkeypatch.setattr(tool, "fingerprint", dirty)
    assert tool.main(args) == 1
    assert "server_start" not in events


def test_expired_server_startup_does_not_construct_mission_owners(tmp_path, monkeypatch):
    tool, args, output, now, events, controls = setup_run(tmp_path, monkeypatch)
    cutoff = now[0] + timedelta(minutes=1)
    controls.jump_during_startup = True
    monkeypatch.setattr(
        tool, "PostgresLedger", lambda *_a, **_kw: pytest.fail("mission owner constructed")
    )
    monkeypatch.setattr(
        tool, "PhasedController", lambda *_a, **_kw: pytest.fail("controller constructed")
    )
    assert tool.main([*args, "--deadline-utc", cutoff.isoformat()]) == 1
    assert events[-1] == "server_stop"


@pytest.mark.parametrize(
    "fault", ["digest", "scope", "dataset", "baseline_name", "baseline", "cutoff", "time"]
)
def test_invalid_frozen_export_is_rejected_before_completion(tmp_path, monkeypatch, fault):
    tool, args, output, now, events, controls = setup_run(tmp_path, monkeypatch)
    controls.frozen_fault = fault
    assert tool.main(args) == 1
    assert any(isinstance(e, tuple) and e[0] == "frozen" for e in events)
    assert not any(isinstance(e, tuple) and e[0] == "complete" for e in events)
    assert events[-1] == "server_stop"


def test_shared_wrong_definition_cannot_borrow_two_receipt_agreements(tmp_path, monkeypatch):
    tool, args, output, now, events, controls = setup_run(tmp_path, monkeypatch)
    controls.shared_wrong_definition = True
    assert tool.main(args) == 1
    assert not any(isinstance(e, tuple) and e[0] == "complete" for e in events)


@pytest.mark.parametrize(
    "fault,count", [("candidate_id", 1), ("duplicate_id", 1), ("hypothesis_count", 1),
                    ("drop_evaluation", 2), ("reverse_evaluations", 2)]
)
def test_packet_candidate_provenance_must_match_exact_frozen_order(
    tmp_path, monkeypatch, fault, count
):
    tool, args, output, now, events, controls = setup_run(tmp_path, monkeypatch)
    controls.packet_fault, controls.frozen_candidate_count = fault, count
    assert tool.main(args) == 1
    assert json.loads((output / "summary.json").read_text())["state"] == "FAILED"


def test_frozen_two_candidate_fixture_preserves_actual_definition_and_count(tmp_path, monkeypatch):
    tool, args, output, now, events, controls = setup_run(tmp_path, monkeypatch)
    controls.frozen_candidate_count = 2
    assert tool.main(args) == 0
    records = [json.loads(line) for line in (output / "cycles.jsonl").read_text().splitlines()]
    for record in records:
        request = tool.PreparationRequest.model_validate_json(json.dumps(record["preparation"]))
        expected = preparation_digest(request)
        assert record["prepared"]["definition_sha256"] == expected
        assert record["packet"]["definition_sha256"] == expected
        assert len(record["frozen"]["candidates"]) == record["packet"]["hypotheses_count"] == 2


def test_source_inspection_uses_one_shared_finalization_allowance(tmp_path, monkeypatch):
    tool, args, output, now, events, controls = setup_run(tmp_path, monkeypatch)
    old_fingerprint = tool.fingerprint
    calls = []

    def inspect(**kwargs):
        calls.append(kwargs["deadline"])
        return old_fingerprint(**kwargs)

    def unchanged(*args, **kwargs):
        calls.append(kwargs["deadline"])

    monkeypatch.setattr(tool, "fingerprint", inspect)
    monkeypatch.setattr(tool, "unchanged", unchanged)
    assert tool.main(args) == 0
    assert len(calls) == 3 and calls[-2] == calls[-1]


def test_elapsed_fields_end_before_publication_and_terminal_sample_follows_it(
    tmp_path, monkeypatch, capsys
):
    tool, args, output, now, events, controls = setup_run(tmp_path, monkeypatch)
    old_finish = tool.ReportSink.finish

    def delayed_publication(self, report):
        now[0] += timedelta(seconds=7)
        return old_finish(self, report)

    monkeypatch.setattr(tool.ReportSink, "finish", delayed_publication)
    assert tool.main(args) == 0
    summary = json.loads((output / "summary.json").read_text())
    assert not {"actual_elapsed_seconds", "ended_at", "wall_elapsed_seconds"} & summary.keys()
    recorded = datetime.fromisoformat(summary["recorded_before_publication_at"])
    assert now[0] - recorded == timedelta(seconds=7)
    assert summary["wall_elapsed_before_publication_seconds"] == (
        recorded - datetime.fromisoformat(summary["started_at"])
    ).total_seconds()
    terminal = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert terminal["publication_finished_at"] == now[0].isoformat()
    assert terminal["elapsed_before_terminal_stdout_seconds"] >= (
        summary["elapsed_before_publication_seconds"]
    )
