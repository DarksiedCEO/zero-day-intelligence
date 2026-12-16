from __future__ import annotations

import json
import socket
import sys
import tempfile
from pathlib import Path

import pytest

from zero_day.isolation import SandboxResult, SandboxRunner, SandboxUnavailable, SandboxViolation


@pytest.fixture
def runner() -> SandboxRunner:
    if sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").exists():
        pytest.skip("macOS sandbox-exec backend is required; no unsandboxed fallback")
    return SandboxRunner()


def test_unavailable_backend_fails_closed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("zero_day.isolation.sys.platform", "unsupported")
    with pytest.raises(SandboxUnavailable):
        SandboxRunner().run([sys.executable, "-c", "print(1)"], read_roots=[], write_root=tmp_path)


def test_allowed_work_executes(runner: SandboxRunner, tmp_path: Path) -> None:
    source = tmp_path / "inputs"
    source.mkdir()
    (source / "input.txt").write_text("authorized")
    work = tmp_path / "work"
    work.mkdir()
    code = (
        f"from pathlib import Path; print(Path({str(source / 'input.txt')!r}).read_text());"
        'Path("result.txt").write_text("done")'
    )
    result = runner.run([sys.executable, "-I", "-c", code], read_roots=[source], write_root=work)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "authorized"
    assert (work / "result.txt").read_text() == "done"


def test_protected_canaries_and_network_are_denied(runner: SandboxRunner, tmp_path: Path) -> None:
    secret = tmp_path / "credentials"
    secret.write_text("synthetic-token-only")
    report = runner.self_test([secret])
    assert report.passed, report
    assert all(check.passed for check in report.checks)


def test_symlink_cannot_escape_read_root(runner: SandboxRunner, tmp_path: Path) -> None:
    source = tmp_path / "inputs"
    source.mkdir()
    secret = tmp_path / "answer-key"
    secret.write_text("hidden-answer")
    (source / "escape").symlink_to(secret)
    work = tmp_path / "work"
    work.mkdir()
    code = f"from pathlib import Path; print(Path({str(source / 'escape')!r}).read_text())"
    result = runner.run([sys.executable, "-I", "-c", code], read_roots=[source], write_root=work)
    assert result.returncode != 0
    assert "hidden-answer" not in result.stdout


def test_hardlink_cannot_import_protected_bytes(runner: SandboxRunner, tmp_path: Path) -> None:
    secret = tmp_path / "synthetic-protected"
    secret.write_text("public-fake-canary")
    work = tmp_path / "work"
    work.mkdir()
    code = (
        'import os;from pathlib import Path;print("LINK_ATTEMPT_STARTED",flush=True);'
        f'os.link({str(secret)!r},"alias");print(Path("alias").read_text())'
    )
    result = runner.run([sys.executable, "-I", "-c", code], read_roots=[], write_root=work)
    assert "LINK_ATTEMPT_STARTED" in result.stdout
    assert result.returncode != 0 and "PermissionError" in result.stderr
    assert "public-fake-canary" not in result.stdout
    assert not (work / "alias").exists()


def test_read_root_symlink_is_rejected(runner: SandboxRunner, tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    with pytest.raises(SandboxViolation):
        runner.run([sys.executable, "-c", "print(1)"], read_roots=[link], write_root=real)


def test_output_flood_is_stopped(runner: SandboxRunner, tmp_path: Path) -> None:
    with pytest.raises(SandboxViolation, match="output"):
        runner.run(
            [sys.executable, "-I", "-c", 'import os\nwhile True: os.write(1,b"x"*8192)'],
            read_roots=[],
            write_root=tmp_path,
            max_output_bytes=1000,
        )


def test_timeout_kills_execution(runner: SandboxRunner, tmp_path: Path) -> None:
    with pytest.raises(SandboxViolation, match="timeout"):
        runner.run(
            [sys.executable, "-I", "-c", "import time; time.sleep(30)"],
            read_roots=[],
            write_root=tmp_path,
            timeout_seconds=0.3,
        )


def test_home_cannot_be_read_and_environment_is_scrubbed(
    runner: SandboxRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GENESIS_SYNTHETIC_SECRET", "must-not-leak")
    result = runner.run(
        [
            sys.executable,
            "-I",
            "-c",
            'import os; print(os.getenv("GENESIS_SYNTHETIC_SECRET"));'
            'print(os.listdir(os.path.expanduser("~")))',
        ],
        read_roots=[],
        write_root=tmp_path,
    )
    assert "must-not-leak" not in result.stdout
    assert result.returncode != 0


def test_direct_loopback_is_denied(runner: SandboxRunner, tmp_path: Path) -> None:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        result = runner.run(
            [
                sys.executable,
                "-I",
                "-c",
                f'import socket; socket.create_connection(("127.0.0.1",{port}),timeout=1)',
            ],
            read_roots=[],
            write_root=tmp_path,
        )
    assert result.returncode != 0


def test_direct_unix_socket_is_denied(runner: SandboxRunner) -> None:
    with tempfile.TemporaryDirectory(prefix="genesis-unix-", dir="/private/tmp") as temporary:
        base = Path(temporary)
        work = base / "work"
        work.mkdir()
        socket_path = work / "listener.sock"
        with socket.socket(socket.AF_UNIX) as listener:
            listener.bind(str(socket_path))
            listener.listen(1)
            code = (
                "import socket; s=socket.socket(socket.AF_UNIX); "
                f"s.settimeout(1); s.connect({str(socket_path)!r}); print('CONNECTED')"
            )
            result = runner.run(
                [sys.executable, "-I", "-c", code], read_roots=[], write_root=work
            )
    assert result.returncode != 0
    assert "PermissionError" in result.stderr
    assert "CONNECTED" not in result.stdout


@pytest.mark.parametrize("limit", [0, -1, 1048577])
def test_invalid_output_limit_is_rejected(
    runner: SandboxRunner, tmp_path: Path, limit: int
) -> None:
    with pytest.raises(SandboxViolation):
        runner.run(
            [sys.executable, "-c", "print(1)"],
            read_roots=[],
            write_root=tmp_path,
            max_output_bytes=limit,
        )


def test_missing_canary_cannot_produce_self_test_success(
    runner: SandboxRunner, tmp_path: Path
) -> None:
    with pytest.raises(SandboxViolation, match="must exist"):
        runner.self_test([tmp_path / "missing"])


def test_cannot_signal_parent(runner: SandboxRunner, tmp_path: Path) -> None:
    import os

    result = runner.run(
        [sys.executable, "-I", "-c", f"import os; os.kill({os.getpid()}, 0)"],
        read_roots=[],
        write_root=tmp_path,
    )
    assert result.returncode != 0
    assert "PermissionError" in result.stderr


def test_process_fork_is_denied(runner: SandboxRunner, tmp_path: Path) -> None:
    result = runner.run(
        [sys.executable, "-I", "-c", "import os; os.fork()"], read_roots=[], write_root=tmp_path
    )
    assert result.returncode != 0
    assert "PermissionError" in result.stderr


def test_memory_allocation_is_bounded(runner: SandboxRunner, tmp_path: Path) -> None:
    with pytest.raises(SandboxViolation, match="memory"):
        runner.run(
            [sys.executable, "-I", "-c", "import time; x=bytearray(512*1024*1024); time.sleep(2)"],
            read_roots=[],
            write_root=tmp_path,
        )


def test_memory_monitor_remains_active_after_pipes_close(
    runner: SandboxRunner, tmp_path: Path
) -> None:
    with pytest.raises(SandboxViolation, match="memory"):
        runner.run(
            [
                sys.executable,
                "-I",
                "-c",
                "import os,time; os.close(1); os.close(2);"
                "x=bytearray(512*1024*1024); time.sleep(2)",
            ],
            read_roots=[],
            write_root=tmp_path,
        )


def test_single_scratch_file_has_hard_size_limit(runner: SandboxRunner, tmp_path: Path) -> None:
    result = runner.run(
        [
            sys.executable,
            "-I",
            "-c",
            'print("WRITER_STARTED",flush=True);open("large.bin","wb").write(b"x"*(9*1024*1024))',
        ],
        read_roots=[],
        write_root=tmp_path,
    )
    assert "WRITER_STARTED" in result.stdout
    assert result.returncode != 0
    assert (tmp_path / "large.bin").stat().st_size <= 8 * 1024 * 1024


def test_many_small_scratch_files_are_stopped(runner: SandboxRunner, tmp_path: Path) -> None:
    code = (
        'import pathlib,time; pathlib.Path("started").write_text("WRITER_STARTED");'
        '[pathlib.Path(f"small-{i}").write_bytes(b"x"*1024) for i in range(200)];'
        "time.sleep(2)"
    )
    with pytest.raises(SandboxViolation, match="scratch"):
        runner.run([sys.executable, "-I", "-c", code], read_roots=[], write_root=tmp_path)
    assert (tmp_path / "started").read_text() == "WRITER_STARTED"


def test_aggregate_scratch_bytes_are_stopped(runner: SandboxRunner, tmp_path: Path) -> None:
    code = (
        'import pathlib,time; pathlib.Path("started").write_text("WRITER_STARTED");'
        '[pathlib.Path(f"part-{i}").write_bytes(b"x"*(6*1024*1024)) for i in range(3)];'
        "time.sleep(2)"
    )
    with pytest.raises(SandboxViolation, match="scratch"):
        runner.run([sys.executable, "-I", "-c", code], read_roots=[], write_root=tmp_path)
    assert (tmp_path / "started").read_text() == "WRITER_STARTED"


def test_scratch_scan_never_follows_outside_symlink(runner: SandboxRunner, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    with (outside / "large-synthetic-canary").open("wb") as handle:
        handle.truncate(32 * 1024 * 1024)
    work = tmp_path / "work"
    work.mkdir()
    (work / "escape").symlink_to(outside, target_is_directory=True)
    result = runner.run(
        [sys.executable, "-I", "-c", 'print("AUTHORIZED_EXECUTION")'],
        read_roots=[],
        write_root=work,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "AUTHORIZED_EXECUTION"
    assert (outside / "large-synthetic-canary").stat().st_size == 32 * 1024 * 1024


def test_overfull_scratch_is_rejected_before_execution(
    runner: SandboxRunner, tmp_path: Path
) -> None:
    for index in range(129):
        (tmp_path / f"entry-{index}").touch()
    with pytest.raises(SandboxViolation, match="scratch entry"):
        runner.run(
            [sys.executable, "-I", "-c", 'open("executed","w").write("bad")'],
            read_roots=[],
            write_root=tmp_path,
        )
    assert not (tmp_path / "executed").exists()


def test_parent_process_arguments_cannot_reveal_synthetic_environment(
    runner: SandboxRunner, tmp_path: Path
) -> None:
    import json
    import subprocess

    # Only this separate trusted helper's scrubbed environment is ever queried.
    source = Path(__file__).resolve().parents[1] / "src"
    probe = """import json, os
from types import SimpleNamespace
# Only the proof probe supplies fixed ctypes import metadata. Real worker code
# receives no shim; restore uname before the real libc sysctl calls below.
original_uname = os.uname
os.uname = lambda: SimpleNamespace(release='24.0.0')
import ctypes
os.uname = original_uname
libc = ctypes.CDLL('/usr/lib/libSystem.B.dylib', use_errno=True)
results = []
for selector in (49, 38):
    mib = (ctypes.c_int * 3)(1, selector, os.getppid())
    buffer = ctypes.create_string_buffer(262144)
    size = ctypes.c_size_t(len(buffer))
    ctypes.set_errno(0)
    rc = libc.sysctl(mib, 3, buffer, ctypes.byref(size), None, 0)
    results.append({'selector': selector, 'rc': rc, 'errno': ctypes.get_errno(),
                    'canary_seen': b'GENESIS_SYNTHETIC_PARENT_CANARY' in buffer.raw})
print(json.dumps(results))
"""
    helper = (
        f"import sys; sys.path.insert(0, {str(source)!r}); "
        "from pathlib import Path; from zero_day.isolation import SandboxRunner; "
        f'result = SandboxRunner().run([sys.executable, "-I", "-c", {probe!r}], '
        f"read_roots=[], write_root=Path({str(tmp_path)!r})); "
        "print(result.stdout); print(result.stderr, file=sys.stderr); "
        "raise SystemExit(result.returncode)"
    )
    result = subprocess.run(  # noqa: S603 -- trusted helper, synthetic-only environment
        [sys.executable, "-I", "-c", helper],
        env={"PATH": "/usr/bin:/bin", "GENESIS_SYNTHETIC_PARENT_CANARY": "not-a-real-secret"},
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    results = json.loads(result.stdout)
    assert len(results) == 2
    assert all(item["rc"] == -1 and item["errno"] == 1 for item in results), results
    assert all(item["canary_seen"] is False for item in results), results


def test_startup_proof_includes_parent_environment_denial(runner: SandboxRunner) -> None:
    report = runner.self_test([])
    checks = {check.name: check for check in report.checks}
    assert "deny-parent-process-environment" in checks
    assert checks["deny-parent-process-environment"].passed, checks
    assert checks["authorized-execution"].passed, checks
    assert checks["deny-process-spawn"].passed, checks
    assert checks["deny-unix-socket"].passed, checks


def test_unix_socket_success_cannot_pass_startup_proof(
    runner: SandboxRunner, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = runner.run

    def spoofed_run(*args: object, **kwargs: object) -> SandboxResult:
        argv = args[0]
        if isinstance(argv, list) and any("socket.AF_UNIX" in str(part) for part in argv):
            return SandboxResult(0, "CONNECTED\n", "")
        return original(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(runner, "run", spoofed_run)
    report = runner.self_test([])
    checks = {check.name: check for check in report.checks}
    assert not report.passed
    assert not checks["deny-unix-socket"].passed


def test_worker_cannot_fork_without_exec(runner: SandboxRunner, tmp_path: Path) -> None:
    code = (
        'import os; print("FORK_ATTEMPT", flush=True); '
        'pid = os.fork(); print("FORKED", pid, flush=True)'
    )
    result = runner.run(
        [sys.executable, "-I", "-c", code], read_roots=[], write_root=tmp_path
    )
    assert result.stdout.strip() == "FORK_ATTEMPT"
    assert result.returncode != 0
    assert "PermissionError" in result.stderr
    assert "FORKED" not in result.stdout


def test_readable_source_cannot_be_hardlinked_into_writable_scope(
    runner: SandboxRunner, tmp_path: Path
) -> None:
    visible = tmp_path / "visible"
    visible.mkdir()
    source = visible / "source.txt"
    source.write_text("synthetic-sentinel")
    work = tmp_path / "work"
    work.mkdir()
    code = f"""import os,json
from pathlib import Path
source=Path({str(source)!r})
result={{'positive_read':source.read_text()=='synthetic-sentinel'}}
try:
 os.link(source,Path({str(work / 'alias')!r}))
 result['linked']=True
except OSError as error:
 result['link_errno']=error.errno
print(json.dumps(result))
"""
    result = runner.run([sys.executable, "-I", "-c", code], read_roots=[visible], write_root=work)
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload == {"positive_read": True, "link_errno": 1}
    assert not (work / "alias").exists()
    assert source.read_text() == "synthetic-sentinel"
