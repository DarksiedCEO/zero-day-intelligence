"""Public synthetic regressions for the final advisory review."""

import importlib.util
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from zero_day.cli import main
from zero_day.contracts import EvidenceState, Outcome
from zero_day.controller import Controller, laboratory_principals
from zero_day.evaluation import EvaluationCase, EvaluationError, evaluate
from zero_day.evidence import EvidenceAuthority, EvidenceLedger
from zero_day.fixtures import synthetic_fixture
from zero_day.isolation import SandboxRunner
from zero_day.ledger import Ledger
from zero_day.policy import Capability, PolicyDenied, authorize
from zero_day.primitives import PrimitiveError, scout

ZONE = ZoneInfo("America/Los_Angeles")
EARLY = datetime(2026, 11, 1, 1, 45, tzinfo=ZONE, fold=0)
LATE = datetime(2026, 11, 1, 1, 15, tzinfo=ZONE, fold=1)


@pytest.mark.parametrize(
    "output",
    [
        "sub/../ledger.sqlite",
        "LEDGER.SQLITE",
        "ledger.sqlite-journal",
        "ledger.sqlite-wal",
        "ledger.sqlite-shm",
        ".genesis-locks/future.lock",
        ".GENESIS-LOCKS/future.lock",
        "hardlink",
    ],
)
def test_artifact_namespace_rejected_before_execution(tmp_path, monkeypatch, output):
    monkeypatch.chdir(tmp_path)
    database = tmp_path / "ledger.sqlite"
    database.write_bytes(b"public synthetic sentinel")
    (tmp_path / "hardlink").hardlink_to(database)
    monkeypatch.setattr(Controller, "run", lambda *a, **kw: pytest.fail("dispatch reached"))
    monkeypatch.setattr("zero_day.cli.Ledger", lambda *a, **kw: pytest.fail("database opened"))
    assert main(["--output", output, "--database", "ledger.sqlite"]) == 2
    assert database.read_bytes() == b"public synthetic sentinel"
    assert not (tmp_path / "sub").exists()
    assert not (tmp_path / ".genesis-locks").exists()


def test_expiry_compares_fold_instants():
    mission, _, _ = synthetic_fixture("positive")
    principal = laboratory_principals(mission, now=EARLY)[Capability.OBSERVE]
    principal = principal.model_copy(update={"expires_at": EARLY})
    with pytest.raises(PolicyDenied):
        authorize(principal, mission, Capability.OBSERVE, LATE)


def test_observation_compares_fold_instants():
    mission, observations, _ = synthetic_fixture("positive")
    mission = mission.model_copy(update={"cutoff": EARLY})
    observation = observations[0].model_copy(update={"observed_at": LATE})
    with pytest.raises(PrimitiveError):
        scout([observation], mission)


def test_forecast_compares_fold_instants():
    case = EvaluationCase(
        case_id="fold",
        forecast_at=LATE,
        resolved_at=LATE + timedelta(days=1),
        probability=0.5,
        baseline_probability=0.5,
        outcome=1,
    )
    with pytest.raises(EvaluationError):
        evaluate([case], cutoff=EARLY)


def test_resolution_compares_fold_instants():
    case = EvaluationCase(
        case_id="fold",
        forecast_at=EARLY,
        resolved_at=LATE,
        probability=0.5,
        baseline_probability=0.5,
        outcome=1,
    )
    assert evaluate([case], cutoff=EARLY).count == 1


def test_session_duration_across_fold_is_five_minutes():
    mission, _, _ = synthetic_fixture("positive")
    now = datetime(2026, 11, 1, 1, 58, tzinfo=ZONE, fold=0)
    for principal in laboratory_principals(mission, now=now).values():
        assert principal.expires_at.astimezone(UTC) - now.astimezone(UTC) == timedelta(minutes=5)


def test_cli_startup_failure_exit(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from types import SimpleNamespace

    monkeypatch.setattr(
        Controller,
        "run",
        lambda *a, **kw: SimpleNamespace(
            reason="startup_proof_failed", outcome=Outcome.HELD, model_dump_json=lambda **kw: "{}"
        ),
    )
    assert main([]) == 3


def test_rejected_descendant_stays_terminal_and_traversal_continues():
    authority = EvidenceAuthority()
    ledger = EvidenceLedger(authority)
    ledger.add_raw("r", "t", b"public synthetic", authority=authority)
    ledger.add_hypothesis("h", "t", ("r",), authority=authority)
    ledger.add_creative("c", "t", ("h",), authority=authority)
    rejected = ledger.transition("h", "t", EvidenceState.REJECTED, authority=authority)
    ledger.transition("r", "t", EvidenceState.RETRACTED, authority=authority)
    assert ledger.get("h", "t") == rejected
    assert ledger.get("c", "t").state is EvidenceState.CONTESTED


def test_runtime_change_conflicts_before_recovery(tmp_path, monkeypatch):
    mission, observations, cases = synthetic_fixture("positive")
    controller = Controller(Ledger(tmp_path / "ledger.sqlite"), SandboxRunner())
    principals = laboratory_principals(mission, now=mission.cutoff)
    controller.run(mission, observations, cases, principals=principals, now=mission.cutoff)
    from types import SimpleNamespace

    monkeypatch.setattr(
        "zero_day.controller.sys.version_info", SimpleNamespace(major=3, minor=99, micro=1)
    )
    packet = controller.run(mission, observations, cases, principals=principals, now=mission.cutoff)
    assert packet.reason == "ledger_conflict"
    assert packet.evaluations == ()


def load_tool(name):
    path = Path(__file__).resolve().parents[1] / "tools" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "destination",
    ["source/generated", "source/.git/generated", "alias/generated", "SOURCE/generated"],
)
def test_supplement_refuses_protected_output_before_verification(
    tmp_path, monkeypatch, destination
):
    tool = load_tool("aegis_mutation_gaps")
    source, _ = tool._subject(tmp_path / "fixture")
    # The fixture helper owns a child repository; alias and case probes use its parent name.
    parent = source.parent
    (parent / "alias").symlink_to(source, target_is_directory=True)
    destination = destination.replace("source", source.name).replace("SOURCE", source.name.upper())
    output = parent / destination
    monkeypatch.setattr(tool, "_verified_source", lambda path: pytest.fail("verification reached"))
    with pytest.raises(ValueError, match="protected"):
        tool.main(["--aegis-source", str(source), "--output-dir", str(output)])
    assert not output.exists()


@pytest.mark.parametrize(
    "expression,expected",
    [
        ("raise RuntimeError('AssertionError')", "INCONCLUSIVE"),
        ("raise RuntimeError('DID NOT RAISE')", "INCONCLUSIVE"),
        ("raise RuntimeError('multiline\\nAssertionError\\nDID NOT RAISE')", "INCONCLUSIVE"),
        ("assert False", "KILLED"),
        ("pytest.fail('public synthetic')", "KILLED"),
    ],
)
def test_actual_pytest_exception_class(tmp_path, expression, expected):
    tool = load_tool("mutation_check")
    snapshot = tmp_path / "snapshot"
    (snapshot / "tests").mkdir(parents=True)
    (snapshot / "pyproject.toml").write_text("[tool.pytest.ini_options]\n")
    (snapshot / "tests/test_probe.py").write_text(
        "import pytest\ndef test_probe():\n    " + expression + "\n"
    )
    result = tool.run_tests(
        Path(sys.executable), snapshot, "test_probe.py", tmp_path / "evidence", 20
    )
    assert result["classification"] == expected


def test_packet_cannot_hardlink_an_existing_mission_lock(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    locks = tmp_path / ".genesis-locks"
    locks.mkdir()
    lock = locks / "synthetic.lock"
    lock.write_bytes(b"public synthetic lock sentinel")
    (tmp_path / "packet").hardlink_to(lock)
    monkeypatch.setattr("zero_day.cli.Ledger", lambda *a, **kw: pytest.fail("database opened"))
    assert main(["--output", "packet", "--database", "ledger.sqlite"]) == 2
    assert lock.read_bytes() == b"public synthetic lock sentinel"


def test_supplement_protects_separate_git_storage(tmp_path):
    import subprocess

    tool = load_tool("aegis_mutation_gaps")
    source = tmp_path / "subject"
    storage = tmp_path / "storage"
    subprocess.run(  # noqa: S603 -- fixed local Git, public temporary fixture
        ["/usr/bin/git", "init", "-q", "--separate-git-dir", str(storage), str(source)], check=True
    )
    with pytest.raises(ValueError, match="protected"):
        tool._protect_output(source, storage / "generated")
    assert not (storage / "generated").exists()
