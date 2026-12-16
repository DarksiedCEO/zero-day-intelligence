"""The PostgreSQL lane must retain classifier and patch fidelity."""

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest


def load():
    tools = Path(__file__).resolve().parents[1] / "tools"
    sys.path.insert(0, str(tools))
    spec = importlib.util.spec_from_file_location(
        "postgres_mutation_check", tools / "postgres_mutation_check.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_mutations_are_unique_exact_single_defects():
    module = load()
    root = Path(__file__).resolve().parents[1]
    assert len(module.MUTATIONS) >= 33
    assert len({m.name for m in module.MUTATIONS}) == len(module.MUTATIONS)
    for mutation in module.MUTATIONS:
        applied = module.current_mutation(mutation)
        assert (root / "src/zero_day" / mutation.path).read_text().count(applied.old) == 1
        assert applied.old != applied.new
        assert (
            root / "integration/postgres" / mutation.test.split("/")[-1].split("::")[0]
        ).is_file()


def test_snapshot_includes_postgres_fixtures(tmp_path):
    module = load()
    root = Path(__file__).resolve().parents[1]
    module.snapshot(root, tmp_path / "subject")
    assert (tmp_path / "subject/integration/postgres/conftest.py").is_file()
    assert (tmp_path / "subject/tools/postgres_lab.py").is_file()


def test_pinned_subject_rejects_unchanged_dirty_or_untracked_inputs(tmp_path):
    module = load()

    def git(*arguments):
        return subprocess.run(  # noqa: S603 -- fixed git executable and local fixture arguments
            ["/usr/bin/git", *arguments], cwd=tmp_path, check=True, capture_output=True
        )

    git("init")
    (tmp_path / "src").mkdir()
    code = tmp_path / "src/subject.py"
    code.write_text("original = True\n")
    git("add", "src")
    git(
        "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
        "commit", "-m", "fixture",
    )

    def hashes():
        return {"src/subject.py": hashlib.sha256(code.read_bytes()).hexdigest()}

    assert len(module.pinned_subject(tmp_path, hashes())) == 2
    code.write_text("original = False\n")
    with pytest.raises(ValueError, match="uncommitted"):
        module.pinned_subject(tmp_path, hashes())
    git("checkout", "--", "src/subject.py")
    (tmp_path / "src/untracked.py").write_text("extra = True\n")
    with pytest.raises(ValueError, match="uncommitted"):
        module.pinned_subject(tmp_path, hashes())


def test_default_integration_admission_rejects_ambient_config(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        "postgres_fixture_admission", root / "integration/postgres/conftest.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    class Config:
        from types import SimpleNamespace

        invocation_params = SimpleNamespace(args=())

        def getini(self, name):
            assert name == "addopts"
            return []

        def getoption(self, name):
            assert name == "--genesis-pg-config"
            return None

    monkeypatch.delenv("GENESIS_PG_CONFIG", raising=False)
    assert module.requested_config(Config()) is None
    monkeypatch.setenv("GENESIS_PG_CONFIG", str(tmp_path / "old-server.json"))
    with pytest.raises(ValueError, match="ambient"):
        module.requested_config(Config())


def test_dirty_postgres_main_holds_before_server_validation(tmp_path, monkeypatch):
    module = load()
    for folder in ("src", "tests", "tools", "integration", ".venv/bin"):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / ".venv/bin/python").symlink_to(sys.executable)
    code = tmp_path / "src/subject.py"
    code.write_text("original = True\n")
    for filename in ("pyproject.toml", "uv.lock"):
        (tmp_path / filename).write_text("# fixture\n")
    for arguments in (
        ("init",), ("add", "src", "pyproject.toml", "uv.lock"),
        ("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
         "commit", "-m", "fixture"),
    ):
        subprocess.run(  # noqa: S603 -- fixed local fixture Git arguments
            ["/usr/bin/git", *arguments], cwd=tmp_path, check=True, capture_output=True
        )
    code.write_text("original = False\n")
    monkeypatch.setattr(module, "__file__", str(tmp_path / "tools/postgres_mutation_check.py"))

    def forbidden_server(*args):
        pytest.fail("dirty preflight must not reach server validation")

    monkeypatch.setattr(module, "validate_server_binaries", forbidden_server)
    output = tmp_path / "artifacts/dirty-proof"
    assert module.main(["--output", str(output)]) == 1
    report = json.loads((output / "report.json").read_text())
    assert report["state"] == "INCONCLUSIVE"
    assert report["source_binding"] == "UNBOUND"
    assert report["results"] == []
    assert "git_identity" not in report


@pytest.mark.parametrize(
    "raw,ambient,ini_options,accepted",
    [
        ([], "--genesis-pg-config=/synthetic/old.json", "", False),
        ([], "", "--genesis-pg-config=/synthetic/old.json", False),
        (["--genesis-pg-config=/synthetic/new.json"], "", "", True),
        (["--genesis-pg-config", "/synthetic/new.json"], "", "", True),
        (["--genesis-pg-config=/synthetic/new.json"],
         "--genesis-pg-config=/synthetic/old.json", "", False),
        (["--genesis-pg-config=/synthetic/new.json",
          "--genesis-pg-config=/synthetic/new.json"], "", "", False),
        (["--genesis-pg-config="], "", "", False),
    ],
)
def test_parser_admission_requires_raw_explicit_argv(
    tmp_path, monkeypatch, raw, ambient, ini_options, accepted
):
    from _pytest.config import get_config

    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        "postgres_fixture_parser_admission", root / "integration/postgres/conftest.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    ini = tmp_path / "pytest.ini"
    ini.write_text(f"[pytest]\naddopts = {ini_options}\n")
    args = ["-c", str(ini), "--noconftest", *raw]
    monkeypatch.delenv("GENESIS_PG_CONFIG", raising=False)
    monkeypatch.setenv("PYTEST_ADDOPTS", ambient)
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    config = get_config(args)
    config.pluginmanager.register(module)
    try:
        config.parse(args)
        if accepted:
            assert module.requested_config(config) == "/synthetic/new.json"
        else:
            with pytest.raises(ValueError):
                module.requested_config(config)
    finally:
        config._ensure_unconfigure()


def test_source_import_pg_catalog_preserves_original_and_collects_exact_detectors(tmp_path):
    from dataclasses import asdict

    module = load()
    original = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:33]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(original).hexdigest() == (
        "340086c756d4e8709140c7aa29fe644a77bcd758be43cb5d2c1d83aff7dcb619"
    )
    additions = [m for m in module.MUTATIONS if m.name.startswith("source-import-")]
    assert {m.name for m in additions} == {
        "source-import-authority-admission-omitted",
        "source-import-raw-ack-omitted",
        "source-import-provenance-ack-omitted",
        "source-import-final-ack-omitted",
    }
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        original = root / "src/zero_day" / mutation.path
        target = tmp_path / mutation.name
        target.write_text(original.read_text())
        module.apply_patch(target, module.current_mutation(mutation).old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = root / "tests" / mutation.test
        result = subprocess.run(  # noqa: S603 -- fixed pytest collection, no fixture execution
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", str(detector)],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=30,
        )
        (tmp_path / (mutation.name + ".collect.txt")).write_text(result.stdout + result.stderr)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "test_source_import.py::" in result.stdout


def test_bound_observation_pg_catalog_preserves_prior_and_collects_detectors(tmp_path):
    from dataclasses import asdict

    module = load()
    prior = json.dumps([asdict(m) for m in module.MUTATIONS[:37]],
                       sort_keys=True, separators=(",", ":")).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "98a522f8b088a0c0ef960a2a998d563f19a13aea09a25989cff52a5d8f79e437"
    )
    additions = [m for m in module.MUTATIONS if m.name.startswith("observation-binding-")]
    assert {m.name for m in additions} == {
        "observation-binding-adjacent-fresh-prefix-omitted",
        "observation-binding-durable-result-confirmation-omitted",
    }
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        target = tmp_path / mutation.name
        target.write_text((root / "src/zero_day" / mutation.path).read_text())
        module.apply_patch(target, module.current_mutation(mutation).old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = root / "tests" / mutation.test
        result = subprocess.run(  # noqa: S603 -- collection only, no native fixture execution
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", str(detector)],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        (tmp_path / (mutation.name + ".collect.txt")).write_text(result.stdout + result.stderr)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "test_observation_binding.py::" in result.stdout


@pytest.mark.parametrize("name", [
    "domain-binding-adjacent-fresh-prefix-omitted",
    "domain-plan-controller-permission-omitted",
    "durable-domain-snapshot-authority-omitted",
    "grant-current-principal-comparison-omitted",
    "grant-revocation-digest-check-omitted",
    "domain-plan-full-grant-mission-comparison-omitted",
    "domain-plan-postforecast-grant-admitted",
])
def test_domain_guard_mutations_have_collectable_detectors(tmp_path, name):
    module = load()
    mutation, = (
        item for item in module.MUTATIONS
        if item.name == name
    )
    root = Path(__file__).resolve().parents[1]
    target = tmp_path / mutation.name
    target.write_text((root / "src/zero_day" / mutation.path).read_text())
    module.apply_patch(target, module.current_mutation(mutation).old, mutation.new)
    compile(target.read_text(), str(target), "exec")
    detector = root / "tests" / mutation.test
    result = subprocess.run(  # noqa: S603 -- collection only
        [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", str(detector)],
        cwd=root, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    selector = mutation.test.removeprefix("../")
    assert any(
        line == selector or line.startswith(selector + "[")
        for line in result.stdout.splitlines()
    )


def test_source_gate_pg_catalog_preserves_prior_and_collects_native_detectors(tmp_path):
    from dataclasses import asdict

    module = load()
    prior = json.dumps([asdict(m) for m in module.MUTATIONS[:39]],
                       sort_keys=True, separators=(",", ":")).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "8305d9241e5001748b04f0c01169d183c78ec179f69f698ca6f8d60e9cf9df2d"
    )
    additions = [m for m in module.MUTATIONS if m.name.startswith("source-gate-")]
    assert {m.name for m in additions} == {
        "source-gate-current-record-status-ignored",
        "source-gate-final-canonical-fresh-check-ignored",
    }
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        target = tmp_path / mutation.name
        target.write_text((root / "src/zero_day" / mutation.path).read_text())
        module.apply_patch(target, module.current_mutation(mutation).old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = root / "tests" / mutation.test
        result = subprocess.run(  # noqa: S603 -- native test collection only
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", str(detector)],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        (tmp_path / (mutation.name + ".collect.txt")).write_text(result.stdout + result.stderr)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "test_source_gate.py::" in result.stdout


def test_durable_admission_pg_catalog_preserves_prior_and_collects_exact_cases(tmp_path):
    from dataclasses import asdict

    module = load()
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:41]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "7aa98f7e9029d91047da5e35f4c69970fade58eb3c12f6885397fd9f5ab6fa71"
    )
    additions = [m for m in module.MUTATIONS if m.name.startswith("durable-admission-")]
    assert {m.name for m in additions} == {
        "durable-admission-update-coverage-ignored",
        "durable-admission-index-shape-ignored",
        "durable-admission-final-evidence-check-omitted",
    }
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        target = tmp_path / mutation.name
        target.write_text((root / "src/zero_day" / mutation.path).read_text())
        module.apply_patch(target, module.current_mutation(mutation).old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = root / "tests" / mutation.test
        result = subprocess.run(  # noqa: S603 -- fixed pytest collection without fixture execution
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", str(detector)],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        (tmp_path / (mutation.name + ".collect.txt")).write_text(result.stdout + result.stderr)
        assert result.returncode == 0, result.stdout + result.stderr
        assert mutation.test.removeprefix("../") in result.stdout.splitlines()


def test_preparation_dispatch_pg_catalog_preserves_prior_and_collects_detectors(tmp_path):
    from dataclasses import asdict

    module = load()
    assert len(module.MUTATIONS) == 104
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:44]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "a2678def9e0c8e8908b92dfcb573477211ab739b42764c2df532afe2ee230b01"
    )
    additions = [m for m in module.MUTATIONS if m.name.startswith("preparation-dispatch-")]
    assert {m.name for m in additions} == {
        "preparation-dispatch-preclaim-authorization-omitted",
        "preparation-dispatch-durable-receipt-comparison-omitted",
        "preparation-dispatch-ack-result-comparison-omitted",
    }
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        target = tmp_path / mutation.name
        target.write_text((root / "src/zero_day" / mutation.path).read_text())
        module.apply_patch(target, module.current_mutation(mutation).old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = root / "tests" / mutation.test
        result = subprocess.run(  # noqa: S603 -- fixed pytest collection only
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", str(detector)],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        (tmp_path / (mutation.name + ".collect.txt")).write_text(result.stdout + result.stderr)
        assert result.returncode == 0, result.stdout + result.stderr
        assert mutation.test.removeprefix("../") in result.stdout.splitlines()


def test_completion_dispatch_catalog_preserves_prior_and_collects_detectors(tmp_path):
    from dataclasses import asdict

    module = load()
    assert len(module.MUTATIONS) == 104
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:47]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "bb2683b648dad3c0610d9d5b69dbd46e2fd908f535280c573e1f9aa45a2b21ba"
    )
    additions = module.MUTATIONS[47:51]
    assert {m.name for m in additions} == {
        "queue-filtered-claim-job-id-ignored",
        "completion-dispatch-request-hmac-ignored",
        "completion-dispatch-preclaim-authorization-omitted",
        "completion-dispatch-durable-packet-comparison-omitted",
    }
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        target = tmp_path / mutation.name
        target.write_text((root / "src/zero_day" / mutation.path).read_text())
        module.apply_patch(target, module.current_mutation(mutation).old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = root / "tests" / mutation.test
        result = subprocess.run(  # noqa: S603 -- fixed pytest collection only
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", str(detector)],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        (tmp_path / (mutation.name + ".collect.txt")).write_text(result.stdout + result.stderr)
        assert result.returncode == 0, result.stdout + result.stderr
        assert mutation.test.removeprefix("../") in result.stdout.splitlines()


def test_queue_inspection_catalog_preserves_prior_and_collects_detectors(tmp_path):
    from dataclasses import asdict

    module = load()
    assert len(module.MUTATIONS) == 104
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:51]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "924ea06685af45961ceafc8b8a237e574456ac50458b321e0da8b7cad5c500a4"
    )
    additions = module.MUTATIONS[51:53]
    assert {m.name for m in additions} == {
        "queue-inspect-tenant-scope-ignored",
        "queue-inspect-queued-state-validation-omitted",
    }
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        target = tmp_path / mutation.name
        target.write_text((root / "src/zero_day" / mutation.path).read_text())
        module.apply_patch(target, module.current_mutation(mutation).old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = root / "tests" / mutation.test
        result = subprocess.run(  # noqa: S603 -- fixed pytest collection only
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", str(detector)],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        (tmp_path / (mutation.name + ".collect.txt")).write_text(result.stdout + result.stderr)
        assert result.returncode == 0, result.stdout + result.stderr
        assert any(
            item == mutation.test.removeprefix("../")
            or item.startswith(mutation.test.removeprefix("../") + "[")
            for item in result.stdout.splitlines()
        )


def test_reconciliation_catalog_preserves_prior_and_collects_detectors(tmp_path):
    from dataclasses import asdict

    module = load()
    assert len(module.MUTATIONS) == 104
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:53]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "e890f03eb1e7513acaf4f934979f72e8dc83ba30614e9e0fb53d35a8a05aa18f"
    )
    additions = module.MUTATIONS[53:55]
    assert {m.name for m in additions} == {
        "reconciliation-completion-hmac-mismatch-accepted",
        "reconciliation-queue-success-shortcuts-durable-proof",
    }
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        target = tmp_path / mutation.name
        target.write_text((root / "src/zero_day" / mutation.path).read_text())
        module.apply_patch(target, module.current_mutation(mutation).old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = root / "tests" / mutation.test
        result = subprocess.run(  # noqa: S603 -- fixed pytest collection only
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", str(detector)],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        (tmp_path / (mutation.name + ".collect.txt")).write_text(result.stdout + result.stderr)
        assert result.returncode == 0, result.stdout + result.stderr
        assert mutation.test.removeprefix("../") in result.stdout.splitlines()


def test_evidence_catalog_preserves_prior_and_collects_detectors(tmp_path):
    from dataclasses import asdict

    module = load()
    assert len(module.MUTATIONS) == 104
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:55]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "579962554bfb505c1764bb62e50cdb11a340c57d485d5578abafcba725247f45"
    )
    additions = module.MUTATIONS[55:59]
    assert {m.name for m in additions} == {
        "evidence-table-grant-check-omitted",
        "evidence-column-grant-check-omitted",
        "evidence-table-shape-comparison-omitted",
        "evidence-trigger-check-omitted",
    }
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        target = tmp_path / mutation.name
        target.write_text((root / "src/zero_day" / mutation.path).read_text())
        module.apply_patch(target, module.current_mutation(mutation).old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = root / "tests" / mutation.test
        result = subprocess.run(  # noqa: S603 -- fixed pytest collection only
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", str(detector)],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        (tmp_path / (mutation.name + ".collect.txt")).write_text(result.stdout + result.stderr)
        assert result.returncode == 0, result.stdout + result.stderr
        assert any(
            item == mutation.test.removeprefix("../")
            or item.startswith(mutation.test.removeprefix("../") + "[")
            for item in result.stdout.splitlines()
        )


def test_forecast_catalog_preserves_prior_and_collects_detectors(tmp_path):
    from dataclasses import asdict

    module = load()
    assert len(module.MUTATIONS) == 104
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:59]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "f2072dffceceb15b950ef3e364b9c433ca7983b7b12042767e72089c7f2d3497"
    )
    additions = module.MUTATIONS[59:63]
    assert {m.name for m in additions} == {
        "forecast-table-grant-check-omitted",
        "forecast-column-grant-check-omitted",
        "forecast-table-shape-comparison-omitted",
        "forecast-trigger-check-omitted",
    }
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        target = tmp_path / mutation.name
        target.write_text((root / "src/zero_day" / mutation.path).read_text())
        module.apply_patch(target, module.current_mutation(mutation).old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = root / "tests" / mutation.test
        result = subprocess.run(  # noqa: S603 -- fixed pytest collection only
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", str(detector)],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        (tmp_path / (mutation.name + ".collect.txt")).write_text(result.stdout + result.stderr)
        assert result.returncode == 0, result.stdout + result.stderr
        assert mutation.test.removeprefix("../") in result.stdout.splitlines()


def test_ledger_catalog_preserves_prior_and_collects_detectors(tmp_path):
    from dataclasses import asdict

    module = load()
    assert len(module.MUTATIONS) == 104
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:63]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "b21d86eda34fb6d8f947b43b8ec5494ca6382390bd178d6098715ca011733b3a"
    )
    additions = module.MUTATIONS[63:67]
    assert {m.name for m in additions} == {
        "ledger-table-grant-check-omitted",
        "ledger-column-grant-check-omitted",
        "ledger-table-shape-comparison-omitted",
        "ledger-trigger-check-omitted",
    }
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        target = tmp_path / mutation.name
        target.write_text((root / "src/zero_day" / mutation.path).read_text())
        module.apply_patch(target, module.current_mutation(mutation).old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = root / "tests" / mutation.test
        result = subprocess.run(  # noqa: S603 -- fixed pytest collection only
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", str(detector)],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        (tmp_path / (mutation.name + ".collect.txt")).write_text(result.stdout + result.stderr)
        assert result.returncode == 0, result.stdout + result.stderr
        assert mutation.test.removeprefix("../") in result.stdout.splitlines()


@pytest.mark.parametrize(
    "prefix,prior_count,prior_hash,expected",
    [
        (
            "marker-", 67,
            "be0dd51b014fa2e36e8eca6773a8f65406e8e8032d4f814471392e6618c672d7",
            {
                "marker-schema-owner-check-omitted",
                "marker-table-grant-check-omitted",
                "marker-column-grant-check-omitted",
                "marker-shape-comparison-omitted",
            },
        ),
        (
            "queue-", 71,
            "ada6e03e9ed77d66b74777004aba1855472d011c682059041f50fe3c5abf822d",
            {
                "queue-table-grant-check-omitted",
                "queue-column-grant-check-omitted",
                "queue-shape-comparison-omitted",
            },
        ),
    ],
)
def test_marker_and_queue_catalog_detectors(tmp_path, prefix, prior_count, prior_hash, expected):
    from dataclasses import asdict

    module = load()
    assert len(module.MUTATIONS) == 104
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:prior_count]],
        sort_keys=True, separators=(",", ":"),
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == prior_hash
    additions = [m for m in module.MUTATIONS[prior_count:] if m.name.startswith(prefix)]
    assert {m.name for m in additions} == expected
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        target = tmp_path / mutation.name
        target.write_text((root / "src/zero_day" / mutation.path).read_text())
        module.apply_patch(target, module.current_mutation(mutation).old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = root / "tests" / mutation.test
        result = subprocess.run(  # noqa: S603 -- fixed pytest collection only
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", str(detector)],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert mutation.test.removeprefix("../") in result.stdout.splitlines()


def test_expiry_catalog_has_exact_patch_sites_and_collects_detectors(tmp_path):
    module = load()
    additions = module.MUTATIONS[74:77]
    assert {m.name for m in additions} == {
        "evidence-expiry-replay-before-deadline-admitted",
        "evidence-expiry-replay-uses-current-clock",
        "evidence-expiry-replay-ignores-decision-time",
    }
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        original = root / "src/zero_day" / mutation.path
        assert original.read_text().count(module.current_mutation(mutation).old) == 1
        target = tmp_path / mutation.name
        target.write_text(original.read_text())
        module.apply_patch(target, module.current_mutation(mutation).old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = mutation.test.removeprefix("../")
        result = subprocess.run(  # noqa: S603 -- fixed collection-only invocation
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", detector],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert detector in result.stdout.splitlines()


def test_atomic_admission_mutations_are_appended_and_collect(tmp_path):
    module = load()
    additions = module.MUTATIONS[88:90]
    assert {mutation.name for mutation in additions} == {
        "domain-admission-write-identity-ignored",
        "domain-admission-final-cutoff-ignored",
    }
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        target = tmp_path / mutation.name
        target.write_text((root / "src/zero_day" / mutation.path).read_text())
        module.apply_patch(target, module.current_mutation(mutation).old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = mutation.test.removeprefix("../")
        result = subprocess.run(  # noqa: S603 -- fixed collection-only invocation
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", detector],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert detector in result.stdout.splitlines()


def test_advertising_gate_mutations_extend_exact_prior_catalog(tmp_path):
    from dataclasses import asdict

    module = load()
    assert len(module.MUTATIONS) == 104
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:90]],
        sort_keys=True, separators=(",", ":"),
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "de907963fe7520e0cfad55a754b1acce577debaf67cd5c77354bb32cdd62bb4c"
    )
    additions = module.MUTATIONS[90:93]
    assert {mutation.name for mutation in additions} == {
        "advertising-current-source-recheck-omitted",
        "advertising-duplicate-resolution-admitted",
        "advertising-final-forecast-confirmation-omitted",
    }
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        original = root / "src/zero_day" / mutation.path
        assert original.read_text().count(module.current_mutation(mutation).old) == 1
        target = tmp_path / mutation.name
        target.write_text(original.read_text())
        module.apply_patch(target, module.current_mutation(mutation).old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = mutation.test.removeprefix("../")
        result = subprocess.run(  # noqa: S603 -- fixed collection-only invocation
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", detector],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert detector in result.stdout.splitlines()


def test_sports_resolution_mutations_extend_exact_prior_catalog(tmp_path):
    from dataclasses import asdict

    module = load()
    assert len(module.MUTATIONS) == 104
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:93]],
        sort_keys=True, separators=(",", ":"),
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "2344bc1875356400ce5bf48774e58d67b623494226b9e74a4c76416b94908cdc"
    )
    additions = module.MUTATIONS[93:95]
    assert {mutation.name for mutation in additions} == {
        "sports-resolution-current-manifest-omitted",
        "sports-resolution-duplicate-outcome-admitted",
    }
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        original = root / "src/zero_day" / mutation.path
        assert original.read_text().count(module.current_mutation(mutation).old) == 1
        target = tmp_path / mutation.name
        target.write_text(original.read_text())
        module.apply_patch(target, module.current_mutation(mutation).old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = mutation.test.removeprefix("../")
        result = subprocess.run(  # noqa: S603 -- fixed collection-only invocation
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", detector],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert detector in result.stdout.splitlines()


def test_domain_admission_catalog_preserves_prior_and_collects_detectors(tmp_path):
    from dataclasses import asdict

    module = load()
    assert len(module.MUTATIONS) == 104
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:86]],
        sort_keys=True, separators=(",", ":"),
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "ca313391c6fb10c85072631d41a6fd77b56b4976b71322c482aee58bd0dd2a8a"
    )
    additions = module.MUTATIONS[86:88]
    assert {m.name for m in additions} == {
        "domain-admission-table-shape-comparison-omitted",
        "domain-admission-empty-body-admitted",
    }
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        target = tmp_path / mutation.name
        target.write_text((root / "src/zero_day" / mutation.path).read_text())
        module.apply_patch(target, module.current_mutation(mutation).old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = mutation.test.removeprefix("../")
        result = subprocess.run(  # noqa: S603 -- fixed collection-only invocation
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", detector],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert detector in result.stdout.splitlines()


def test_advertising_admission_mutations_preserve_prior_and_collect_detectors(tmp_path):
    from dataclasses import asdict

    module = load()
    assert len(module.MUTATIONS) == 104
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:95]],
        sort_keys=True, separators=(",", ":"),
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "0ec987ba345e48df2f926b0196a84946994ded41975dc00465934619b98aebe5"
    )
    additions = module.MUTATIONS[95:98]
    assert {mutation.name for mutation in additions} == {
        "advertising-admission-table-shape-check-omitted",
        "advertising-admission-readback-omitted",
        "advertising-admission-historical-binding-omitted",
    }
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        original = root / "src/zero_day" / mutation.path
        assert original.read_text().count(module.current_mutation(mutation).old) == 1
        target = tmp_path / mutation.name
        target.write_text(original.read_text())
        module.apply_patch(target, module.current_mutation(mutation).old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = mutation.test.removeprefix("../")
        result = subprocess.run(  # noqa: S603 -- fixed collection-only invocation
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", detector],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert detector in result.stdout.splitlines()


def test_scout_cutoff_mutation_preserves_prior_and_collects_detector(tmp_path):
    from dataclasses import asdict

    module = load()
    assert len(module.MUTATIONS) == 104
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:98]],
        sort_keys=True, separators=(",", ":"),
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "a2a466592e48f71970eb9c75758924f4ac130a343a43b7d62acc96099c86c789"
    )
    mutation = module.MUTATIONS[98]
    assert mutation.name == "scout-post-run-cutoff-ignored"
    root = Path(__file__).resolve().parents[1]
    original = root / "src/zero_day" / mutation.path
    assert original.read_text().count(mutation.old) == 1
    target = tmp_path / mutation.name
    target.write_text(original.read_text())
    module.apply_patch(target, mutation.old, mutation.new)
    compile(target.read_text(), str(target), "exec")
    detector = mutation.test.removeprefix("../")
    result = subprocess.run(  # noqa: S603 -- fixed collection-only invocation
        [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", detector],
        cwd=root, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert detector in result.stdout.splitlines()


def test_scout_source_lock_mutation_extends_exact_catalog_and_collects_detector(tmp_path):
    from dataclasses import asdict

    module = load()
    assert len(module.MUTATIONS) == 104
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:99]],
        sort_keys=True, separators=(",", ":"),
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "fc922c3ff110e94dd7cc1e828b3a1c42aa44dffb3cdc58d15f23bbce3136a05e"
    )
    mutation = module.MUTATIONS[99]
    assert mutation.name == "scout-source-lock-released-before-stage"
    root = Path(__file__).resolve().parents[1]
    original = root / "src/zero_day" / mutation.path
    assert original.read_text().count(mutation.old) == 1
    target = tmp_path / mutation.name
    target.write_text(original.read_text())
    module.apply_patch(target, mutation.old, mutation.new)
    compile(target.read_text(), str(target), "exec")
    detector = mutation.test.removeprefix("../")
    result = subprocess.run(  # noqa: S603 -- fixed collection-only invocation
        [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", detector],
        cwd=root, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert detector in result.stdout.splitlines()


def test_phased_cutoff_mutations_extend_exact_catalog_and_collect_detectors(tmp_path):
    from dataclasses import asdict

    module = load()
    assert len(module.MUTATIONS) == 104
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:100]],
        sort_keys=True, separators=(",", ":"),
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "99d28d3d1969ec3e4ba2d1704d6768dd1d8e855201d39b70620a8744d6f867bc"
    )
    expected = (
        "phase-post-scout-cutoff-ignored",
        "phase-post-synthesis-stage-before-cutoff",
    )
    root = Path(__file__).resolve().parents[1]
    assert tuple(item.name for item in module.MUTATIONS[100:102]) == expected
    for mutation in module.MUTATIONS[100:102]:
        mutation = module.current_mutation(mutation)
        original = root / "src/zero_day" / mutation.path
        assert original.read_text().count(mutation.old) == 1
        target = tmp_path / mutation.name
        target.write_text(original.read_text())
        module.apply_patch(target, mutation.old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = mutation.test.removeprefix("../")
        result = subprocess.run(  # noqa: S603 -- fixed collection-only invocation
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", detector],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert detector in result.stdout.splitlines()


def test_isolated_phased_scout_mutations_extend_exact_catalog_and_collect_detectors(tmp_path):
    from dataclasses import asdict

    module = load()
    assert len(module.MUTATIONS) == 104
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:102]],
        sort_keys=True, separators=(",", ":"),
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "88de01589cbb2dece14e3f4b3f1ae3638080caf716abbbd5666b3a4a5078fe8a"
    )
    expected = (
        "phase-isolated-scout-dispatch-bypassed",
        "phase-scout-worker-change-before-stage-ignored",
    )
    root = Path(__file__).resolve().parents[1]
    assert tuple(item.name for item in module.MUTATIONS[102:]) == expected
    for mutation in module.MUTATIONS[102:]:
        original = root / "src/zero_day" / mutation.path
        assert original.read_text().count(mutation.old) == 1
        target = tmp_path / mutation.name
        target.write_text(original.read_text())
        module.apply_patch(target, mutation.old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = mutation.test.removeprefix("../")
        result = subprocess.run(  # noqa: S603 -- fixed collection-only invocation
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", detector],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert detector in result.stdout.splitlines()


def test_completion_scout_mutant_rebases_to_real_isolated_dispatch(tmp_path):
    module = load()
    historical = next(
        item for item in module.MUTATIONS if item.name == "phase-completion-reruns-scout"
    )
    assert "scout(preparation.observations" in historical.new
    current = module.current_mutation(historical)
    assert "IsolatedScout(self.sandbox).select(" in current.new
    assert "scout(preparation.observations" not in current.new
    source = Path(__file__).resolve().parents[1] / "src/zero_day/phased_controller.py"
    assert source.read_text().count(current.old) == 1
    target = tmp_path / "phased_controller.py"
    target.write_text(source.read_text())
    module.apply_patch(target, current.old, current.new)
    compile(target.read_text(), str(target), "exec")
