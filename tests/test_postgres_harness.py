"""The requested database profile must refuse unsafe setup before execution."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path

import pytest


@pytest.mark.parametrize("kind", ["valid", "changed", "large", "symlink", "fifo", "hardlink"])
def test_marker_inspection_is_bounded_regular_and_exact(tmp_path, kind):
    tool = load_tool()
    path = tmp_path / "marker"
    expected = {"kind": "owned-test", "id": "synthetic"}
    body = json.dumps(expected)
    if kind == "symlink":
        target = tmp_path / "target"
        target.write_text(body)
        path.symlink_to(target)
    elif kind == "fifo":
        os.mkfifo(path)
    elif kind == "hardlink":
        target = tmp_path / "target"
        target.write_text(body)
        os.link(target, path)
    else:
        path.write_text(body if kind == "valid" else "x" * (8192 if kind == "large" else 1))
    assert tool.marker_matches(path, expected) is (kind == "valid")


def load_tool():
    path = Path(__file__).resolve().parents[1] / "tools/postgres_lab.py"
    spec = importlib.util.spec_from_file_location("postgres_lab_tool", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_harness_refuses_outside_worktree_artifacts(tmp_path):
    tool = load_tool()
    with pytest.raises(ValueError, match="artifact"):
        tool.validate_artifact_root(tmp_path)


def test_harness_rejects_foreign_binary_manifest_before_execution(tmp_path):
    tool = load_tool()
    (tmp_path / "postgres").write_text("not an authorized server")
    with pytest.raises(ValueError, match="manifest"):
        tool.validate_server_binaries(tmp_path)


def test_missing_requested_postgres_profile_is_not_a_skip(tmp_path):
    tool = load_tool()
    with pytest.raises(ValueError):
        with tool.owned_postgres(tmp_path / "missing", artifact_root=tmp_path):
            pytest.fail("missing server cannot satisfy an integration profile")


def test_harness_requires_hashes_for_every_executed_binary(tmp_path, monkeypatch):
    tool = load_tool()
    monkeypatch.setattr(tool, "ROOT", tmp_path)
    lab = tmp_path / "artifacts/postgres-lab"
    binaries = lab / "install/bin"
    binaries.mkdir(parents=True)
    for name in ("postgres", "initdb", "pg_ctl", "psql"):
        (binaries / name).write_text("synthetic binary " + name)

    def digest(name):
        return hashlib.sha256((binaries / name).read_bytes()).hexdigest()

    manifest = {
        "sha256": tool.SOURCE_SHA256,
        "version": "18.7",
        "server_binary_sha256": digest("postgres"),
        "binaries_sha256": {
            name: digest(name) for name in ("postgres", "initdb", "pg_ctl", "psql")
        },
    }
    (lab / "manifest.json").write_text(json.dumps(manifest))
    assert tool.validate_server_binaries(binaries) == binaries
    (binaries / "pg_ctl").write_text("tampered helper must never execute")
    with pytest.raises(ValueError, match="manifest"):
        tool.validate_server_binaries(binaries)


def test_discovery_profile_cannot_report_a_held_startup_as_completed():
    from types import SimpleNamespace

    tool = load_tool()
    incomplete = SimpleNamespace(
        persistence_backend="postgresql-laboratory",
        outcome="HELD",
        certification="HELD",
        stage_history=("STARTED", "SCOUTED", "FAILED"),
        evaluations=(),
    )
    with pytest.raises(RuntimeError, match="complete"):
        tool.require_complete_discovery(incomplete, "positive")


def test_cancellation_guard_restores_caller_and_nested_handler():
    import signal

    tool = load_tool()
    previous = signal.getsignal(signal.SIGTERM)
    with tool._cancellation_guard():
        outer = signal.getsignal(signal.SIGTERM)
        with pytest.raises(SystemExit) as cancelled:
            with tool._cancellation_guard():
                handler = signal.getsignal(signal.SIGTERM)
                handler(signal.SIGTERM, None)
        assert cancelled.value.code == 143
        assert signal.getsignal(signal.SIGTERM) is outer
    assert signal.getsignal(signal.SIGTERM) is previous


def test_lifecycle_rejects_background_thread_before_resources():
    import threading

    tool = load_tool()
    errors = []

    def background():
        try:
            with tool.owned_postgres(Path("missing"), artifact_root=Path("missing")):
                pytest.fail("background lifecycle cannot start")
        except RuntimeError as error:
            errors.append(str(error))

    thread = threading.Thread(target=background)
    thread.start()
    thread.join(timeout=5)
    assert not thread.is_alive()
    assert errors == ["owned PostgreSQL lifecycle requires the main thread"]


def test_cleanup_defers_both_signals_and_restores_previous_mask(monkeypatch):
    import signal

    tool = load_tool()
    previous = {signal.SIGUSR1}
    calls = []

    def mask(how, selected):
        calls.append((how, selected))
        return previous

    monkeypatch.setattr(signal, "pthread_sigmask", mask)
    with pytest.raises(RuntimeError, match="cleanup"):
        with tool._defer_cleanup_signals():
            raise RuntimeError("cleanup")
    assert calls == [
        (signal.SIG_BLOCK, {signal.SIGTERM, signal.SIGINT}),
        (signal.SIG_SETMASK, previous),
    ]


def test_startup_defers_cancellation_until_command_finishes_without_masking():
    import signal

    tool = load_tool()
    previous = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT)}
    completed = []
    with pytest.raises(SystemExit) as cancelled:
        with tool._defer_startup_cancellation():
            handler = signal.getsignal(signal.SIGTERM)
            handler(signal.SIGTERM, None)
            completed.append("bounded start command returned")
    assert cancelled.value.code == 143
    assert completed == ["bounded start command returned"]
    assert {s: signal.getsignal(s) for s in previous} == previous


def test_setup_sigterm_removes_new_alias_without_starting_server(tmp_path, monkeypatch):
    import os
    import signal

    tool = load_tool()
    monkeypatch.setattr(tool, "ROOT", tmp_path)
    monkeypatch.setattr(tool, "validate_server_binaries", lambda path: path)
    original_mkdtemp = tool.tempfile.mkdtemp
    aliases = []

    def cancel_after_create(*args, **kwargs):
        value = original_mkdtemp(*args, **kwargs)
        if kwargs.get("prefix") == "genesis-pg-":
            aliases.append(Path(value))
            os.kill(os.getpid(), signal.SIGTERM)
        return value

    monkeypatch.setattr(tool.tempfile, "mkdtemp", cancel_after_create)
    monkeypatch.setattr(tool.subprocess, "run", lambda *args, **kwargs: pytest.fail("no server"))
    previous = signal.getsignal(signal.SIGTERM)
    try:
        with pytest.raises(SystemExit) as cancelled:
            with tool.owned_postgres(tmp_path / "unused", artifact_root=tmp_path / "artifacts/lab"):
                pytest.fail("cancelled setup cannot yield")
        assert cancelled.value.code == 143
        assert signal.getsignal(signal.SIGTERM) is previous
        assert len(aliases) == 1 and not aliases[0].exists()
        runs = list((tmp_path / "artifacts/lab").glob("run-*"))
        assert len(runs) == 1
        lifecycle = json.loads((runs[0] / "lifecycle.json").read_text())
        assert lifecycle["commands"] == []
        assert lifecycle["server_started"] is False
        assert lifecycle["stopped"] is True
    finally:
        # The red implementation exits before creating anything inside this own directory.
        for alias in aliases:
            if alias.exists():
                alias.rmdir()
