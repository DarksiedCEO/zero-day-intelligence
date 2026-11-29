import importlib.util
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest


def load():
    path = Path(__file__).resolve().parents[1] / "tools/soak_laboratory.py"
    spec = importlib.util.spec_from_file_location("soak_laboratory", path)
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
        {"duration_seconds": 32401},
        {"duration_seconds": 0},
        {"max_cycles": True},
        {"max_cycles": 0},
        {"max_cycles": 10001},
        {"seed": True},
        {"window_seconds": 1},
        {"window_seconds": 31},
        {"crash_every": 0},
        {"crash_every": 1001},
    ],
)
def test_options_reject_out_of_scope_values(changes):
    tool = load()
    values = dict(duration_seconds=30.0, max_cycles=2, seed=7, window_seconds=10, crash_every=25)
    with pytest.raises(ValueError):
        tool.Options(**(values | changes))


def test_actual_fixture_preparation_contains_no_outcome_fields():
    tool = load()
    now = datetime(2026, 1, 1, tzinfo=UTC)
    mission, observations, baseline, source = tool.public_inputs(3, "positive", now, 10, 7)
    assert mission.cutoff == now + timedelta(seconds=10)
    assert len(observations) == len(baseline) == 24
    assert [p.case_id for p in baseline] == sorted(p.case_id for p in baseline)
    assert "outcome" not in source.decode() and "resolved" not in source.decode()
    assert all(item.observed_at <= now for item in observations)
    assert len({item.source_sha256 for item in observations}) == 1


def test_wait_uses_real_deadline_and_rejects_backwards_clock():
    tool = load()
    base = datetime(2026, 1, 1, tzinfo=UTC)
    times = iter([base, base - timedelta(seconds=1)])
    with pytest.raises(tool.SoakFailure, match="clock"):
        tool.wait_after(
            base + timedelta(seconds=1),
            100,
            utc_now=lambda: next(times),
            monotonic=lambda: 0,
            sleep=lambda _: None,
        )
    with pytest.raises(tool.SoakFailure, match="deadline"):
        tool.wait_after(
            base,
            1,
            utc_now=lambda: base,
            monotonic=lambda: 1,
            sleep=lambda _: pytest.fail("expired deadline slept"),
        )


def test_zero_work_never_reports_completed():
    tool = load()
    options = tool.Options(0.01, 1, 7, 10, 25)
    result = tool.run_loop(
        options,
        lambda *_: pytest.fail("insufficient budget dispatched"),
        lambda: 0,
        lambda *_: None,
    )
    assert result["state"] == "FAILED" and result["cycles"] == 0


def test_cycle_failure_stops_without_retry():
    tool = load()
    calls = []

    def fail(index, deadline):
        calls.append(index)
        raise tool.SoakFailure("synthetic invariant")

    result = tool.run_loop(tool.Options(30.0, 5, 1, 2, 25), fail, lambda: 0, lambda *_: None)
    assert result["state"] == "FAILED" and result["cycles"] == 0
    assert calls == [0]


def test_completed_cycles_and_limits_are_separate():
    tool = load()
    result = tool.run_loop(
        tool.Options(30.0, 2, 1, 2, 25),
        lambda index, deadline: {"index": index},
        lambda: 0,
        lambda *_: None,
    )
    assert result["state"] == "COMPLETED" and result["cycles"] == 2
    assert result["reason"] == "cycle_limit"
    assert result["elapsed_seconds"] == 0
    assert result["requested_duration_seconds"] == 30.0


def test_report_sink_preserves_final_space_and_refuses_overwrite(tmp_path, monkeypatch):
    tool = load()
    monkeypatch.setattr(tool, "MAX_OUTPUT_BYTES", 4096)
    monkeypatch.setattr(tool, "REPORT_RESERVE_BYTES", 1024)
    sink = tool.ReportSink(tmp_path)
    with pytest.raises(tool.SoakFailure, match="output"):
        sink.event({"payload": "x" * 3500})
    sink.finish({"state": "FAILED", "cycles": 0})
    assert json.loads((tmp_path / "summary.json").read_text())["cycles"] == 0
    with pytest.raises(FileExistsError):
        tool.ReportSink(tmp_path)


def test_interrupted_loop_retains_completed_cycle_count():
    tool = load()

    def interrupted(index, deadline):
        if index == 1:
            raise KeyboardInterrupt
        return {"index": index}

    result = tool.run_loop(tool.Options(30.0, 5, 1, 2, 25), interrupted, lambda: 0, lambda *_: None)
    assert result["state"] == "INTERRUPTED" and result["cycles"] == 1


def test_setup_time_is_included_in_work_deadline():
    tool = load()
    result = tool.run_loop(
        tool.Options(30.0, 5, 1, 2, 25),
        lambda *_: pytest.fail("setup consumed work deadline"),
        lambda: 29,
        lambda *_: None,
        started_at=0,
    )
    assert result["cycles"] == 0 and result["state"] == "FAILED"
    assert result["elapsed_seconds"] == 29


def test_invalid_cli_configuration_reports_failure_without_touching_database(capsys, tmp_path):
    tool = load()
    assert (
        tool.main(
            [
                "--duration-seconds",
                "nan",
                "--max-cycles",
                "1",
                "--seed",
                "1",
                "--output",
                str(tmp_path / "unsafe"),
                "--pg-bin",
                "unused",
            ]
        )
        == 1
    )
    result = json.loads(capsys.readouterr().out)
    assert result["state"] == "FAILED" and result["cycles"] == 0
    assert not (tmp_path / "unsafe").exists()


def test_unconfirmed_lifecycle_cannot_report_success_and_retains_failure_summary(
    tmp_path, monkeypatch, capsys
):
    from contextlib import contextmanager
    from types import SimpleNamespace

    tool = load()
    output = tmp_path / "run"
    owned = tmp_path / "owned"
    owned.mkdir()
    (owned / "lifecycle.json").write_text("{")
    monkeypatch.setattr(tool, "validate_artifact_root", lambda value: output)
    monkeypatch.setattr(tool, "fingerprint", lambda **kwargs: {"fixture": True})

    @contextmanager
    def fake_owned(*args, **kwargs):
        yield SimpleNamespace(owned_root=owned)

    monkeypatch.setattr(tool, "owned_postgres", fake_owned)
    monkeypatch.setattr(
        tool,
        "run_loop",
        lambda *args, **kwargs: {"state": "COMPLETED", "reason": "cycle_limit", "cycles": 1},
    )
    assert (
        tool.main(
            [
                "--duration-seconds",
                "30",
                "--max-cycles",
                "1",
                "--seed",
                "1",
                "--output",
                "unused",
                "--pg-bin",
                "unused",
            ]
        )
        == 1
    )
    assert json.loads(capsys.readouterr().out)["state"] == "FAILED"
    report = json.loads((output / "summary.json").read_text())
    assert report["reason"] == "lifecycle_unconfirmed" and report["cycles"] == 1
    assert report["certification"] == "HELD"


def test_backpressured_heartbeat_cannot_block_or_drop_authoritative_result_files(tmp_path):
    import os
    import threading

    tool = load()
    read_fd, write_fd = os.pipe()
    thread = None
    try:
        os.set_blocking(write_fd, False)
        while True:
            try:
                os.write(write_fd, b"x" * 4096)
            except BlockingIOError:
                break
        os.set_blocking(write_fd, True)
        heartbeat = tool.BoundedHeartbeat(fd=write_fd)
        sink = tool.ReportSink(tmp_path, heartbeat)
        errors = []

        def write_event():
            try:
                sink.event({"index": 0, "fixture": "positive", "outcome": "HELD"})
            except BaseException as error:
                errors.append(error)

        thread = threading.Thread(target=write_event, daemon=True)
        thread.start()
        thread.join(timeout=1)
        was_blocked = thread.is_alive()
        if was_blocked:
            # Unblock a broken implementation before making the failing assertion.
            os.close(read_fd)
            read_fd = None
            thread.join(timeout=1)
        assert not was_blocked, "optional stdout blocked the authoritative result writer"
        assert errors == []
        assert os.get_blocking(write_fd) is True
        assert heartbeat.snapshot() == {
            "attempts": 1,
            "sent": 0,
            "dropped": 1,
            "partial": 0,
            "bytes_written": 0,
        }
        record = json.loads((tmp_path / "cycles.jsonl").read_text())
        assert record == {"index": 0, "fixture": "positive", "outcome": "HELD"}
        sink.finish({"state": "COMPLETED", "cycles": 1, "certification": "HELD"})
        heartbeat.emit({"state": "COMPLETED", "cycles": 1})
        sink.finish_heartbeat()
        summary = json.loads((tmp_path / "summary.json").read_text())
        telemetry = json.loads((tmp_path / "heartbeat.json").read_text())
        assert summary["cycles"] == 1 and summary["heartbeat_before_final"]["dropped"] == 1
        assert telemetry["heartbeat"]["attempts"] == 2
        assert telemetry["heartbeat"]["dropped"] == 2
    finally:
        if read_fd is not None:
            os.close(read_fd)
        if thread is not None:
            thread.join(timeout=1)
        os.close(write_fd)


def test_broken_pipe_is_optional_and_descriptor_flags_are_restored():
    import os

    tool = load()
    read_fd, write_fd = os.pipe()
    os.close(read_fd)
    try:
        heartbeat = tool.BoundedHeartbeat(fd=write_fd)
        heartbeat.emit({"state": "HELD"})
        assert heartbeat.dropped == 1 and heartbeat.sent == 0
        assert os.get_blocking(write_fd) is True
    finally:
        os.close(write_fd)
