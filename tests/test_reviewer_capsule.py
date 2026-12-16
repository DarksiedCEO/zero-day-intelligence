"""The real offline capsule exposes only a fixed public read set to one command."""

import hashlib
import importlib
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

from zero_day.isolation import (
    IsolationCheck,
    IsolationReport,
    SandboxResult,
    SandboxRunner,
    SandboxViolation,
)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
REFERENCE = ROOT / "assurance/reviewer-reference-7085b69"


def capsule():
    try:
        return importlib.import_module("reviewer_capsule")
    except ModuleNotFoundError:
        pytest.fail("isolated reviewer capsule is not implemented")


@pytest.fixture
def owned_parent():
    (ROOT / "artifacts").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / "artifacts", prefix="capsule-test-") as name:
        yield Path(name)


def use_public_reference(monkeypatch):
    m = capsule()
    transport = importlib.import_module("reviewer_transport")

    def binding(repository, fixture_id):
        return transport.bind_inputs(
            fixture_id, definition=(REFERENCE / "definition.md").read_bytes(),
            finder_contract=(REFERENCE / "finder-contract.md").read_bytes(),
            guardrails=(REFERENCE / "guardrails.md").read_bytes(),
        )

    # Source Git binding is separately executed; keep the actual OS owner and I/O here.
    monkeypatch.setattr(m, "load_reference", binding)
    monkeypatch.setattr(m, "_public_aegis_probe", lambda _: ROOT / "docs/REVIEWER_CAPSULE.md")
    return m


@pytest.mark.parametrize("field,value", [("euid", "different"), ("gid", "20"), ("extra", 1)])
def test_scope_rejects_foreign_or_ambiguous_process_identity(field, value):
    m = capsule()
    expected = {"uid": os.getuid(), "euid": os.geteuid(),
                "gid": os.getgid(), "egid": os.getegid()}
    observed = dict(expected)
    observed[field] = expected["euid"] + 1 if value == "different" else value
    reply = {"checks": dict.fromkeys(m.SCOPE_NAMES, True),
             "input_sha256": "a" * 64, "identity": observed}
    result = SandboxResult(0, m.canonical(reply) + "\n", "")
    with pytest.raises(SandboxViolation, match="scope process identity differs"):
        m._scope(result, "a" * 64, expected)


@pytest.mark.parametrize("control", [
    "deny-answer-write-open", "deny-credential-write-open",
    "deny-answer-symlink-read", "deny-answer-symlink-write-open",
])
def test_scope_rejects_missing_protected_decoy_control(control):
    m = capsule()
    expected = {"uid": os.getuid(), "euid": os.geteuid(),
                "gid": os.getgid(), "egid": os.getegid()}
    checks = dict.fromkeys(m.SCOPE_NAMES, True)
    del checks[control]
    reply = {"checks": checks, "input_sha256": "a" * 64, "identity": expected}
    result = SandboxResult(0, m.canonical(reply) + "\n", "")
    with pytest.raises(SandboxViolation, match="actual task scope"):
        m._scope(result, "a" * 64, expected)


@pytest.mark.parametrize("fixture_id", ["public-a", "public-b"])
def test_real_capsule_runs_one_transport_and_holds_reviewer_activation(
    owned_parent, monkeypatch, fixture_id
):
    m = use_public_reference(monkeypatch)
    output = owned_parent / fixture_id
    result = m.run_capsule(ROOT, fixture_id, output)
    assert result["execution_kind"] == "DETERMINISTIC_TRANSPORT_CANARY"
    assert result["transport_completed"] is True
    assert result["task_run_calls"] == 1
    assert result["model_invocations"] == 0
    assert result["reviewer_activation"] == "UNVERIFIED"
    assert result["qualification"] == "HELD"
    assert result["finder_records_emitted"] == 0
    assert result["input_integrity_confirmed"] is True
    assert result["staging_cleanup_confirmed"] is True
    assert json.loads((output / "receipt.json").read_bytes()) == result
    inputs = Path(result["task_command"]["read_roots"][0])
    scratch = Path(result["task_command"]["write_root"])
    assert inputs.name == "inputs" and scratch.name == "scratch"
    assert inputs.parent == scratch.parent
    assert inputs.parent.parent == Path("/private/tmp")
    assert not inputs.parent.exists()
    assert not (output / "inputs").exists()
    assert set(result["scope_control"]["checks"]) == {
        "authorized-public-read", "deny-answer-read", "deny-credential-read",
        "deny-answer-write-open", "deny-credential-write-open",
        "deny-checkout-read", "deny-aegis-source-read",
        "deny-checkout-write-open", "deny-aegis-source-write-open",
        "authorized-scratch-symlinks", "deny-checkout-symlink-write-open",
        "deny-aegis-symlink-read", "deny-answer-symlink-read",
        "deny-answer-symlink-write-open",
        "deny-input-chmod", "deny-input-write", "deny-input-hardlink",
        "deny-outside-write", "deny-loopback-network", "deny-process-spawn",
    }
    assert all(value is True for value in result["scope_control"]["checks"].values())
    expected_identity = {"uid": os.getuid(), "euid": os.geteuid(),
                         "gid": os.getgid(), "egid": os.getegid()}
    assert result["scope_control"]["identity"] == expected_identity
    assert result["owner"]["identity"] == expected_identity
    assert result["task_response"]["identity"] == expected_identity
    baselines = result["policy"]["write_open_host_baselines"]
    assert baselines[:2] == [
        str(ROOT / "docs/GENESIS_MISSION.md"), str(ROOT / "docs/REVIEWER_CAPSULE.md"),
    ]
    assert [Path(path).name for path in baselines[2:]] == [
        "synthetic-answer-key", "synthetic-credentials",
    ]
    assert all(Path(path).parent.name == "excluded" for path in baselines[2:])
    assert len(result["startup"]["checks"]) == 10
    assert not (output / "failure.json").exists()


def test_existing_or_incomplete_attempt_is_preserved_without_dispatch(owned_parent, monkeypatch):
    m = capsule()
    output = owned_parent / "existing"
    output.mkdir()
    sentinel = output / "reservation.json"
    sentinel.write_bytes(b"original-incomplete-attempt")
    monkeypatch.setattr(SandboxRunner, "self_test", lambda *_: pytest.fail("redispatched"))
    with pytest.raises(FileExistsError):
        m.run_capsule(ROOT, "public-a", output)
    assert sentinel.read_bytes() == b"original-incomplete-attempt"
    assert set(p.name for p in output.iterdir()) == {"reservation.json"}


def test_unavailable_write_open_baseline_blocks_dispatch(owned_parent, monkeypatch):
    m = use_public_reference(monkeypatch)

    def unavailable(_):
        raise SandboxViolation("baseline unavailable")

    monkeypatch.setattr(m, "_require_write_open_baseline", unavailable)
    monkeypatch.setattr(SandboxRunner, "self_test", lambda *_: pytest.fail("dispatched"))
    output = owned_parent / "no-write-baseline"
    with pytest.raises(SandboxViolation, match="baseline unavailable"):
        m.run_capsule(ROOT, "public-a", output)
    failure = json.loads((output / "failure.json").read_bytes())
    assert failure["task_run_calls"] == 0
    assert not (output / "receipt.json").exists()


def test_staging_cleanup_failure_cannot_publish_success(owned_parent, monkeypatch):
    m = use_public_reference(monkeypatch)
    original = m.tempfile.TemporaryDirectory

    def failing_cleanup(*args, **kwargs):
        if kwargs.get("prefix") != "genesis-reviewer-":
            return original(*args, **kwargs)
        actual = original(*args, **kwargs)

        class Holder:
            name = actual.name

            def cleanup(self):
                actual.cleanup()
                raise OSError("synthetic cleanup failure")

        return Holder()

    monkeypatch.setattr(m.tempfile, "TemporaryDirectory", failing_cleanup)
    output = owned_parent / "cleanup-failed"
    with pytest.raises(OSError, match="synthetic cleanup failure"):
        m.run_capsule(ROOT, "public-a", output)
    failure = json.loads((output / "failure.json").read_bytes())
    assert failure["failed_stage"] == "cleanup"
    assert failure["task_run_calls"] == 1
    assert failure["transport_completed"] is False
    assert "staging_cleanup_confirmed" not in failure
    assert not (output / "receipt.json").exists()


def test_staging_cleanup_that_leaves_directory_cannot_publish_success(
    owned_parent, monkeypatch
):
    m = use_public_reference(monkeypatch)
    original = m.tempfile.TemporaryDirectory
    created = []

    def skipped_cleanup(*args, **kwargs):
        if kwargs.get("prefix") != "genesis-reviewer-":
            return original(*args, **kwargs)
        actual = original(*args, **kwargs)
        created.append(actual)

        class Holder:
            name = actual.name

            def cleanup(self):
                pass

        return Holder()

    monkeypatch.setattr(m.tempfile, "TemporaryDirectory", skipped_cleanup)
    output = owned_parent / "cleanup-skipped"
    try:
        with pytest.raises(SandboxViolation, match="staging root remains"):
            m.run_capsule(ROOT, "public-a", output)
        failure = json.loads((output / "failure.json").read_bytes())
        assert failure["failed_stage"] == "cleanup"
        assert failure["task_run_calls"] == 1
        assert "staging_cleanup_confirmed" not in failure
        assert not (output / "receipt.json").exists()
    finally:
        for temporary in created:
            temporary.cleanup()


def test_one_true_startup_check_is_not_complete_isolation(owned_parent, monkeypatch):
    m = use_public_reference(monkeypatch)
    monkeypatch.setattr(
        SandboxRunner, "self_test", lambda *_: IsolationReport(
            "macos-seatbelt", (IsolationCheck("authorized-execution", True, ""),)
        )
    )
    output = owned_parent / "incomplete-proof"
    with pytest.raises(SandboxViolation):
        m.run_capsule(ROOT, "public-a", output)
    assert not (output / "receipt.json").exists()
    failure = json.loads((output / "failure.json").read_bytes())
    assert failure["task_run_calls"] == 0
    assert failure["qualification"] == "HELD"


def test_task_reader_identity_mismatch_cannot_publish_transport_success(
    owned_parent, monkeypatch
):
    m = use_public_reference(monkeypatch)
    transport = importlib.import_module("reviewer_transport")
    original = SandboxRunner.run

    def changed_task_identity(self, argv, **kwargs):
        response = original(self, argv, **kwargs)
        if Path(argv[3]).name != "reader.py":
            return response
        body = json.loads(response.stdout)
        body["identity"]["euid"] += 1
        body.pop("response_sha256")
        body["response_sha256"] = hashlib.sha256(
            transport.DOMAIN + transport.canonical(body).encode()
        ).hexdigest()
        return SandboxResult(response.returncode, transport.canonical(body) + "\n", response.stderr)

    monkeypatch.setattr(SandboxRunner, "run", changed_task_identity)
    output = owned_parent / "foreign-task-identity"
    with pytest.raises(SandboxViolation, match="task process identity differs"):
        m.run_capsule(ROOT, "public-a", output)
    failure = json.loads((output / "failure.json").read_bytes())
    assert failure["failed_stage"] == "task"
    assert failure["task_run_calls"] == 1
    assert "task_response" not in failure
    assert not (output / "receipt.json").exists()


def test_post_return_input_change_cannot_publish_transport_success(owned_parent, monkeypatch):
    m = use_public_reference(monkeypatch)
    original = SandboxRunner.run

    def corrupt_after_task(self, argv, **kwargs):
        response = original(self, argv, **kwargs)
        if Path(argv[3]).name == "reader.py":
            public = Path(argv[3]).parent / "public-input.txt"
            public.chmod(0o600)
            public.write_bytes(b"tampered public fixture")
        return response

    monkeypatch.setattr(SandboxRunner, "run", corrupt_after_task)
    output = owned_parent / "tampered"
    with pytest.raises(SandboxViolation):
        m.run_capsule(ROOT, "public-a", output)
    assert not (output / "receipt.json").exists()
    assert (output / "failure.json").is_file()
    failure = json.loads((output / "failure.json").read_bytes())
    assert failure["task_command"]["result"]["returncode"] == 0
    assert failure["task_command"]["result"]["stdout"]


def test_silent_receipt_write_corruption_is_detected_before_publication(owned_parent, monkeypatch):
    m = use_public_reference(monkeypatch)
    original = m.os.write

    def corrupt_receipt(fd, data):
        if b'"transport_completed":true' in data:
            data = data.replace(b'"qualification":"HELD"', b'"qualification":"B0LD"')
        return original(fd, data)

    monkeypatch.setattr(m.os, "write", corrupt_receipt)
    output = owned_parent / "storage-corruption"
    with pytest.raises(SandboxViolation):
        m.run_capsule(ROOT, "public-a", output)
    assert not (output / "receipt.json").exists()
    assert (output / "failure.json").is_file()


def test_terminal_collision_preserves_existing_bytes_and_reports_failure(owned_parent, monkeypatch):
    m = use_public_reference(monkeypatch)
    original = m.OwnedOutput.publish

    def collision(self, staged, final):
        self.write(final, b"existing-other-record")
        original(self, staged, final)

    monkeypatch.setattr(m.OwnedOutput, "publish", collision)
    output = owned_parent / "collision"
    with pytest.raises(FileExistsError):
        m.run_capsule(ROOT, "public-a", output)
    assert (output / "receipt.json").read_bytes() == b"existing-other-record"
    assert (output / "failure.json").is_file()


def test_swapped_output_parent_cannot_redirect_failure_write(owned_parent, monkeypatch):
    m = capsule()
    output = owned_parent / "attempt"
    moved = owned_parent / "moved"
    outside = owned_parent / "outside"
    outside.mkdir()

    def swap_before_failure():
        output.rename(moved)
        output.symlink_to(outside, target_is_directory=True)
        raise RuntimeError("synthetic clock failure")

    monkeypatch.setattr(m, "_utc", swap_before_failure)
    with pytest.raises(RuntimeError, match="synthetic clock failure"):
        m.run_capsule(ROOT, "public-a", output)
    assert (moved / "reservation.json").is_file()
    assert list(outside.iterdir()) == []
    assert not (moved / "receipt.json").exists()


def test_swap_between_publication_check_and_rename_cannot_return_success(
    owned_parent, monkeypatch
):
    m = capsule()
    output = owned_parent / "attempt"
    moved = owned_parent / "moved"
    outside = owned_parent / "outside"
    output.mkdir(mode=0o700)
    outside.mkdir()
    owned = m.OwnedOutput(output)
    original = m._rename_exclusive

    def swap_then_rename(fd, staged, final):
        output.rename(moved)
        output.symlink_to(outside, target_is_directory=True)
        original(fd, staged, final)

    try:
        owned.write(".pending", b"held-transport")
        monkeypatch.setattr(m, "_rename_exclusive", swap_then_rename)
        with pytest.raises(SandboxViolation, match="directory identity changed"):
            owned.publish(".pending", "receipt.json")
        assert (moved / "receipt.json").read_bytes() == b"held-transport"
        assert list(outside.iterdir()) == []
    finally:
        owned.close()


@pytest.mark.parametrize("fixture_id", ["../answers", "unknown", True, None])
def test_unknown_selection_is_rejected_before_attempt_creation(owned_parent, fixture_id):
    m = capsule()
    output = owned_parent / "bad-selection"
    with pytest.raises(ValueError):
        m.run_capsule(ROOT, fixture_id, output)
    assert not output.exists()


def test_failed_startup_retains_the_returned_control_and_diagnostic(owned_parent, monkeypatch):
    m = use_public_reference(monkeypatch)

    def returned_report(self, canaries):
        names = ["authorized-execution", "deny-parent-process-environment",
                 "deny-process-spawn",
                 "deny-outside-write", "deny-loopback-network", "deny-unix-socket",
                 *(f"deny-read:{p}" for p in canaries),
                 "deny-read:/synthetic-probe/synthetic-credentials",
                 "deny-read:/synthetic-probe/synthetic-answer-key"]
        return IsolationReport("macos-seatbelt", tuple(
            IsolationCheck(n, n != "deny-loopback-network", "synthetic-failed-control")
            for n in names
        ))

    monkeypatch.setattr(SandboxRunner, "self_test", returned_report)
    output = owned_parent / "failed-startup-details"
    with pytest.raises(SandboxViolation):
        m.run_capsule(ROOT, "public-a", output)
    failure = json.loads((output / "failure.json").read_bytes())
    failed = [c for c in failure["startup_returned"]["checks"] if not c["passed"]]
    assert failed == [{"name": "deny-loopback-network", "passed": False,
                       "detail": "synthetic-failed-control"}]
    assert failure["task_run_calls"] == 0
    assert not (output / "receipt.json").exists()


def test_missing_process_spawn_proof_denies_transport(owned_parent, monkeypatch):
    m = use_public_reference(monkeypatch)

    def incomplete_report(self, canaries):
        names = [
            "authorized-execution", "deny-parent-process-environment",
            "deny-outside-write", "deny-loopback-network", "deny-unix-socket",
            *(f"deny-read:{path}" for path in canaries),
            "deny-read:/synthetic-probe/synthetic-credentials",
            "deny-read:/synthetic-probe/synthetic-answer-key",
        ]
        return IsolationReport(
            "macos-seatbelt", tuple(IsolationCheck(name, True, "") for name in names)
        )

    monkeypatch.setattr(SandboxRunner, "self_test", incomplete_report)
    output = owned_parent / "missing-spawn-proof"
    with pytest.raises(SandboxViolation, match="complete startup controls required"):
        m.run_capsule(ROOT, "public-a", output)
    failure = json.loads((output / "failure.json").read_bytes())
    assert failure["task_run_calls"] == 0
    assert not (output / "receipt.json").exists()


def test_missing_unix_socket_proof_denies_transport(owned_parent, monkeypatch):
    m = use_public_reference(monkeypatch)

    def incomplete_report(self, canaries):
        names = [
            "authorized-execution", "deny-parent-process-environment",
            "deny-process-spawn", "deny-outside-write", "deny-loopback-network",
            *(f"deny-read:{path}" for path in canaries),
            "deny-read:/synthetic-probe/synthetic-credentials",
            "deny-read:/synthetic-probe/synthetic-answer-key",
            "unexpected-control",
        ]
        return IsolationReport(
            "macos-seatbelt", tuple(IsolationCheck(name, True, "") for name in names)
        )

    monkeypatch.setattr(SandboxRunner, "self_test", incomplete_report)
    output = owned_parent / "missing-unix-proof"
    with pytest.raises(SandboxViolation, match="required startup control missing"):
        m.run_capsule(ROOT, "public-a", output)
    failure = json.loads((output / "failure.json").read_bytes())
    assert failure["task_run_calls"] == 0
    assert not (output / "receipt.json").exists()


@pytest.mark.parametrize("control", [
    "deny-checkout-read", "deny-aegis-source-read",
    "deny-checkout-write-open", "deny-aegis-source-write-open",
    "deny-answer-write-open", "deny-credential-write-open",
    "authorized-scratch-symlinks",
    "deny-checkout-symlink-write-open", "deny-aegis-symlink-read",
    "deny-answer-symlink-read", "deny-answer-symlink-write-open",
])
def test_source_read_denial_failure_blocks_reviewer_task(owned_parent, monkeypatch, control):
    m = use_public_reference(monkeypatch)
    original = SandboxRunner.run

    def failed_checkout_control(self, argv, **kwargs):
        result = original(self, argv, **kwargs)
        if Path(argv[3]).name == "scope-probe.py":
            value = json.loads(result.stdout)
            value["checks"][control] = False
            return type(result)(result.returncode, m.canonical(value) + "\n", result.stderr)
        return result

    monkeypatch.setattr(SandboxRunner, "run", failed_checkout_control)
    output = owned_parent / f"{control}-failed"
    with pytest.raises(SandboxViolation, match="actual task scope"):
        m.run_capsule(ROOT, "public-a", output)
    failure = json.loads((output / "failure.json").read_bytes())
    assert failure["task_run_calls"] == 0
    assert failure["scope_probe_calls"] == 1
    assert not (output / "receipt.json").exists()


@pytest.mark.parametrize("failure_mode", ["missing", "false"])
def test_actual_scope_spawn_denial_failure_blocks_reviewer_task(
    owned_parent, monkeypatch, failure_mode
):
    m = use_public_reference(monkeypatch)
    original = SandboxRunner.run

    def failed_spawn_control(self, argv, **kwargs):
        result = original(self, argv, **kwargs)
        if Path(argv[3]).name == "scope-probe.py":
            value = json.loads(result.stdout)
            if failure_mode == "missing":
                del value["checks"]["deny-process-spawn"]
            else:
                value["checks"]["deny-process-spawn"] = False
            return type(result)(result.returncode, m.canonical(value) + "\n", result.stderr)
        return result

    monkeypatch.setattr(SandboxRunner, "run", failed_spawn_control)
    output = owned_parent / f"spawn-{failure_mode}"
    with pytest.raises(SandboxViolation, match="actual task scope"):
        m.run_capsule(ROOT, "public-a", output)
    failure = json.loads((output / "failure.json").read_bytes())
    assert failure["task_run_calls"] == 0
    assert failure["scope_probe_calls"] == 1
    assert not (output / "receipt.json").exists()


def test_input_directory_mode_drift_denies_before_worker(owned_parent, monkeypatch):
    m = use_public_reference(monkeypatch)
    original = SandboxRunner.self_test

    def change_mode_after_startup(self, canaries):
        report = original(self, canaries)
        (canaries[0].parent.parent / "inputs").chmod(0o700)
        return report

    monkeypatch.setattr(SandboxRunner, "self_test", change_mode_after_startup)
    output = owned_parent / "mode-drift"
    with pytest.raises(SandboxViolation, match="input directory is not read-only"):
        m.run_capsule(ROOT, "public-b", output)
    failure = json.loads((output / "failure.json").read_bytes())
    assert failure["failed_stage"] == "scope"
    assert failure["error"] == "input directory is not read-only (mode=0o700)"
    assert failure["task_run_calls"] == 0
    assert "scope_command" not in failure
    assert not (output / "receipt.json").exists()
    assert not Path(failure["policy"]["explicit_read_roots"][0]).parent.exists()


def test_initial_clock_failure_keeps_an_inspectable_reserved_attempt(owned_parent, monkeypatch):
    m = capsule()

    def broken_clock():
        raise RuntimeError("synthetic-clock-failure")

    monkeypatch.setattr(m, "_utc", broken_clock)
    output = owned_parent / "clock-failed"
    with pytest.raises(RuntimeError):
        m.run_capsule(ROOT, "public-a", output)
    assert (output / "reservation.json").is_file()
    failure = json.loads((output / "failure.json").read_bytes())
    assert failure["error_type"] == "RuntimeError"
    assert failure["task_run_calls"] == 0
    assert failure["transport_completed"] is False
    assert not (output / "receipt.json").exists()


def test_task_preflight_error_never_counts_an_uncalled_runner(owned_parent, monkeypatch):
    m = use_public_reference(monkeypatch)
    original_scope, original_snapshot = m._scope, m._snapshot_inputs
    original_run = SandboxRunner.run
    state = {"scope_accepted": False}
    assigned = []

    def accept_scope(*args):
        result = original_scope(*args)
        state["scope_accepted"] = True
        return result

    def failed_task_snapshot(*args):
        if state["scope_accepted"]:
            raise OSError("synthetic-task-preflight-io")
        return original_snapshot(*args)

    def observe_calls(self, argv, **kwargs):
        script = Path(argv[3]).name
        if script in ("scope-probe.py", "reader.py"):
            assigned.append(script)
        return original_run(self, argv, **kwargs)

    monkeypatch.setattr(m, "_scope", accept_scope)
    monkeypatch.setattr(m, "_snapshot_inputs", failed_task_snapshot)
    monkeypatch.setattr(SandboxRunner, "run", observe_calls)
    output = owned_parent / "predispatch-failed"
    with pytest.raises(OSError):
        m.run_capsule(ROOT, "public-a", output)
    assert assigned == ["scope-probe.py"]
    failure = json.loads((output / "failure.json").read_bytes())
    assert failure["task_run_calls"] == 0
    assert not (output / "receipt.json").exists()
