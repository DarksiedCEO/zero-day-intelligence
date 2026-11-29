"""Only newly created clusters and separately owned harmless helpers are touched."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("process_lab", ROOT / "tools/postgres_lab.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


@pytest.mark.parametrize("tamper", ["none", "delete", "helper"])
def test_retained_child_shutdown_ignores_pid_file(tamper):
    helper = subprocess.Popen([sys.executable, "-I", "-c", "import time;time.sleep(90)"],
                              env={"PATH": "/usr/bin:/bin"}, close_fds=True)
    try:
        with module.owned_postgres(ROOT / "artifacts/postgres-lab/install/bin",
                                   artifact_root=ROOT / "artifacts/owned-process-test") as config:
            pidfile = config.data_dir / "postmaster.pid"
            if tamper == "delete":
                pidfile.unlink()
            elif tamper == "helper":
                lines = pidfile.read_text().splitlines()
                lines[0] = str(helper.pid)
                pidfile.write_text("\n".join(lines) + "\n")
            with config.connect() as db:
                assert db.execute("SELECT 42").fetchone() == (42,)
        record = json.loads((config.owned_root / "lifecycle.json").read_text())
        assert record["lifecycle_version"] == 2
        assert record["stopped"] is True
        process = record["processes"][0]
        assert process["reaped"] and process["returncode"] == 0
        assert process["shutdown"] == {"method": "Popen.send_signal", "signal": 2,
                                        "attempted": True, "forced": False}
        assert helper.poll() is None
        assert not config.socket_dir.parent.exists()
    finally:
        helper.terminate()
        helper.wait(timeout=5)


def test_marker_corruption_still_reaps_actual_owned_child():
    run = None
    with pytest.raises(RuntimeError, match="marker changed"):
        with module.owned_postgres(ROOT / "artifacts/postgres-lab/install/bin",
                                   artifact_root=ROOT / "artifacts/owned-process-test") as config:
            run = config.owned_root
            (run / ".genesis-postgres-lab.json").write_text("{}")
    record = json.loads((run / "lifecycle.json").read_text())
    assert record["stopped"] is True
    assert record["processes"][0]["returncode"] == 0
    assert record["faults"] == ["owned database marker changed"]


def test_unexpected_owned_child_exit_is_failure(monkeypatch):
    original = module.subprocess.Popen
    children = []

    def capture(args, **kwargs):
        process = original(args, **kwargs)
        if Path(args[0]).name == "postgres":
            children.append(process)
        return process

    monkeypatch.setattr(module.subprocess, "Popen", capture)
    with pytest.raises(RuntimeError, match="did not shut down normally"):
        with module.owned_postgres(ROOT / "artifacts/postgres-lab/install/bin",
                                   artifact_root=ROOT / "artifacts/owned-process-test") as config:
            # Signal the retained child object created by this exact context.
            children[0].send_signal(2)
            assert children[0].wait(timeout=20) == 0
    record = json.loads((config.owned_root / "lifecycle.json").read_text())
    assert record["stopped"] is True
    assert record["faults"]
    assert record["processes"][0]["shutdown"]["attempted"] is False


def test_forced_containment_cannot_report_clean_completion(monkeypatch):
    original = module.subprocess.Popen
    children = []

    def capture(args, **kwargs):
        process = original(args, **kwargs)
        if Path(args[0]).name == "postgres":
            children.append(process)
        return process

    monkeypatch.setattr(module.subprocess, "Popen", capture)
    with pytest.raises(RuntimeError, match="did not shut down normally"):
        with module.owned_postgres(ROOT / "artifacts/postgres-lab/install/bin",
                                   artifact_root=ROOT / "artifacts/owned-process-test") as config:
            process = children[0]
            real_wait = process.wait
            calls = []

            def timeout_once(timeout):
                calls.append(timeout)
                if len(calls) == 1:
                    raise subprocess.TimeoutExpired(process.args, timeout)
                return real_wait(timeout=timeout)

            # Inject wait timeout, leaving the exact retained child for containment.
            monkeypatch.setattr(process, "wait", timeout_once)
    record = json.loads((config.owned_root / "lifecycle.json").read_text())
    assert calls == [20, 5]
    assert record["stopped"] is True
    assert record["faults"]
    assert record["processes"][0]["shutdown"]["forced"] is True
