"""Supervisor controls use fake children; native profiles are never launched here."""

import importlib.util
import json
import os
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest


def load():
    path = Path(__file__).resolve().parents[1] / "tools/verify_laboratory.py"
    assert path.is_file(), "verification supervisor not implemented"
    spec = importlib.util.spec_from_file_location("verify_laboratory", path)
    tool = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = tool
    spec.loader.exec_module(tool)
    return tool


def closed_writer_streams():
    """Pipe-backed fake child streams with immediate EOF."""
    streams = []
    for _ in range(2):
        read_fd, write_fd = os.pipe()
        os.close(write_fd)
        streams.append(os.fdopen(read_fd, "rb", buffering=0))
    return streams


def setup(tmp_path, monkeypatch, *, cases=2, failures=0, skips=0, errors=0, rc=0):
    t = load()
    root = tmp_path / "checkout"
    (root / "artifacts").mkdir(parents=True)
    monkeypatch.setattr(t, "ROOT", root)
    monkeypatch.setattr(
        t,
        "fingerprint",
        lambda **kw: {"commit": "a" * 40, "tree": "b" * 40, "files": {"source": "c" * 64}},
    )
    monkeypatch.setattr(t, "unchanged", lambda *a, **kw: None)
    monkeypatch.setattr(t, "tracked_clean", lambda **kw: None)
    monkeypatch.setattr(t, "check_installed", lambda *a: {"verified": True})
    monkeypatch.setattr(t, "source_inputs", lambda *a: t.fingerprint())
    monkeypatch.setattr(t, "interpreter", lambda lane: root / lane / "bin/python")
    calls = []

    def child(argv, env, output, timeout_seconds, deadline_utc):
        calls.append((argv, env))
        body = []
        for i in range(cases):
            issue = (
                "<failure/>"
                if i < failures
                else "<skipped/>"
                if i < failures + skips
                else "<error/>"
                if i < failures + skips + errors
                else ""
            )
            body.append(f'<testcase name="case{i}">{issue}</testcase>')
        (output / "junit.xml").write_text(
            f'<testsuites><testsuite tests="{cases}" failures="{failures}" '
            f'skipped="{skips}" errors="{errors}">' + "".join(body) + "</testsuite></testsuites>"
        )
        (output / "stdout.log").write_text("actual child output")
        (output / "stderr.log").write_text("")
        return {
            "returncode": rc,
            "timed_out": False,
            "forced": False,
            "output_limit_exceeded": False,
            "started_at": "start",
            "wait_finished_at": "finish",
            "elapsed_through_wait_seconds": 0.25,
        }

    monkeypatch.setattr(t, "execute_child", child)
    return t, root / "artifacts/run", calls


def test_fixed_profile_success_records_actual_argv_and_hashes(tmp_path, monkeypatch):
    t, out, calls = setup(tmp_path, monkeypatch)
    r = t.run(t.Options(profile="unit"), out)
    assert r["state"] == "PASS"
    assert r["junit"] == {"tests": 2, "failures": 0, "errors": 0, "skips": 0}
    assert calls[0][0][:4] == [r["pytest_argv"][0], "-I", "-c", t._FILE_LIMIT_BOOTSTRAP]
    assert calls[0][0][4] == str(t.MAX_CHILD_FILE_BYTES)
    assert calls[0][0][5:] == r["pytest_argv"]
    assert r["argv"] == calls[0][0]
    assert r["child_file_limit_bytes"] == t.MAX_CHILD_FILE_BYTES
    assert r["pytest_argv"][1:5] == ["-I", "-m", "pytest", "tests"]
    assert "--junitxml=" + str(out / "junit.xml") in calls[0][0]
    assert r["child"]["returncode"] == 0 and r["child"]["elapsed_through_wait_seconds"] == 0.25
    assert set(r["artifact_hashes"]) == {"stdout.log", "stderr.log", "junit.xml"}
    assert json.loads((out / "summary.json").read_text()) == r


@pytest.mark.parametrize(
    "changes", [{"cases": 0}, {"failures": 1}, {"skips": 1}, {"errors": 1}, {"rc": 1}]
)
def test_exit_zero_is_insufficient_for_pass(tmp_path, monkeypatch, changes):
    t, out, _ = setup(tmp_path, monkeypatch, **changes)
    assert t.run(t.Options(), out)["state"] == "FAILED"


def test_changed_source_prevents_pass(tmp_path, monkeypatch):
    t, out, _ = setup(tmp_path, monkeypatch)

    def changed(*a, **kw):
        raise ValueError("source changed")

    monkeypatch.setattr(t, "unchanged", changed)
    r = t.run(t.Options(), out)
    assert r["state"] == "FAILED" and "source changed" in r["error"]


@pytest.mark.parametrize("fault", [OSError("cannot launch"), TimeoutError("expired")])
def test_launch_and_timeout_faults_are_published(tmp_path, monkeypatch, fault):
    t, out, _ = setup(tmp_path, monkeypatch)

    def fail(*a, **kw):
        raise fault

    monkeypatch.setattr(t, "execute_child", fail)
    r = t.run(t.Options(), out)
    assert r["state"] == "FAILED" and str(fault) in r["error"]
    assert (out / "summary.json").is_file()


def test_duplicate_output_never_overwrites(tmp_path, monkeypatch):
    t, out, _ = setup(tmp_path, monkeypatch)
    out.mkdir()
    (out / "sentinel").write_text("keep")
    with pytest.raises(FileExistsError):
        t.run(t.Options(), out)
    assert (out / "sentinel").read_text() == "keep" and not (out / "summary.json").exists()


def test_deadline_prevents_launch(tmp_path, monkeypatch):
    t, out, calls = setup(tmp_path, monkeypatch)
    r = t.run(t.Options(deadline_utc=datetime.now(UTC) - timedelta(seconds=1)), out)
    assert r["state"] == "FAILED" and calls == []


@pytest.mark.parametrize(
    "changes",
    [
        {"profile": "arbitrary"},
        {"lane": "../python"},
        {"timeout_seconds": 0},
        {"timeout_seconds": float("nan")},
        {"timeout_seconds": True},
        {"deadline_utc": datetime(2026, 1, 1)},
    ],
)
def test_invalid_options(changes):
    with pytest.raises(ValueError):
        load().Options(**changes)


def test_output_outside_artifacts_rejected(tmp_path, monkeypatch):
    t, _, _ = setup(tmp_path, monkeypatch)
    with pytest.raises(ValueError):
        t.run(t.Options(), tmp_path / "outside")


def test_publication_failure_cannot_return_success(tmp_path, monkeypatch):
    t, out, _ = setup(tmp_path, monkeypatch)

    def broken(*a):
        raise OSError("publish failed")

    monkeypatch.setattr(t, "publish", broken)
    with pytest.raises(OSError, match="publish failed"):
        t.run(t.Options(), out)


def test_selected_profile_closed_and_environment_excludes_secrets(tmp_path, monkeypatch):
    t, out, calls = setup(tmp_path, monkeypatch)
    monkeypatch.setenv("SUPER_SECRET", "never-export")
    monkeypatch.setenv("PYTEST_ADDOPTS", "--fake-green")
    t.run(t.Options(profile="selected-postgres"), out)
    argv, env = calls[0]
    assert all(name in argv for name in t.PROFILES["selected-postgres"])
    assert "integration/postgres/test_preparation_dispatch.py" in argv
    assert "integration/postgres/test_completion_dispatch.py" in argv
    assert "integration/postgres/test_dispatch_workflow.py" in argv
    assert "integration/postgres/test_dispatch_reconciliation.py" in argv
    assert "integration/postgres/test_ledger.py" in argv
    assert "integration/postgres/test_queue.py" in argv
    assert "integration/postgres/test_local_claim_overlap.py" in argv
    assert "integration/postgres/test_domain_case_binding.py" in argv
    assert t.PROFILE_VERSION == 17
    assert "SUPER_SECRET" not in env and "PYTEST_ADDOPTS" not in env
    assert env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] == "1"


def test_stale_installed_package_stops_before_child(tmp_path, monkeypatch):
    t, out, calls = setup(tmp_path, monkeypatch)

    def stale(*a):
        raise ValueError("installed runtime does not match pinned source")

    monkeypatch.setattr(t, "check_installed", stale)
    r = t.run(t.Options(), out)
    assert r["state"] == "FAILED" and calls == [] and "installed runtime" in r["error"]


@pytest.mark.parametrize("fault", ["stale", "editable", "outside", "extra"])
def test_installed_manifest_rejects_wrong_wheel(tmp_path, monkeypatch, fault):
    t = load()
    monkeypatch.setattr(t, "ROOT", tmp_path)
    source = tmp_path / "src/zero_day"
    source.mkdir(parents=True)
    (source / "__init__.py").write_text("valid")
    python = tmp_path / ".venv/bin/python"
    python.parent.mkdir(parents=True)
    python.write_text("python")
    import hashlib

    def digest(x):
        return hashlib.sha256(x.encode()).hexdigest()

    value = {
        "package": str(tmp_path / ".venv/lib/zero_day"),
        "editable": False,
        "files": {"__init__.py": digest("valid")},
        "executable_sha256": digest("python"),
    }
    if fault == "stale":
        value["files"]["__init__.py"] = digest("stale")
    elif fault == "extra":
        value["files"]["old.py"] = digest("old")
    elif fault == "editable":
        value["editable"] = True
    else:
        value["package"] = str(source)
    with pytest.raises(ValueError):
        t.validate_installed(value, python)


def test_child_deadline_fault_reaps_owned_process(tmp_path, monkeypatch):
    t = load()
    events = []

    class Child:
        pid = 123456
        rc = None

        def __init__(self):
            self.stdout, self.stderr = closed_writer_streams()

        def poll(self):
            return self.rc

        def wait(self, timeout):
            events.append(("wait", timeout))
            self.rc = -2
            return self.rc

    monkeypatch.setattr(t.subprocess, "Popen", lambda *a, **k: Child())
    monkeypatch.setattr(t.os, "killpg", lambda pid, sig: events.append(("signal", pid, sig)))
    checks = [0]

    def clock(*a):
        checks[0] += 1
        if checks[0] > 1:
            raise t.SoakFailure("absolute UTC deadline exceeded")

    monkeypatch.setattr(t, "check_deadline", clock)
    result = t.execute_child(["fixed"], {}, tmp_path, 10, None)
    assert result["timed_out"] and result["child_reaped"]
    assert result["returncode"] == -2 and events[0][1] == 123456


def test_process_group_signal_denial_stays_failed_and_reaps_direct_child(tmp_path, monkeypatch):
    t = load()

    class Child:
        pid = 123458
        rc = None

        def __init__(self):
            self.stdout, self.stderr = closed_writer_streams()

        def poll(self):
            return self.rc

        def send_signal(self, sig):
            self.rc = -int(sig)

        def wait(self, timeout):
            return self.rc

    def denied_signal(*args):
        raise PermissionError("process group signal denied")

    monkeypatch.setattr(t.subprocess, "Popen", lambda *a, **k: Child())
    monkeypatch.setattr(t.os, "killpg", denied_signal)
    checks = [0]

    def clock(*a):
        checks[0] += 1
        if checks[0] > 1:
            raise t.SoakFailure("deadline exceeded")

    monkeypatch.setattr(t, "check_deadline", clock)
    result = t.execute_child(["fixed"], {}, tmp_path, 10, None)
    assert result["timed_out"] and result["child_reaped"]
    assert result["shutdown_signal_denials"] == [
        int(t.signal.SIGINT), int(t.signal.SIGTERM), int(t.signal.SIGKILL)
    ]
    assert "wait_error" in result


def test_actual_launch_exception_recorded(tmp_path, monkeypatch):
    t = load()

    def missing(*a, **kw):
        raise OSError("missing interpreter")

    monkeypatch.setattr(t.subprocess, "Popen", missing)
    r = t.execute_child(["fixed"], {}, tmp_path, 10, None)
    assert r["returncode"] is None and "missing interpreter" in r["launch_error"]
    assert r["elapsed_through_wait_seconds"] >= 0


def test_junit_mismatching_totals_rejected(tmp_path):
    t = load()
    xml = tmp_path / "junit.xml"
    xml.write_text(
        '<testsuite tests="2" failures="0" errors="0" skipped="0"><testcase/></testsuite>'
    )
    with pytest.raises(ValueError, match="totals"):
        t.junit_counts(xml)


def test_oversized_junit_is_never_read_without_a_bound(tmp_path, monkeypatch):
    t = load()
    xml = tmp_path / "junit.xml"
    with xml.open("wb") as stream:
        stream.truncate(t.MAX_JUNIT_BYTES + 1)
    original = Path.read_bytes

    def no_unbounded_junit_read(path):
        if path == xml:
            pytest.fail("unbounded JUnit read attempted")
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", no_unbounded_junit_read)
    with pytest.raises(ValueError, match="bounded artifact"):
        t.junit_counts(xml)


def test_oversized_junit_cannot_be_hashed_after_rejection(tmp_path, monkeypatch):
    t, out, _ = setup(tmp_path, monkeypatch)
    child = t.execute_child
    original = Path.read_bytes

    def no_unbounded_junit_read(path):
        if path == out / "junit.xml":
            pytest.fail("oversized JUnit was read without a bound")
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", no_unbounded_junit_read)

    def oversized_child(*args):
        record = child(*args)
        with (out / "junit.xml").open("wb") as stream:
            stream.truncate(t.MAX_JUNIT_BYTES + 1)
        return record

    monkeypatch.setattr(t, "execute_child", oversized_child)
    receipt = t.run(t.Options(), out)
    assert receipt["state"] == "FAILED"
    assert "junit.xml" not in receipt["artifact_hashes"]
    assert "junit.xml" in receipt["artifact_hash_errors"]
    assert json.loads((out / "summary.json").read_text())["state"] == "FAILED"


def test_junit_growth_during_bounded_read_is_rejected(tmp_path, monkeypatch):
    t = load()
    xml = tmp_path / "junit.xml"
    xml.write_text('<testsuite tests="0" failures="0" errors="0" skipped="0"/>')
    original = Path.lstat

    def grow_before_final_path_check(path, *args, **kwargs):
        if path == xml:
            with xml.open("ab") as stream:
                stream.write(b"growth")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "lstat", grow_before_final_path_check)
    with pytest.raises(ValueError, match="changed during bounded read"):
        t.junit_counts(xml)


def test_changed_junit_between_parse_and_hash_revokes_pass(tmp_path, monkeypatch):
    t, out, _ = setup(tmp_path, monkeypatch)
    original = t._bounded_artifact
    reads = [0]

    def change_after_parse(path, limit):
        if path.name == "junit.xml":
            reads[0] += 1
            if reads[0] == 2:
                path.write_text('<testsuite tests="0" failures="0" errors="0" skipped="0"/>')
        return original(path, limit)

    monkeypatch.setattr(t, "_bounded_artifact", change_after_parse)
    receipt = t.run(t.Options(), out)
    assert reads[0] == 2
    assert receipt["state"] == "FAILED"
    assert "junit.xml" in receipt["artifact_hash_errors"]


@pytest.mark.parametrize("stage", ["directory-fsync", "directory-close"])
def test_late_publication_fault_removes_pass_summary(tmp_path, monkeypatch, stage):
    t = load()
    calls = [0]
    fsync, close = t.os.fsync, t.os.close
    if stage == "directory-fsync":

        def bad_fsync(fd):
            calls[0] += 1
            if calls[0] == 2:
                raise OSError("late directory fsync failure")
            fsync(fd)

        monkeypatch.setattr(t.os, "fsync", bad_fsync)
    else:

        def bad_close(fd):
            close(fd)
            raise OSError("late directory close failure")

        monkeypatch.setattr(t.os, "close", bad_close)
    with pytest.raises(OSError, match="late"):
        t.publish(tmp_path, {"state": "PASS"})
    assert not (tmp_path / "summary.json").exists()


def test_child_wait_error_is_failed_and_cleaned_up(tmp_path, monkeypatch):
    t = load()

    class Child:
        pid = 123457
        rc = None
        calls = 0

        def __init__(self):
            self.stdout, self.stderr = closed_writer_streams()

        def poll(self):
            return self.rc

        def wait(self, timeout):
            self.calls += 1
            if self.calls == 1:
                raise OSError("wait fault")
            self.rc = -2

    monkeypatch.setattr(t.subprocess, "Popen", lambda *a, **kw: Child())
    monkeypatch.setattr(t.os, "killpg", lambda *a: None)
    r = t.execute_child(["fixed"], {}, tmp_path, 10, None)
    assert "wait fault" in r["wait_error"] and r["child_reaped"]


def test_child_output_exact_aggregate_limit_can_complete(tmp_path, monkeypatch):
    t = load()
    monkeypatch.setattr(t, "MAX_CHILD_OUTPUT_BYTES", 1024)
    code = "import os; os.write(1, b'a' * 512); os.write(2, b'b' * 512)"
    receipt = t.execute_child([sys.executable, "-I", "-c", code], {}, tmp_path, 5, None)
    assert receipt["returncode"] == 0 and receipt["child_reaped"]
    assert receipt["output_limit_bytes"] == receipt["output_captured_bytes"] == 1024
    assert receipt["output_limit_exceeded"] is False
    assert (tmp_path / "stdout.log").read_bytes() == b"a" * 512
    assert (tmp_path / "stderr.log").read_bytes() == b"b" * 512


def test_child_regular_file_limit_is_inherited_and_reaped(tmp_path):
    t = load()
    target = tmp_path / "bounded.bin"
    code = (
        "import os,sys\n"
        "fd=os.open(sys.argv[1],os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)\n"
        "os.write(fd,b'x'*4096)\n"
        "os.write(fd,b'x')\n"
    )
    test_argv = [sys.executable, "-I", "-c", code, str(target)]
    argv = t.bounded_child_command(test_argv, file_limit_bytes=4096)
    receipt = t.execute_child(argv, {}, tmp_path, 5, None)
    assert receipt["returncode"] not in (None, 0) and receipt["child_reaped"]
    assert target.is_file() and target.stat().st_size == 4096
    assert receipt["output_limit_exceeded"] is False


@pytest.mark.parametrize("limit", [0, -1, True, 64 * 1024 * 1024 + 1])
def test_child_file_limit_rejects_invalid_values(limit):
    t = load()
    with pytest.raises(ValueError, match="fixed positive child file limit"):
        t.bounded_child_command([sys.executable], file_limit_bytes=limit)


def test_child_flood_is_bounded_and_reaped(tmp_path, monkeypatch):
    t = load()
    monkeypatch.setattr(t, "MAX_CHILD_OUTPUT_BYTES", 4096)
    code = (
        "import os,time\n"
        "while True:\n"
        " os.write(1, b'a' * 1024)\n"
        " os.write(2, b'b' * 1024)\n"
        " time.sleep(0.001)\n"
    )
    receipt = t.execute_child([sys.executable, "-I", "-c", code], {}, tmp_path, 5, None)
    stdout = (tmp_path / "stdout.log").stat().st_size
    stderr = (tmp_path / "stderr.log").stat().st_size
    assert receipt["output_limit_exceeded"] is True
    assert "output byte limit exceeded" in receipt["wait_error"]
    assert receipt["output_captured_bytes"] == stdout + stderr == 4096
    assert receipt["child_reaped"] and receipt["returncode"] is not None
    assert receipt["shutdown_actions"]
    assert receipt["elapsed_through_wait_seconds"] < 5


def test_one_byte_over_limit_fails_even_after_child_exit_zero(tmp_path, monkeypatch):
    t = load()
    monkeypatch.setattr(t, "MAX_CHILD_OUTPUT_BYTES", 1024)
    code = "import os; os.write(1, b'x' * 1025)"
    receipt = t.execute_child([sys.executable, "-I", "-c", code], {}, tmp_path, 5, None)
    assert receipt["output_limit_exceeded"] is True
    assert receipt["output_captured_bytes"] == 1024
    assert (tmp_path / "stdout.log").stat().st_size == 1024
    assert receipt["child_reaped"]


def test_descendant_held_pipe_is_bounded_by_deadline(tmp_path):
    t = load()
    code = (
        "import subprocess,sys\n"
        "subprocess.Popen([sys.executable, '-I', '-c', 'import time; time.sleep(5)'], "
        "stdout=sys.stdout, stderr=sys.stderr)\n"
    )
    receipt = t.execute_child([sys.executable, "-I", "-c", code], {}, tmp_path, 0.3, None)
    assert receipt["timed_out"] and receipt["child_reaped"]
    assert receipt["shutdown_actions"]
    assert receipt["elapsed_through_wait_seconds"] < 5


def test_child_pipe_read_error_fails_and_reaps(tmp_path, monkeypatch):
    t = load()
    original = t.os.read
    popen = t.subprocess.Popen
    launched = [False]

    def launch(*args, **kwargs):
        child = popen(*args, **kwargs)
        launched[0] = True
        return child

    def failed_read(fd, count):
        if launched[0]:
            raise OSError("injected pipe read failure")
        return original(fd, count)

    monkeypatch.setattr(t.subprocess, "Popen", launch)
    monkeypatch.setattr(t.os, "read", failed_read)
    code = "import os,time; os.write(1,b'x'); time.sleep(10)"
    receipt = t.execute_child([sys.executable, "-I", "-c", code], {}, tmp_path, 5, None)
    monkeypatch.setattr(t.os, "read", original)
    assert "injected pipe read failure" in receipt["wait_error"]
    assert receipt["child_reaped"] and receipt["shutdown_actions"]


def test_reported_output_overflow_vetoes_green_junit(tmp_path, monkeypatch):
    t, out, _ = setup(tmp_path, monkeypatch)
    original = t.execute_child

    def falsely_green(*args):
        receipt = original(*args)
        receipt["output_limit_exceeded"] = True
        receipt["returncode"] = 0
        return receipt

    monkeypatch.setattr(t, "execute_child", falsely_green)
    receipt = t.run(t.Options(), out)
    assert receipt["state"] == "FAILED"
    assert receipt["child"]["output_limit_exceeded"] is True


def test_junit_utf16_entities_rejected(tmp_path):
    t = load()
    path = tmp_path / "junit.xml"
    path.write_bytes('<!DOCTYPE a [<!ENTITY x "boom">]><testsuite/>'.encode("utf-16"))
    with pytest.raises(ValueError):
        t.junit_counts(path)


def test_explicit_sdk_path_is_passed_and_recorded(tmp_path, monkeypatch):
    t, out, calls = setup(tmp_path, monkeypatch)
    sdk = tmp_path / "MacOSX.sdk"
    sdk.mkdir()
    receipt = t.run(t.Options(sdk=sdk), out)
    assert receipt["sdk_option"] == str(sdk)
    assert calls[0][1]["GENESIS_TEST_SDK"] == str(sdk)


def test_sdk_alias_is_rejected(tmp_path):
    t = load()
    sdk = tmp_path / "real-sdk"
    sdk.mkdir()
    alias = tmp_path / "alias-sdk"
    alias.symlink_to(sdk, target_is_directory=True)
    with pytest.raises(ValueError, match="SDK"):
        t.Options(sdk=alias)


def test_virtual_environment_alias_is_rejected(tmp_path, monkeypatch):
    t = load()
    monkeypatch.setattr(t, "ROOT", tmp_path)
    real = tmp_path / "elsewhere"
    real.mkdir()
    (tmp_path / ".venv").symlink_to(real, target_is_directory=True)
    with pytest.raises(ValueError, match="regular virtual"):
        t.interpreter(".venv")


@pytest.mark.parametrize("stream", (1, 2))
def test_installed_probe_caps_each_output_stream_during_read(monkeypatch, stream):
    t = load()
    monkeypatch.setattr(
        t, "INSTALLED_PROBE",
        f"import os; os.write({stream}, b'x' * {t.MAX_INSTALLED_PROBE_BYTES + 1})",
    )
    with pytest.raises(ValueError, match="capacity exceeded"):
        t.check_installed(Path(sys.executable), dict(os.environ), time.monotonic() + 3)


def test_installed_probe_caps_combined_output(monkeypatch):
    t = load()
    monkeypatch.setattr(
        t,
        "INSTALLED_PROBE",
        "import os; os.write(1, b'x' * 70000); os.write(2, b'y' * 70000)",
    )
    with pytest.raises(ValueError, match="capacity exceeded"):
        t.check_installed(Path(sys.executable), dict(os.environ), time.monotonic() + 3)


def test_installed_probe_accepts_bounded_json_and_checks_identity(monkeypatch):
    t = load()
    monkeypatch.setattr(t, "INSTALLED_PROBE", "print('{\"ok\":true}')")
    seen = []
    monkeypatch.setattr(t, "validate_installed", lambda value, python: seen.append((value, python)))
    python = Path(sys.executable)
    result = t.check_installed(python, dict(os.environ), time.monotonic() + 3)
    assert result == {"ok": True} and seen == [(result, python)]


def test_installed_probe_times_out_when_descendant_holds_pipes(monkeypatch):
    t = load()
    monkeypatch.setattr(
        t, "INSTALLED_PROBE",
        "import subprocess,sys; "
        "subprocess.Popen([sys.executable,'-c','import time;time.sleep(5)']); "
        "print('{}')",
    )
    started = time.monotonic()
    with pytest.raises(TimeoutError, match="deadline expired"):
        t.check_installed(Path(sys.executable), dict(os.environ), started + 0.5)
    assert time.monotonic() - started < 2


def test_valid_installed_manifest_matches_selected_regular_environment(tmp_path, monkeypatch):
    t = load()
    monkeypatch.setattr(t, "ROOT", tmp_path)
    source = tmp_path / "src/zero_day"
    source.mkdir(parents=True)
    (source / "__init__.py").write_text("valid")
    package = tmp_path / ".venv/lib/zero_day"
    package.mkdir(parents=True)
    python = tmp_path / ".venv/bin/python"
    python.parent.mkdir()
    python.write_text("python")
    import hashlib

    t.validate_installed(
        {
            "package": str(package),
            "editable": False,
            "files": {"__init__.py": hashlib.sha256(b"valid").hexdigest()},
            "executable_sha256": hashlib.sha256(b"python").hexdigest(),
        },
        python,
    )


def test_real_ignored_conftest_cannot_replace_collection(tmp_path, monkeypatch):
    import os
    import subprocess
    import time

    t = load()
    root = tmp_path / "repository"
    root.mkdir()
    env = {"PATH": os.defpath, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}

    def git(*args):
        return subprocess.check_output(  # noqa: S603 -- fixed isolated temporary Git controls
            ["/usr/bin/git", "-c", "core.hooksPath=/dev/null", *args],
            cwd=root,
            env=env,
            stderr=subprocess.DEVNULL,
        )

    git("init")
    (root / ".gitignore").write_text("artifacts/\n")
    (root / "tests").mkdir()
    (root / "integration").mkdir()
    (root / "tests/test_regular.py").write_text("def test_regular():\n    assert True\n")
    git("add", ".gitignore", "tests/test_regular.py")
    git("-c", "user.name=Control", "-c", "user.email=control@invalid", "commit", "-m", "fixture")
    commit = git("rev-parse", "HEAD").decode().strip()
    ignored = root / "tests/artifacts"
    ignored.mkdir()
    (ignored / "conftest.py").write_text(
        "def pytest_collection_modifyitems(items):\n    items.clear()\n"
    )
    assert git("status", "--porcelain") == b""
    monkeypatch.setattr(t, "ROOT", root)
    monkeypatch.setattr(t, "fingerprint", lambda **kw: {"commit": commit, "files": {}})

    def forbidden(*args):
        pytest.fail("ignored collection code must be rejected before interpreter/pytest launch")

    monkeypatch.setattr(t, "interpreter", forbidden)
    result = t.run(t.Options(), root / "artifacts/control")
    assert result["state"] == "FAILED" and "inventory" in result["error"]
    assert (root / "artifacts/control/summary.json").exists()
    # Removing only the injected ignored file returns the exact committed inventory.
    (ignored / "conftest.py").unlink()
    assert "tests/test_regular.py" in t.source_inputs(time.monotonic() + 10)["files"]


def test_publication_collision_preserves_preexisting_summary(tmp_path):
    t = load()
    final = tmp_path / "summary.json"
    final.write_bytes(b"child-owned evidence, never overwrite")
    with pytest.raises(FileExistsError):
        t.publish(tmp_path, {"state": "PASS"})
    assert final.read_bytes() == b"child-owned evidence, never overwrite"


def test_publication_success_and_staging_collision_preserve_ownership(tmp_path):
    t = load()
    t.publish(tmp_path, {"state": "FAILED"})
    assert json.loads((tmp_path / "summary.json").read_text()) == {"state": "FAILED"}
    other = tmp_path / "other"
    other.mkdir()
    (other / "summary.pending").write_bytes(b"preexisting staging")
    with pytest.raises(FileExistsError):
        t.publish(other, {"state": "PASS"})
    assert (other / "summary.pending").read_bytes() == b"preexisting staging"
