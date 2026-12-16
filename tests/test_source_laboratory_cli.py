"""Source CLI builder controls; fake owners never count as native execution proof."""

import dataclasses
import importlib.util
import json
import sys
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest


def load():
    path = Path(__file__).resolve().parents[1] / "tools/run_source_laboratory.py"
    assert path.is_file(), "source laboratory CLI not implemented"
    spec = importlib.util.spec_from_file_location("run_source_laboratory", path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    return m


def setup(tmp_path, monkeypatch):
    t = load()
    out = tmp_path / "run"
    calls = []
    source = {"commit": "a" * 40, "tree": "b" * 40, "files": {}}
    monkeypatch.setattr(t, "validate_artifact_root", lambda p: p)
    monkeypatch.setattr(t, "fingerprint", lambda **kw: source)
    monkeypatch.setattr(t, "unchanged", lambda *a, **kw: None)
    monkeypatch.setattr(t, "check_installed", lambda *a: {"verified": True})
    monkeypatch.setattr(t, "current_python", lambda: tmp_path / ".venv/bin/python")
    monkeypatch.setattr(t, "validate_server_binaries", lambda p: p)

    @contextmanager
    def owned(*a, **kw):
        calls.append("server-start")
        try:
            yield SimpleNamespace(owned_root=out / "server/run")
        finally:
            calls.append("server-reaped")

    monkeypatch.setattr(t, "owned_postgres", owned)
    monkeypatch.setattr(t, "lifecycle_receipt", lambda p: "e" * 64)
    monkeypatch.setattr(t, "make_owners", lambda *a: calls.append("owners"))

    def case(owners, index, kind, options, deadline):
        calls.append(kind)
        return {"fixture": kind, "certification": "HELD"}

    monkeypatch.setattr(t, "run_case", case)
    return t, out, calls


def test_success_requires_both_controls_normal_reap_and_publication(tmp_path, monkeypatch):
    t, out, calls = setup(tmp_path, monkeypatch)
    assert t.main(["--output", str(out), "--pg-bin", str(tmp_path), "--window-seconds", "2"]) == 0
    r = json.loads((out / "summary.json").read_text())
    assert calls == ["server-start", "owners", "positive", "negative", "server-reaped"]
    assert r["state"] == "COMPLETED" and r["source_unchanged"] and r["server_stopped"]
    assert r["cycles"] == 2 and r["certification"] == "HELD"
    assert len((out / "cycles.jsonl").read_text().splitlines()) == 2


@pytest.mark.parametrize("fault", ["lifecycle", "source", "publication"])
def test_failed_finalization_never_succeeds(tmp_path, monkeypatch, fault):
    t, out, calls = setup(tmp_path, monkeypatch)

    def bad(*a, **kw):
        raise ValueError("mandatory gate failed")

    if fault == "lifecycle":
        monkeypatch.setattr(t, "lifecycle_receipt", bad)
    elif fault == "source":
        monkeypatch.setattr(t, "unchanged", bad)
    else:
        monkeypatch.setattr(t.ReportSink, "finish", bad)
    assert t.main(["--output", str(out), "--pg-bin", str(tmp_path), "--window-seconds", "2"]) == 1
    assert calls[-1] == "server-reaped"


def test_deadline_before_start_prevents_server(tmp_path, monkeypatch):
    t, out, calls = setup(tmp_path, monkeypatch)
    expired = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
    assert t.main(["--output", str(out), "--pg-bin", str(tmp_path), "--deadline-utc", expired]) == 1
    assert calls == []


def test_startup_crossing_deadline_prevents_owner_io(tmp_path, monkeypatch):
    t, out, calls = setup(tmp_path, monkeypatch)
    actual = t.admit_window
    count = [0]

    def admit(*a, **kw):
        count[0] += 1
        if count[0] >= 3:
            raise ValueError("absolute UTC deadline exceeded")
        return actual(*a, **kw)

    monkeypatch.setattr(t, "admit_window", admit)
    assert t.main(["--output", str(out), "--pg-bin", str(tmp_path), "--window-seconds", "2"]) == 1
    assert calls == ["server-start", "server-reaped"]


def test_duplicate_output_is_never_overwritten(tmp_path, monkeypatch):
    t, out, calls = setup(tmp_path, monkeypatch)
    out.mkdir()
    (out / "sentinel").write_text("keep")
    assert t.main(["--output", str(out), "--pg-bin", str(tmp_path)]) == 1
    assert (out / "sentinel").read_text() == "keep" and calls == []


def test_worker_capture_delegates_and_exports_exact_return(tmp_path):
    t = load()

    @dataclasses.dataclass
    class Check:
        name: str = "authorized-execution"
        passed: bool = True

    @dataclasses.dataclass
    class Startup:
        backend: str = "macos-seatbelt"
        checks: tuple = (Check(),)

    @dataclasses.dataclass
    class Reply:
        returncode: int = 0
        stdout: str = '{"hypotheses":[]}'
        stderr: str = ""

    sandbox = SimpleNamespace(self_test=lambda *a: Startup(), run=lambda *a, **kw: Reply())
    request = tmp_path / "request.json"
    request.write_text('{"action":"synthesize"}')
    original = sandbox.run
    with t.capture_worker(sandbox) as capture:
        sandbox.self_test([])
        sandbox.run(["python", "-I", str(tmp_path / "worker.py"), str(request)], read_roots=[])
    assert sandbox.run is original and len(capture["workers"]) == len(capture["startups"]) == 1
    record = capture["workers"][0]
    assert (
        record["input_raw"] == request.read_text() and record["result"]["stdout"] == Reply().stdout
    )
    assert record["elapsed_through_sandbox_return_seconds"] >= 0
    assert record["started_at"] <= record["returned_at"]


def test_worker_capture_keeps_only_synthesizer_after_scout(tmp_path):
    t = load()

    @dataclasses.dataclass
    class Check:
        name: str
        passed: bool = True

    @dataclasses.dataclass
    class Startup:
        backend: str
        checks: tuple[Check, ...]

    @dataclasses.dataclass
    class Reply:
        returncode: int
        stdout: str
        stderr: str = ""

    calls = []

    def self_test(label):
        calls.append(("startup", label))
        return Startup("macos-seatbelt", (Check(label),))

    def run(argv, **_kwargs):
        action = json.loads(Path(argv[3]).read_text())["action"]
        calls.append(("run", action))
        return Reply(0, json.dumps({"action": action}))

    sandbox = SimpleNamespace(self_test=self_test, run=run)
    scout = tmp_path / "scout.json"
    scout.write_text('{"action":"scout"}')
    synth = tmp_path / "synth.json"
    synth.write_text('{"action":"synthesize"}')
    worker = str(tmp_path / "worker.py")
    with t.capture_worker(sandbox) as capture:
        sandbox.self_test("scout-startup")
        sandbox.run(["python", "-I", worker, str(scout)], read_roots=[])
        sandbox.self_test("synth-startup")
        sandbox.run(["python", "-I", worker, str(synth)], read_roots=[])

    assert calls == [
        ("startup", "scout-startup"), ("run", "scout"),
        ("startup", "synth-startup"), ("run", "synthesize"),
    ]
    assert [item["checks"][0]["name"] for item in capture["startups"]] == ["synth-startup"]
    assert [json.loads(item["input_raw"])["action"] for item in capture["workers"]] == [
        "synthesize"
    ]

    def failed_scout(_argv, **_kwargs):
        raise RuntimeError("scout worker failed")

    failed = SimpleNamespace(self_test=self_test, run=failed_scout)
    with t.capture_worker(failed) as failed_capture:
        failed.self_test("scout-startup")
        with pytest.raises(RuntimeError, match="scout worker failed"):
            failed.run(["python", "-I", worker, str(scout)], read_roots=[])
    assert failed_capture == {"startups": [], "workers": []}


def worker_fixture(t):
    from zero_day.contracts import Hypothesis, Mission, Observation
    from zero_day.evidence import observation_digest
    from zero_day.forecast_book import CandidateForecast, CaseProbability, FrozenForecastBundle
    from zero_day.source_controller import SourcePreparationRequest
    from zero_day.source_gate import EvidenceScope, ObservationRef, SourceManifest

    now = datetime(2026, 11, 29, tzinfo=UTC)
    scope = EvidenceScope(lab_id="lab", database="genesis_lab_one", schema_name="genesis_test")
    observations = tuple(
        Observation(
            observation_id=f"obs-{i:02d}",
            source_sha256=f"{i:064x}",
            observed_at=now,
            statement="public",
            value=0.8,
            baseline_probability=0.5,
        )
        for i in range(24)
    )
    refs = tuple(
        ObservationRef(
            scope=scope,
            tenant_id="t",
            record_id=f"src-{i}",
            record_version=3,
            source_sha256=o.source_sha256,
            observation_id=o.observation_id,
            observation_sha256=observation_digest(o),
            binding_sha256="b" * 64,
        )
        for i, o in enumerate(observations)
    )
    baseline = tuple(CaseProbability(case_id=f"case-{i:02d}", probability=0.5) for i in range(24))
    prep = SourcePreparationRequest(
        format_version=3,
        mission=Mission(
            tenant_id="t",
            mission_id="m",
            cutoff=now + timedelta(seconds=10),
            max_candidates=3,
            max_generations=1,
        ),
        manifest=SourceManifest(refs=refs),
        baseline_name="half",
        baseline=baseline,
    )
    hs = tuple(
        Hypothesis(
            hypothesis_id=f"h{i}",
            observation_ids=tuple(o.observation_id for o in observations),
            statement="public",
            probability=p,
        )
        for i, p in enumerate([0.8, 1 - 0.8, 0.5])
    )
    frozen = FrozenForecastBundle(
        tenant_id="t",
        mission_id="m",
        forecast_at=now,
        cutoff=prep.mission.cutoff,
        baseline_name="half",
        baseline=baseline,
        dataset_sha256=prep.manifest.sha256(),
        candidates=tuple(
            CandidateForecast(
                candidate_id=h.hypothesis_id,
                predictions=tuple(
                    CaseProbability(case_id=b.case_id, probability=h.probability) for b in baseline
                ),
            )
            for h in hs
        ),
    )
    names = [
        "authorized-execution",
        "deny-parent-process-environment",
        "deny-process-spawn",
        "deny-outside-write",
        "deny-loopback-network",
        "deny-unix-socket",
        "deny-read:/public/fixtures.py",
        "deny-read:/public/synthetic-credentials",
        "deny-read:/public/synthetic-answer-key",
    ]
    request = {
        "action": "synthesize",
        "mission": {"max_candidates": 3, "max_generations": 1},
        "observations": [o.model_dump(mode="json") for o in observations],
    }
    capture = {
        "startups": [
            {"backend": "macos-seatbelt", "checks": [{"name": n, "passed": True} for n in names]}
        ],
        "workers": [
            {
                "input_raw": json.dumps(request),
                "read_roots": [],
                "result": {
                    "returncode": 0,
                    "stdout": json.dumps({"hypotheses": [h.model_dump(mode="json") for h in hs]}),
                },
            }
        ],
    }
    return prep, frozen, capture


def test_worker_export_has_positive_coherent_control():
    t = load()
    prep, frozen, capture = worker_fixture(t)
    t.validate_worker(capture, prep, frozen, "positive")


@pytest.mark.parametrize(
    "fault", ["content", "provenance", "reply", "startup", "missing-spawn",
              "missing-unix",
              "labels", "double-dispatch"]
)
def test_worker_export_rejects_incoherent_or_leaking_control(fault):
    t = load()
    prep, frozen, capture = worker_fixture(t)
    worker = capture["workers"][0]
    request = json.loads(worker["input_raw"])
    if fault == "content":
        request["observations"][0]["value"] = 0.1
    elif fault == "provenance":
        request["observations"][0]["source_sha256"] = "f" * 64
    elif fault == "labels":
        request["outcomes"] = [1]
    elif fault == "reply":
        value = json.loads(worker["result"]["stdout"])
        value["hypotheses"][0]["probability"] = 0.7
        worker["result"]["stdout"] = json.dumps(value)
    elif fault == "startup":
        capture["startups"][0]["checks"][0]["passed"] = False
    elif fault == "missing-spawn":
        capture["startups"][0]["checks"] = [
            check for check in capture["startups"][0]["checks"]
            if check["name"] != "deny-process-spawn"
        ]
    elif fault == "missing-unix":
        capture["startups"][0]["checks"] = [
            check for check in capture["startups"][0]["checks"]
            if check["name"] != "deny-unix-socket"
        ]
    else:
        capture["workers"].append(worker.copy())
    worker["input_raw"] = json.dumps(request)
    with pytest.raises(ValueError):
        t.validate_worker(capture, prep, frozen, "positive")


def test_cutoff_is_created_after_all_source_imports_and_no_outcomes_before_freeze(monkeypatch):
    t = load()
    prep, _, _ = worker_fixture(t)
    clock = [datetime(2026, 11, 29, tzinfo=UTC)]
    final_import = clock[0] + timedelta(seconds=40)
    monkeypatch.setattr(t, "admit_window", lambda *a, **kw: None)
    monkeypatch.setattr(t, "phase_clock", lambda *a: lambda: clock[0])

    def imported(*a):
        clock[0] = final_import
        manifest = prep.manifest.model_copy(
            update={
                "refs": tuple(
                    r.model_copy(update={"tenant_id": "cycle-0"}) for r in prep.manifest.refs
                )
            }
        )
        return manifest, []

    monkeypatch.setattr(t, "import_public_sources", imported)

    class Stop(Exception):
        pass

    def frozen(request, **kw):
        assert request.mission.cutoff == final_import + timedelta(seconds=10)
        raise Stop()

    def labels(*a, **kw):
        pytest.fail("outcome labels constructed before preparation completed")

    monkeypatch.setattr(t, "OutcomeBundle", labels)
    sandbox = SimpleNamespace(self_test=lambda *a: None, run=lambda *a: None)
    owners = SimpleNamespace(sandbox=sandbox, prepare=SimpleNamespace(prepare=frozen))
    with pytest.raises(Stop):
        t.run_case(owners, 0, "positive", t.DemoOptions(), 100)


def test_named_model_exports_include_each_hashed_body():
    t = load()
    from zero_day.forecast_book import OutcomeBundle, ResolvedOutcome

    prep, frozen, _ = worker_fixture(t)
    outcomes = OutcomeBundle(
        tenant_id=prep.mission.tenant_id,
        mission_id=prep.mission.mission_id,
        forecast_sha256=t.forecast_digest(frozen),
        outcomes=tuple(
            ResolvedOutcome(
                case_id=p.case_id, outcome=1, resolved_at=prep.mission.cutoff + timedelta(seconds=1)
            )
            for p in frozen.baseline
        ),
    )
    export = t.export_models({"preparation": prep, "frozen": frozen, "outcomes": outcomes})
    import hashlib

    assert set(export["model_sha256"]) == {"preparation", "frozen", "outcomes"}
    assert export["outcomes"] == outcomes.model_dump(mode="json")
    for name, model in [("preparation", prep), ("frozen", frozen), ("outcomes", outcomes)]:
        assert (
            export["model_sha256"][name]
            == hashlib.sha256(model.model_dump_json().encode()).hexdigest()
        )
        assert name in export


def test_model_export_revalidates_copied_completion_packet():
    # Reuse the canonical test fixture builder; this imports no execution fixtures.
    fixture_path = Path(__file__).with_name("test_source_completion.py")
    spec = importlib.util.spec_from_file_location("source_packet_fixture", fixture_path)
    fixture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture)
    packet = fixture.packet().model_copy(update={"ledger_head_sha256": "0" * 64})
    with pytest.raises(ValueError):
        load().export_models({"packet": packet})


def test_optional_clock_failure_after_publication_keeps_committed_success(
    tmp_path, monkeypatch, capsys
):
    t, out, _ = setup(tmp_path, monkeypatch)
    clock = t.utc_now

    def failed_clock():
        if (out / "summary.json").exists():
            raise OSError("post-publication clock failed")
        return clock()

    monkeypatch.setattr(t, "utc_now", failed_clock)
    assert t.main(["--output", str(out), "--pg-bin", str(tmp_path), "--window-seconds", "2"]) == 0
    assert json.loads((out / "summary.json").read_text())["state"] == "COMPLETED"
    terminal = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert terminal["state"] == "COMPLETED" and terminal["publication_finished_at"] is None
    assert terminal["publication_clock_error"] == "OSError"


@pytest.mark.parametrize("changed", ["statement", "observation_ids"])
def test_raw_worker_claims_must_equal_canonical_synthesis_checkpoint(changed):
    t = load()
    prep, frozen, capture = worker_fixture(t)
    from zero_day.ledger import Event, Stage
    from zero_day.phased_controller import _SavedSynthesis
    from zero_day.source_controller import _Checkpoint

    response = json.loads(capture["workers"][0]["result"]["stdout"])
    hs = tuple(t.Hypothesis.model_validate_json(json.dumps(h)) for h in response["hypotheses"])
    checkpoint = _Checkpoint(
        format_version=3,
        definition_sha256="a" * 64,
        manifest_sha256=prep.manifest.sha256(),
        forecast_sha256=t.forecast_digest(frozen),
        admission_sha256="b" * 64,
        synthesis=_SavedSynthesis(hypotheses=hs, forecast_at=frozen.forecast_at),
    )
    events = [
        Event(i + 1, str(i), stage, "{}", "0" * 64, "a" * 64)
        for i, stage in enumerate([Stage.STARTED, Stage.SCOUTED])
    ]
    events.append(
        Event(3, "synthesized", Stage.SYNTHESIZED, checkpoint.model_dump_json(), "a" * 64, "b" * 64)
    )
    t.validate_checkpoint_worker(capture, events)
    response["hypotheses"][0][changed] = "different claim" if changed == "statement" else ["obs-00"]
    capture["workers"][0]["result"]["stdout"] = json.dumps(response)
    with pytest.raises(ValueError):
        t.validate_checkpoint_worker(capture, events)


def test_optional_monotonic_failure_cannot_reverse_publication(tmp_path, monkeypatch):
    t, out, _ = setup(tmp_path, monkeypatch)
    original = t.time.monotonic

    def failed_clock():
        if (out / "summary.json").exists():
            raise OSError("post-publication monotonic unavailable")
        return original()

    monkeypatch.setattr(t.time, "monotonic", failed_clock)
    assert t.main(["--output", str(out), "--pg-bin", str(tmp_path), "--window-seconds", "2"]) == 0
    assert json.loads((out / "summary.json").read_text())["state"] == "COMPLETED"
