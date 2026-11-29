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
    monkeypatch.setattr(tool, "MAX_HEARTBEAT_BYTES", 512)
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

    def completed_loop(*args, **kwargs):
        args[3]({"index": 0, "fixture": "positive"})
        return {"state": "COMPLETED", "reason": "cycle_limit", "cycles": 1}

    monkeypatch.setattr(tool, "run_loop", completed_loop)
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
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["state"] == "FAILED"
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
        summary = json.loads((tmp_path / "summary.json").read_text())
        telemetry = json.loads((tmp_path / "heartbeat.json").read_text())
        assert summary["cycles"] == 1 and summary["heartbeat_before_final"]["dropped"] == 1
        assert telemetry["heartbeat"]["attempts"] == 1
        assert telemetry["heartbeat"]["dropped"] == 1
        assert telemetry["snapshot_phase"] == "before_terminal_stdout"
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


def test_mandatory_metadata_failure_cannot_publish_success(tmp_path, monkeypatch):
    tool = load()
    sink = tool.ReportSink(tmp_path)
    sink.event({"index": 0, "fixture": "positive"})

    def unavailable(*args, **kwargs):
        raise OSError("synthetic metadata disk fault")

    monkeypatch.setattr(sink, "finish_heartbeat", unavailable)
    with pytest.raises(OSError, match="metadata"):
        sink.finish({"state": "COMPLETED", "cycles": 1, "certification": "HELD"})
    assert not (tmp_path / "summary.json").exists()


@pytest.mark.parametrize("record", ["summary", "heartbeat"])
@pytest.mark.parametrize("phase", ["write", "flush", "fsync", "close"])
def test_publication_io_failure_keeps_final_summary_absent(tmp_path, monkeypatch, record, phase):
    import errno
    from contextlib import contextmanager

    tool = load()
    sink = tool.ReportSink(tmp_path)
    sink.event({"index": 0, "fixture": "positive"})
    final = tmp_path / "summary.json"
    opened = {}
    seen = []
    fdopen, fsync = tool.os.fdopen, tool.os.fsync

    def inject(fd, operation):
        if opened.get(fd) == record and operation == phase:
            seen.append(final.exists())
            raise OSError(errno.EIO, f"{record} {phase} error")

    @contextmanager
    def fault_stream(fd, *args, **kwargs):
        with fdopen(fd, *args, **kwargs) as stream:
            class Writer:
                def write(self, body):
                    opened[fd] = "summary" if "state" in json.loads(body) else "heartbeat"
                    result = stream.write(body)
                    inject(fd, "write")
                    return result

                def flush(self):
                    stream.flush()
                    inject(fd, "flush")

                def fileno(self):
                    return fd

            yield Writer()
        inject(fd, "close")

    def fault_sync(fd):
        fsync(fd)
        inject(fd, "fsync")

    monkeypatch.setattr(tool.os, "fdopen", fault_stream)
    monkeypatch.setattr(tool.os, "fsync", fault_sync)
    with pytest.raises(OSError, match=f"{record} {phase}"):
        sink.finish({"state": "COMPLETED", "cycles": 1})
    assert seen == [False]
    assert not final.exists()


def test_concurrent_and_repeated_finish_preserve_first_publication(tmp_path, monkeypatch):
    import hashlib
    import threading

    tool = load()
    sink = tool.ReportSink(tmp_path)
    sink.event({"index": 0, "fixture": "positive"})
    started = threading.Event()
    release = threading.Event()
    errors = []
    finish_heartbeat = sink.finish_heartbeat

    def hold_owner(summary):
        if json.loads(summary)["cycles"] == 1:
            started.set()
            assert release.wait(timeout=5)
        finish_heartbeat(summary)

    def publish():
        try:
            sink.finish({"state": "COMPLETED", "cycles": 1})
        except Exception as exc:
            errors.append(exc)

    monkeypatch.setattr(sink, "finish_heartbeat", hold_owner)
    owner = threading.Thread(target=publish)
    owner.start()
    try:
        assert started.wait(timeout=5)
        assert not (tmp_path / "summary.json").exists()
        with pytest.raises(FileExistsError):
            sink.finish({"state": "COMPLETED", "cycles": 2})
    finally:
        release.set()
        owner.join(timeout=5)
    assert not owner.is_alive() and not errors
    with pytest.raises(FileExistsError):
        sink.finish({"state": "COMPLETED", "cycles": 3})
    final = tmp_path / "summary.json"
    assert json.loads(final.read_bytes())["cycles"] == 1
    assert final.stat().st_nlink == 1
    assert json.loads((tmp_path / "heartbeat.json").read_bytes())["summary_sha256"] == (
        hashlib.sha256(final.read_bytes()).hexdigest()
    )


def test_existing_summary_is_preserved_during_publication(tmp_path, monkeypatch):
    tool = load()
    sink = tool.ReportSink(tmp_path)
    sink.event({"index": 0, "fixture": "positive"})
    final = tmp_path / "summary.json"
    original = b'{"state":"FAILED"}\n'
    finish_heartbeat = sink.finish_heartbeat

    def existing_result(summary):
        finish_heartbeat(summary)
        final.write_bytes(original)

    monkeypatch.setattr(sink, "finish_heartbeat", existing_result)
    with pytest.raises(FileExistsError):
        sink.finish({"state": "COMPLETED", "cycles": 1})
    assert final.read_bytes() == original


def test_publication_preserves_existing_summary_with_stale_absence_observations(
    tmp_path, monkeypatch
):
    tool = load()
    sink = tool.ReportSink(tmp_path)
    sink.event({"index": 0, "fixture": "positive"})
    final = tmp_path / "summary.json"
    original = b'{"state":"FAILED","cycles":0}\n'
    final.write_bytes(original)
    # A cached observation cannot grant permission to replace an existing result.
    monkeypatch.setattr(tool.os.path, "lexists", lambda _: False)
    with pytest.raises(FileExistsError):
        sink.finish({"state": "COMPLETED", "cycles": 1})
    assert final.read_bytes() == original


def test_native_exclusive_publication_handles_absent_and_occupied_names(tmp_path):
    tool = load()
    staged = tmp_path / "staged"
    final = tmp_path / "published"
    staged.write_bytes(b"first")
    tool.publish_exclusively(staged, final)
    assert not staged.exists() and final.read_bytes() == b"first"
    assert final.stat().st_nlink == 1
    staged.write_bytes(b"second")
    with pytest.raises(FileExistsError):
        tool.publish_exclusively(staged, final)
    assert staged.read_bytes() == b"second" and final.read_bytes() == b"first"


@pytest.mark.parametrize("unavailable", ["platform", "symbol"])
def test_publication_backend_unavailable_preserves_staged_summary(
    tmp_path, monkeypatch, unavailable
):
    import ctypes

    tool = load()
    sink = tool.ReportSink(tmp_path)
    sink.event({"index": 0, "fixture": "positive"})
    if unavailable == "platform":
        monkeypatch.setattr(tool.sys, "platform", "unsupported")
    else:
        monkeypatch.setattr(ctypes, "CDLL", lambda *_args, **_kwargs: object())
    with pytest.raises(OSError, match="exclusive publication"):
        sink.finish({"state": "COMPLETED", "cycles": 1})
    assert not (tmp_path / "summary.json").exists()
    assert (tmp_path / ".summary.pending").is_file()


@pytest.mark.parametrize("deadline", [True, "2026-11-30T02:00:00Z", datetime(2026, 11, 30)])
def test_absolute_deadline_options_reject_non_aware_datetime(deadline):
    tool = load()
    with pytest.raises(ValueError, match="deadline"):
        tool.Options(30, 2, 7, deadline_utc=deadline)


def test_absolute_deadline_normalizes_timezone():
    from datetime import timezone

    tool = load()
    value = datetime(2026, 11, 29, 18, tzinfo=timezone(timedelta(hours=-8)))
    options = tool.Options(30, 2, 7, deadline_utc=value)
    assert options.deadline_utc == datetime(2026, 11, 30, 2, tzinfo=UTC)
    assert options.deadline_utc.tzinfo is UTC


def test_absolute_deadline_stops_next_cycle_after_wall_clock_jump():
    tool = load()
    start = datetime(2026, 11, 29, 18, tzinfo=UTC)
    now = [start]
    calls = []

    def execute(index, deadline):
        calls.append(index)
        return {"index": index}

    def emit(result):
        # A suspended host may advance UTC while its monotonic clock barely moves.
        now[0] = start + timedelta(hours=1)

    result = tool.run_loop(
        tool.Options(300, 10, 7, deadline_utc=start + timedelta(minutes=1)),
        execute,
        lambda: 0,
        emit,
        wall_now=lambda: now[0],
    )
    assert calls == [0]
    assert result["cycles"] == 1 and result["state"] == "COMPLETED"
    assert result["reason"] == "insufficient_wall_cycle_window"
    assert result["elapsed_seconds"] == 0


def test_absolute_deadline_denies_initial_dispatch_with_inadequate_wall_window():
    tool = load()
    now = datetime(2026, 11, 29, 18, tzinfo=UTC)
    result = tool.run_loop(
        tool.Options(300, 10, 7, deadline_utc=now + timedelta(seconds=15)),
        lambda *_: pytest.fail("inadequate wall window dispatched"),
        lambda: 0,
        lambda *_: None,
        wall_now=lambda: now,
    )
    assert result["cycles"] == 0 and result["state"] == "FAILED"
    assert result["reason"] == "insufficient_wall_cycle_window"


def test_absolute_deadline_jump_during_wait_never_returns_resolution_time():
    tool = load()
    start = datetime(2026, 11, 29, 18, tzinfo=UTC)
    wall = iter([start, start, start + timedelta(hours=1)])
    with pytest.raises(tool.SoakFailure, match="absolute UTC deadline"):
        tool.wait_after(
            start + timedelta(seconds=1),
            100,
            deadline_utc=start + timedelta(seconds=30),
            utc_now=lambda: next(wall),
            monotonic=lambda: 0,
            sleep=lambda _: None,
        )


def test_absolute_deadline_does_not_replace_monotonic_bound():
    tool = load()
    start = datetime(2026, 11, 29, 18, tzinfo=UTC)
    with pytest.raises(tool.SoakFailure, match="monotonic"):
        tool.wait_after(
            start,
            1,
            deadline_utc=start + timedelta(hours=1),
            utc_now=lambda: start,
            monotonic=lambda: 1,
            sleep=lambda _: pytest.fail("monotonic deadline ignored"),
        )


def test_absolute_deadline_expired_before_crash_helper_never_spawns(monkeypatch):
    tool = load()
    start = datetime(2026, 11, 29, 18, tzinfo=UTC)
    monkeypatch.setattr(tool, "utc_now", lambda: start)
    monkeypatch.setattr(tool.subprocess, "Popen", lambda *_a, **_kw: pytest.fail("helper spawned"))
    with pytest.raises(tool.SoakFailure, match="absolute UTC deadline"):
        tool.crash_control(None, "unused", 0, float("inf"), deadline_utc=start)


def test_absolute_deadline_expired_before_cycle_never_touches_database(monkeypatch):
    tool = load()
    start = datetime(2026, 11, 29, 18, tzinfo=UTC)
    monkeypatch.setattr(tool, "utc_now", lambda: start)
    monkeypatch.setattr(tool, "unchanged", lambda *_a, **_kw: pytest.fail("work began"))
    with pytest.raises(tool.SoakFailure, match="absolute UTC deadline"):
        tool.cycle(None, "unused", 0, float("inf"), tool.Options(30, 1, 7, deadline_utc=start), {})


@pytest.mark.parametrize(
    "text",
    [
        "2026-11-30", "2026-11-30T02:00:00", "nan", "2026-13-01T00:00:00Z",
        "2026-11-30T02:00Z", "2026-11-30T02:00:00+00:60", "2026-11-30T02:00:00+01:99",
    ],
)
def test_deadline_cli_requires_full_aware_rfc3339(text):
    tool = load()
    with pytest.raises(ValueError):
        tool.parse_deadline_utc(text)


def test_deadline_cli_accepts_z_and_numeric_timezone():
    tool = load()
    expected = datetime(2026, 11, 30, 2, tzinfo=UTC)
    assert tool.parse_deadline_utc("2026-11-30T02:00:00Z") == expected
    assert tool.parse_deadline_utc("2026-11-29T18:00:00-08:00") == expected


def test_expired_cli_deadline_never_starts_source_inspection_or_server(
    tmp_path, monkeypatch, capsys
):
    tool = load()
    now = datetime(2026, 11, 29, 18, tzinfo=UTC)
    monkeypatch.setattr(tool, "utc_now", lambda: now)
    monkeypatch.setattr(tool, "validate_artifact_root", lambda _: tmp_path / "run")
    monkeypatch.setattr(tool, "fingerprint", lambda **_: pytest.fail("inspection began"))
    monkeypatch.setattr(tool, "owned_postgres", lambda *_a, **_kw: pytest.fail("server began"))
    code = tool.main(
        [
            "--duration-seconds",
            "30",
            "--max-cycles",
            "1",
            "--seed",
            "7",
            "--deadline-utc",
            now.isoformat(),
            "--output",
            "unused",
            "--pg-bin",
            "unused",
        ]
    )
    assert code == 1
    assert json.loads(capsys.readouterr().out)["state"] == "FAILED"


def test_absolute_deadline_after_source_inspection_prevents_server_start(
    tmp_path, monkeypatch, capsys
):
    tool = load()
    start = datetime(2026, 11, 29, 18, tzinfo=UTC)
    now = [start]
    monotonic = [0.0]
    monkeypatch.setattr(tool, "utc_now", lambda: now[0])
    monkeypatch.setattr(tool.time, "monotonic", lambda: monotonic[0])
    monkeypatch.setattr(tool, "validate_artifact_root", lambda _: tmp_path / "run")

    def inspect(**kwargs):
        now[0] = start + timedelta(hours=1)
        return {"fixture": True}

    monkeypatch.setattr(tool, "fingerprint", inspect)
    monkeypatch.setattr(tool, "owned_postgres", lambda *_a, **_kw: pytest.fail("server began"))
    finish = tool.ReportSink.finish

    def slow_publication(sink, report):
        now[0] += timedelta(seconds=5)
        monotonic[0] += 5
        finish(sink, report)

    monkeypatch.setattr(tool.ReportSink, "finish", slow_publication)
    code = tool.main(
        [
            "--duration-seconds",
            "300",
            "--max-cycles",
            "1",
            "--seed",
            "7",
            "--deadline-utc",
            (start + timedelta(minutes=1)).isoformat(),
            "--output",
            "unused",
            "--pg-bin",
            "unused",
        ]
    )
    assert code == 1
    terminal = json.loads(capsys.readouterr().out)
    assert terminal["state"] == "FAILED"
    assert terminal["publication_finished_at"] == (start + timedelta(seconds=3605)).isoformat()
    assert terminal["elapsed_before_terminal_stdout_seconds"] == 5
    report = json.loads((tmp_path / "run/summary.json").read_text())
    assert report["cycles"] == 0
    assert report["wall_elapsed_before_publication_seconds"] == 3600
    assert report["elapsed_before_publication_seconds"] == 0
    assert report["recorded_before_publication_at"] == (start + timedelta(seconds=3600)).isoformat()
    assert not {"ended_at", "actual_elapsed_seconds", "wall_elapsed_seconds"} & report.keys()


def test_absolute_deadline_during_helper_wait_contains_only_owned_child(tmp_path, monkeypatch):
    import os
    from types import SimpleNamespace

    tool = load()
    start = datetime(2026, 11, 29, 18, tzinfo=UTC)
    wall = iter([start, start + timedelta(hours=1)])
    monkeypatch.setattr(tool, "utc_now", lambda: next(wall))
    monkeypatch.setattr(tool.time, "monotonic", lambda: 0)
    read_out, write_out = os.pipe()
    read_err, write_err = os.pipe()

    class Child:
        stdout = os.fdopen(read_out, "rb")
        stderr = os.fdopen(read_err, "rb")
        killed = False
        reaped = False

        def poll(self):
            return -9 if self.killed else None

        def kill(self):
            self.killed = True

        def wait(self, *, timeout):
            assert timeout == 5
            self.reaped = True
            return -9

    child = Child()
    monkeypatch.setattr(tool.subprocess, "Popen", lambda *_a, **_kw: child)
    config = SimpleNamespace(
        socket_dir=tmp_path, data_dir=tmp_path, owned_root=tmp_path,
        database="genesis", user="genesis", port=57439, lab_id="lab-control",
    )
    try:
        with pytest.raises(tool.SoakFailure, match="absolute UTC deadline"):
            tool.crash_control(config, "unused", 0, 100, deadline_utc=start + timedelta(minutes=1))
        assert child.killed and child.reaped
        assert child.stdout.closed and child.stderr.closed
    finally:
        child.stdout.close()
        child.stderr.close()
        os.close(write_out)
        os.close(write_err)


def test_expired_source_inspection_never_spawns_git(monkeypatch):
    tool = load()
    start = datetime(2026, 11, 29, 18, tzinfo=UTC)
    monkeypatch.setattr(tool, "utc_now", lambda: start)
    monkeypatch.setattr(tool.subprocess, "Popen", lambda *_a, **_kw: pytest.fail("Git began"))
    with pytest.raises(tool.SoakFailure, match="absolute UTC deadline"):
        tool.fingerprint(deadline_utc=start)


@pytest.mark.parametrize("fault", ["empty", "missing", "same-length", "replace-inode", "symlink"])
def test_sink_verifies_accepted_cycle_stream_before_publication(tmp_path, fault):
    tool = load()
    sink = tool.ReportSink(tmp_path)
    sink.event({"index": 0, "fixture": "positive"})
    path = tmp_path / "cycles.jsonl"
    raw = path.read_bytes()
    if fault == "empty":
        path.write_bytes(b"")
    elif fault == "missing":
        path.unlink()
    elif fault == "same-length":
        path.write_bytes(raw.replace(b"positive", b"negative"))
    else:
        path.unlink()
        other = tmp_path / "other"
        other.write_bytes(raw)
        if fault == "symlink":
            path.symlink_to(other)
        else:
            other.rename(path)
    with pytest.raises((tool.SoakFailure, OSError)):
        sink.finish({"state": "COMPLETED", "cycles": 1})
    assert not (tmp_path / "summary.json").exists()


def test_sink_receipt_binds_actual_stream_bytes_count_and_hash(tmp_path):
    import hashlib

    tool = load()
    sink = tool.ReportSink(tmp_path)
    sink.event({"index": 0, "fixture": "positive"})
    sink.finish({"state": "COMPLETED", "cycles": 1})
    value = json.loads((tmp_path / "summary.json").read_text())
    raw = (tmp_path / "cycles.jsonl").read_bytes()
    assert value["cycle_stream"] == {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "bytes": len(raw),
        "records": 1,
    }


def test_sink_denies_late_stream_mutation_before_exclusive_publish(tmp_path, monkeypatch):
    tool = load()
    sink = tool.ReportSink(tmp_path)
    sink.event({"index": 0, "fixture": "positive"})
    original = sink.finish_heartbeat

    def late(summary):
        original(summary)
        path = tmp_path / "cycles.jsonl"
        path.write_bytes(path.read_bytes().replace(b"positive", b"negative"))

    monkeypatch.setattr(sink, "finish_heartbeat", late)
    with pytest.raises(tool.SoakFailure):
        sink.finish({"state": "COMPLETED", "cycles": 1})
    assert not (tmp_path / "summary.json").exists()


def test_sink_count_must_match_provided_cycle_total(tmp_path):
    tool = load()
    sink = tool.ReportSink(tmp_path)
    sink.event({"index": 0, "fixture": "positive"})
    with pytest.raises(tool.SoakFailure):
        sink.finish({"state": "COMPLETED", "cycles": 2})


@pytest.mark.parametrize("record", ["summary", "heartbeat"])
def test_full_length_silent_metadata_write_fault_prevents_publication(
    tmp_path, monkeypatch, record
):
    from contextlib import contextmanager

    tool = load()
    sink = tool.ReportSink(tmp_path)
    sink.event({"index": 0, "fixture": "positive"})
    original = tool.os.fdopen
    injected = []

    @contextmanager
    def silently_changed(fd, *args, **kwargs):
        with original(fd, *args, **kwargs) as stream:

            class Writer:
                def write(self, body):
                    value = json.loads(body)
                    kind = "summary" if "state" in value else "heartbeat"
                    changed = body
                    if kind == record:
                        if kind == "summary":
                            changed = body.replace(b'"cycles":1', b'"cycles":2', 1)
                        else:
                            digest = value["summary_sha256"].encode()
                            flip = b"0" if digest[:1] != b"0" else b"1"
                            changed = body.replace(digest, flip + digest[1:], 1)
                        assert changed != body and len(changed) == len(body)
                        injected.append(kind)
                    return stream.write(changed)

                def flush(self):
                    stream.flush()

                def fileno(self):
                    return stream.fileno()

            yield Writer()

    monkeypatch.setattr(tool.os, "fdopen", silently_changed)
    with pytest.raises(tool.SoakFailure, match="metadata"):
        sink.finish({"state": "COMPLETED", "cycles": 1})
    assert injected == [record] and not (tmp_path / "summary.json").exists()


def test_sink_initial_fstat_fault_closes_created_descriptor(tmp_path, monkeypatch):
    import os

    tool = load()
    original = tool.os.fstat
    descriptor = []

    def fault(fd):
        descriptor.append(fd)
        raise OSError("synthetic initial fstat failure")

    monkeypatch.setattr(tool.os, "fstat", fault)
    with pytest.raises(OSError, match="initial fstat"):
        tool.ReportSink(tmp_path)
    monkeypatch.setattr(tool.os, "fstat", original)
    assert len(descriptor) == 1
    with pytest.raises(OSError):
        os.fstat(descriptor[0])
