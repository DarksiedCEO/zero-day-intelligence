"""Cancel only an owned harness and verify its real server is stopped."""

import json
import os
import selectors
import signal
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize("phase", ["ready", "startup"])
def test_sigterm_stops_owned_server_and_removes_socket_alias(phase):
    root = Path(__file__).resolve().parents[2]
    binary = root / "artifacts/postgres-lab/install/bin"
    program = f"""
import importlib.util,json,sys,time,os,signal
from pathlib import Path
sys.path.insert(0,{str(root / "src")!r})
spec=importlib.util.spec_from_file_location('cancel_lab',{str(root / "tools/postgres_lab.py")!r})
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
binary=Path({str(binary)!r})
artifacts=Path({str(root / "artifacts/postgres-cancellation")!r})
phase={phase!r}
original_run=module.subprocess.run
def cancel_at_start(args,**kwargs):
    if phase=='startup' and args[-1]=='start':
        run=Path(kwargs['cwd'])
        owner=json.loads((run/'.genesis-postgres-lab.json').read_text())
        conf=(run/'data/postgresql.conf').read_text().splitlines()
        matches=[line for line in conf if line.startswith('unix_socket_directories =')]
        alias=matches[0].split("'")[1]
        print(json.dumps({{'run':str(run),'data':str(run/'data'),'alias':alias,'lab_id':owner['lab_id']}}),flush=True)
        os.kill(os.getpid(),signal.SIGTERM)
    return original_run(args,**kwargs)
module.subprocess.run=cancel_at_start
with module.owned_postgres(binary,artifact_root=artifacts) as config:
    with config.connect() as db:
        assert db.execute('SELECT 42').fetchone()==(42,)
    print(json.dumps({{'run':str(config.owned_root),'data':str(config.data_dir),'alias':str(config.socket_dir),'lab_id':config.lab_id}}),flush=True)
    time.sleep(60)
"""
    child = subprocess.Popen(  # noqa: S603 - trusted own-cluster helper, no shell
        [sys.executable, "-I", "-c", program],
        cwd=root,
        env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    owned = None
    try:
        assert child.stdout is not None
        with selectors.DefaultSelector() as selector:
            selector.register(child.stdout, selectors.EVENT_READ)
            assert selector.select(timeout=30), "owned cancellation harness did not become ready"
        line = child.stdout.readline()
        assert line, "owned cancellation harness exited before a live query"
        owned = json.loads(line)
        if phase == "ready":
            os.kill(child.pid, signal.SIGTERM)
        assert child.wait(timeout=30) == 128 + signal.SIGTERM
        run, data, alias = (Path(owned[key]) for key in ("run", "data", "alias"))
        lifecycle = json.loads((run / "lifecycle.json").read_text())
        assert lifecycle["lab_id"] == owned["lab_id"]
        assert lifecycle["stopped"] is True
        assert not (data / "postmaster.pid").exists()
        assert not alias.parent.exists()
        assert any(c["name"] == "start" and c["exit_code"] == 0 for c in lifecycle["commands"])
        assert any(c["name"] == "stop" and c["exit_code"] == 0 for c in lifecycle["commands"])
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)
        # Red-test safety: only the exact freshly returned owned cluster.
        if owned is not None:
            run, data, alias = (Path(owned[key]) for key in ("run", "data", "alias"))
            marker = json.loads((run / ".genesis-postgres-lab.json").read_text())
            assert marker == {
                "kind": "zero-day-postgres-lab",
                "lab_id": owned["lab_id"],
                "data_dir": str(data),
            }
            if (data / "postmaster.pid").exists():
                subprocess.run(  # noqa: S603 - exact fresh owned cluster only
                    [
                        str(binary / "pg_ctl"),
                        "-D",
                        str(data),
                        "-m",
                        "fast",
                        "-w",
                        "-t",
                        "20",
                        "stop",
                    ],
                    env={"PATH": "/usr/bin:/bin"},
                    check=True,
                    capture_output=True,
                    timeout=25,
                )
            if alias.is_symlink() and alias.resolve() == run / "socket":
                alias.unlink()
                (alias.parent / "owner.json").unlink()
                alias.parent.rmdir()
        if child.stdout:
            child.stdout.close()
        if child.stderr:
            child.stderr.close()
