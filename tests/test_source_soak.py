"""Builder controls for the source endurance driver. All database I/O is substituted."""

import hashlib
import importlib.util
import json
import sys
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
WALL = datetime(2026, 11, 29, 22, tzinfo=UTC)


@pytest.fixture
def soak():
    path = ROOT / "tools/soak_source_laboratory.py"
    assert path.is_file(), "source endurance driver missing"
    spec = importlib.util.spec_from_file_location("soak_source_laboratory", path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    return m


@pytest.mark.parametrize("duration,cycles", [(13201, 2), (0, 2), (50, 1), (50, 441)])
def test_campaign_caps(soak, duration, cycles):
    with pytest.raises(ValueError):
        soak.options_for(duration, cycles, 30, WALL, None)


def test_requested_and_earlier_absolute_end(soak):
    assert soak.options_for(50, 2, 30, WALL, None).deadline_utc == WALL + timedelta(seconds=50)
    later_start = WALL + timedelta(days=10)
    assert (
        soak.options_for(13200, 440, 30, later_start, None).deadline_utc
        == later_start + timedelta(seconds=13200)
    )
    earlier = WALL + timedelta(seconds=10)
    assert soak.options_for(50, 2, 30, WALL, earlier).deadline_utc == earlier


def test_sampling_uses_one_based_positions(soak):
    assert [i for i in range(55) if soak.source_sample(i)] == [0, 24, 49]


def clocks(soak, monkeypatch):
    import run_phased_laboratory
    import soak_laboratory

    current = SimpleNamespace(wall=WALL, monotonic=1000.0)
    for mod in (soak, run_phased_laboratory, soak_laboratory):
        monkeypatch.setattr(mod, "utc_now", lambda: current.wall)
    monkeypatch.setattr(soak.time, "monotonic", lambda: current.monotonic)
    return current


@pytest.mark.parametrize("expired", ["wall", "monotonic"])
def test_real_retained_gate_and_importer_expire_before_global(soak, monkeypatch, tmp_path, expired):
    from zero_day.postgres import PostgresConfig
    from zero_day.source_gate import SourceGateDenied
    from zero_day.source_import import SourceImportDenied

    current = clocks(soak, monkeypatch)
    # Real owner construction and retained capabilities. Suppress schema/DDL
    # storage and catalog reads; owned PostgreSQL tests cover table validation.
    import zero_day.postgres as pg
    import zero_day.postgres_evidence as evidence
    import zero_day.postgres_forecast_book as book

    for module in (pg, evidence, book):
        monkeypatch.setattr(module, "ensure_lab_schema", lambda *a: None)
    monkeypatch.setattr(pg.PostgresLedger, "_validate_installation", lambda *a: None)
    monkeypatch.setattr(evidence.PostgresEvidenceLedger, "_validate_installation", lambda *a: None)
    monkeypatch.setattr(book.PostgresForecastBook, "_validate_installation", lambda *a: None)

    @contextmanager
    def connection(self):
        yield SimpleNamespace(execute=lambda *a: SimpleNamespace(fetchone=lambda: (None,)))

    monkeypatch.setattr(PostgresConfig, "connect", connection)
    monkeypatch.setattr(soak.finite.DurableSourceGate, "_install", lambda self: None)
    config = PostgresConfig(
        tmp_path / "socket", tmp_path / "data", tmp_path, "genesis_lab_clock", "owner", 5342, "lab"
    )
    owner_clock = soak.OwnerClock(1500, soak.DemoOptions(120, 2, 7, WALL + timedelta(seconds=500)))
    owners = soak.finite.make_owners(config, owner_clock)
    raw = (
        b'{"format_version":1,"synthetic":true,"statement":"public",'
        b'"value":0.5,"baseline_probability":0.5}'
    )
    arguments = ("src", "t", "o", raw, hashlib.sha256(raw).hexdigest())
    with owner_clock.case() as (deadline, options):
        assert options.deadline_utc == WALL + timedelta(seconds=120) and deadline == 1120
        owners.importer._prepare(*arguments, authority=owners.ea)
        assert owners.gate._gate._now() == WALL
        if expired == "wall":
            current.wall += timedelta(seconds=120)
        else:
            current.monotonic += 120
        with pytest.raises(SourceImportDenied, match="clock unavailable"):
            owners.importer.import_bound_bytes(*arguments, authority=owners.ea)
        with pytest.raises(SourceGateDenied, match="clock unavailable"):
            owners.gate._gate._now()
    assert owner_clock() == current.wall
    current.wall = WALL - timedelta(seconds=1)
    with owner_clock.case(), pytest.raises(SourceImportDenied):
        owners.importer._prepare(*arguments, authority=owners.ea)


def test_replay_hash_rejects_valid_alternative_metadata(soak):
    path = ROOT / "tests/test_source_completion.py"
    spec = importlib.util.spec_from_file_location("source_completion_fixture", path)
    fixture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture)
    packet = fixture.packet()
    original = packet.model_dump(mode="json")
    assert (
        soak.replay_hash(original, original)
        == hashlib.sha256(packet.model_dump_json().encode()).hexdigest()
    )
    with pytest.raises(ValueError, match="historical replay"):
        soak.replay_hash(original, original | {"code_sha256": "9" * 64})


@pytest.fixture
def driver(soak, monkeypatch, tmp_path):
    current = clocks(soak, monkeypatch)
    finite = soak.finite
    out = tmp_path / "run"
    calls = []
    original = {"commit": "a" * 40, "tree": "b" * 40}
    state = SimpleNamespace(source=original, query=20, bad_at=None, cases=[], checks=0)
    monkeypatch.setattr(soak, "validate_artifact_root", lambda p: p)
    monkeypatch.setattr(finite, "current_python", lambda: tmp_path / "python")
    monkeypatch.setattr(soak, "validate_server_binaries", lambda p: p)
    monkeypatch.setattr(soak, "check_installed", lambda *a: {"verified": True})
    monkeypatch.setattr(soak, "fingerprint", lambda **kw: dict(state.source))

    def unchanged(*a, **kw):
        state.checks += 1
        if state.checks == state.bad_at:
            raise ValueError("changed source bytes")

    monkeypatch.setattr(soak, "unchanged", unchanged)

    @contextmanager
    def connect():
        def execute(sql):
            assert sql == "SELECT pg_catalog.pg_database_size(current_database())"
            return SimpleNamespace(fetchone=lambda: (state.query,))

        yield SimpleNamespace(execute=execute)

    @contextmanager
    def server(*a, **kw):
        calls.append("start")
        try:
            yield SimpleNamespace(owned_root=out / "server/owned", connect=connect)
        finally:
            calls.append("reap")

    monkeypatch.setattr(soak, "owned_postgres", server)
    monkeypatch.setattr(soak, "lifecycle_receipt", lambda *a: "f" * 64)

    def owners(config, clock):
        calls.append("owners")
        return SimpleNamespace(schema="genesis_test", clock=clock)

    monkeypatch.setattr(finite, "make_owners", owners)

    def case(owners, index, kind, local, deadline):
        assert owners.clock() == current.wall
        assert deadline <= current.monotonic + 120
        assert local.deadline_utc <= current.wall + timedelta(seconds=120)
        state.cases.append((index, kind))
        current.monotonic += 3
        current.wall += timedelta(seconds=3)
        return dict(index=index, fixture=kind)

    def projected(rec, index, kind):
        return rec | dict(
            outcome="HELD" if kind == "positive" else "NO_DISCOVERY",
            ledger_head_sha256="e" * 64,
            exact_replay_checks=1,
        )

    monkeypatch.setattr(finite, "run_case", case)
    monkeypatch.setattr(soak, "project", projected)

    def run(cycles=2, duration=180, *extra):
        return soak.main(
            [
                "--output",
                str(out),
                "--pg-bin",
                str(tmp_path),
                "--window-seconds",
                "2",
                "--max-cycles",
                str(cycles),
                "--duration-seconds",
                str(duration),
                *extra,
            ]
        )

    return SimpleNamespace(run=run, out=out, calls=calls, state=state, time=current)


def test_success_accounts_stream_and_samples(soak, driver):
    assert driver.run(12) == 0
    summary = json.loads((driver.out / "summary.json").read_text())
    raw = (driver.out / "cycles.jsonl").read_bytes()
    assert summary["state"] == "COMPLETED" and summary["reason"] == "cycle_limit"
    assert summary["elapsed_before_publication_seconds"] == 36
    assert summary["requested_duration_seconds"] == 180
    assert summary["server_stopped"] and summary["source_unchanged"]
    assert summary["cycles"] == summary["exact_replay_checks"] == 12
    assert [(x["ordinal"], x["phase"]) for x in summary["database_samples"]] == [
        (1, "cycle"),
        (10, "cycle"),
        (12, "final"),
    ]
    assert summary["cycle_stream"] == {
        "records": 12,
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    assert driver.calls == ["start", "owners", "reap"]
    assert driver.state.cases == [(i, "negative" if i % 2 else "positive") for i in range(12)]
    assert driver.state.checks == 25


@pytest.mark.parametrize("size", [-1, True, None, 1024**3 + 1])
def test_bad_database_sample_counts_no_cycle(driver, size):
    driver.state.query = size
    assert driver.run() == 1
    summary = json.loads((driver.out / "summary.json").read_text())
    assert summary["cycles"] == 0 and summary["state"] == "FAILED"
    assert driver.calls[-1] == "reap" and driver.state.cases == [(0, "positive")]


@pytest.mark.parametrize("checks,cycles", [(1, 0), (2, 0), (3, 1), (5, 2)])
def test_source_check_failure_preserves_published_count(driver, checks, cycles):
    driver.state.bad_at = checks
    assert driver.run() == 1
    summary = json.loads((driver.out / "summary.json").read_text())
    assert summary["state"] == "FAILED" and summary["cycles"] == cycles
    assert summary["source_unchanged"] is False


@pytest.mark.parametrize("fault", ["case", "replay", "cancel", "late-wall"])
def test_admitted_failure_has_no_retry(soak, driver, monkeypatch, fault):
    original = soak.finite.run_case
    projection = soak.project

    def case(owners, i, kind, options, deadline):
        value = original(owners, i, kind, options, deadline)
        if i == 1:
            if fault == "case":
                raise ValueError("case failed")
            if fault == "cancel":
                raise KeyboardInterrupt()
            if fault == "late-wall":
                driver.time.wall += timedelta(seconds=121)
                owners.clock()
        return value

    def project(value, i, kind):
        if i == 1 and fault == "replay":
            raise ValueError("different replay")
        return projection(value, i, kind)

    monkeypatch.setattr(soak.finite, "run_case", case)
    monkeypatch.setattr(soak, "project", project)
    assert driver.run(5, 900) == 1
    summary = json.loads((driver.out / "summary.json").read_text())
    expected = "INTERRUPTED" if fault == "cancel" else "FAILED"
    assert summary["state"] == expected and summary["cycles"] == 1
    assert driver.state.cases == [(0, "positive"), (1, "negative")]


def test_late_start_refused_before_server(driver):
    driver.time.wall = datetime(2026, 11, 30, 1, 44, 50, tzinfo=UTC)
    assert driver.run(2, 180, "--deadline-utc", "2026-11-30T01:45:00Z") == 1
    assert driver.calls == []


@pytest.mark.parametrize(
    "fault", ["lifecycle", "final_size", "final_fingerprint", "write", "alter"]
)
def test_final_gates_fail_closed(soak, driver, monkeypatch, fault):
    def bad(*a, **kw):
        raise ValueError("mandatory check failed")

    if fault == "lifecycle":
        monkeypatch.setattr(soak, "lifecycle_receipt", bad)
    elif fault == "final_size":
        read = soak.database_sample

        def size(*args):
            if args[-1] == "final":
                driver.state.query = 1024**3 + 1
            return read(*args)

        monkeypatch.setattr(soak, "database_sample", size)
    elif fault == "final_fingerprint":

        def fp(**kw):
            return {"tree": "b" if "deadline_utc" in kw else "a"}

        monkeypatch.setattr(soak, "fingerprint", fp)
    elif fault == "write":
        monkeypatch.setattr(soak.ReportSink, "finish", bad)
    else:

        def alter(_):
            stream = driver.out / "cycles.jsonl"
            original = stream.read_bytes()
            changed = original.replace(b"positive", b"negative", 1)
            assert changed != original and len(changed) == len(original)
            stream.write_bytes(changed)
            return "e" * 64

        monkeypatch.setattr(soak, "lifecycle_receipt", alter)
    assert driver.run() == 1
    summary = driver.out / "summary.json"
    if fault in ["write", "alter"]:
        assert not summary.exists()
    else:
        assert json.loads(summary.read_text())["state"] == "FAILED"
    assert driver.calls[-1] == "reap"


def test_one_cycle_after_lost_remaining_window_is_insufficient(soak, driver, monkeypatch):
    original = soak.finite.run_case

    def case(*a):
        value = original(*a)
        driver.time.wall += timedelta(seconds=11)
        return value

    monkeypatch.setattr(soak.finite, "run_case", case)
    assert driver.run(2, 18) == 1
    report = json.loads((driver.out / "summary.json").read_text())
    assert report["cycles"] == 1 and report["fixtures_observed"] == ["positive"]


def test_existing_output_is_never_adopted(driver):
    driver.out.mkdir()
    (driver.out / "summary.json").write_text("keep")
    assert driver.run() == 1
    assert (driver.out / "summary.json").read_text() == "keep" and not driver.calls


def test_clock_before_publication_still_has_case_boundary(soak, driver, monkeypatch):
    import soak_laboratory

    check = soak_laboratory.check_deadline

    def after_case(*a, **kw):
        if "monotonic" in kw and driver.state.cases:
            driver.time.wall += timedelta(seconds=121)
        return check(*a, **kw)

    monkeypatch.setattr(soak_laboratory, "check_deadline", after_case)
    assert driver.run(2, 900) == 1
    summary = json.loads((driver.out / "summary.json").read_text())
    assert summary["cycles"] == 0 and len(driver.state.cases) == 1


def test_terminal_clock_failure_preserves_publication(soak, driver, monkeypatch, capsys):
    def wall():
        if (driver.out / "summary.json").exists():
            raise OSError("post-publication clock unavailable")
        return driver.time.wall

    monkeypatch.setattr(soak, "utc_now", wall)
    assert driver.run() == 0
    assert json.loads((driver.out / "summary.json").read_text())["state"] == "COMPLETED"
    terminal = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert terminal["published"] and terminal["state"] == "COMPLETED"
    assert terminal["timing_error"] == "OSError"


def test_actual_sink_capacity_denies_record_and_next_case(soak, driver, monkeypatch):
    import soak_laboratory

    monkeypatch.setattr(soak_laboratory, "MAX_OUTPUT_BYTES", 16)
    assert driver.run() == 1
    assert (driver.out / "cycles.jsonl").stat().st_size == 0
    assert not (driver.out / "summary.json").exists()
    assert driver.state.cases == [(0, "positive")]


def test_source_array_digest_covers_exact_source_span_and_owner_binding(soak):
    from zero_day.contracts import Observation
    from zero_day.evidence import BoundObservationReceipt, SourceSpan, observation_digest
    from zero_day.source_gate import EvidenceScope, ObservationRef

    raw = '{"public":"synthetic"}'
    digest = hashlib.sha256(raw.encode()).hexdigest()
    scope = EvidenceScope(lab_id="lab", database="genesis_lab_clock", schema_name="genesis_test")
    sources, refs = [], []
    for index in range(24):
        obs = Observation(
            observation_id=f"obs-{index:02}",
            source_sha256=digest,
            observed_at=WALL,
            statement="public",
            value=0.5,
            baseline_probability=0.5,
        )
        receipt = BoundObservationReceipt(
            binding_format=1,
            importer_format=2,
            source_format=1,
            tenant_id="t",
            record_id=f"src-{index}",
            record_version=3,
            imported_at=WALL,
            source_sha256=digest,
            observation_id=obs.observation_id,
            observation_sha256=observation_digest(obs),
            qualification="UNQUALIFIED_LABORATORY",
            observation=obs,
            span=SourceSpan(source_sha256=digest, start=0, end=len(raw), quote=raw),
        )
        refs.append(ObservationRef.from_binding(scope, receipt))
        sources.append(dict(raw_utf8=raw, sha256=digest, binding=receipt.model_dump(mode="json")))
    assert (
        soak.source_array_digest(sources, refs)
        == hashlib.sha256(soak.canonical(sources).encode()).hexdigest()
    )
    with pytest.raises(ValueError):
        soak.source_array_digest(sources[::-1], refs)
    with pytest.raises(ValueError):
        soak.source_array_digest([sources[0] | {"raw_utf8": raw + " "}, *sources[1:]], refs)
    sources[-1]["binding"]["span"]["quote"] = raw.upper()
    with pytest.raises(ValueError):
        soak.source_array_digest(sources, refs)
