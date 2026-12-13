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
        assert (root / "src/zero_day" / mutation.path).read_text().count(mutation.old) == 1
        assert mutation.old != mutation.new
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
        "91e632ccc7705286b4eca21a3bf4e42ca11cb6b73a5b1f066e35c5d1faed0cbd"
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
        module.apply_patch(target, mutation.old, mutation.new)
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
        "8611baca597bdcbd5619312550ee8f5da51ee4bbf39e576685e66fd66eb1d2a0"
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
        module.apply_patch(target, mutation.old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = root / "tests" / mutation.test
        result = subprocess.run(  # noqa: S603 -- collection only, no native fixture execution
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", str(detector)],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        (tmp_path / (mutation.name + ".collect.txt")).write_text(result.stdout + result.stderr)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "test_observation_binding.py::" in result.stdout


def test_source_gate_pg_catalog_preserves_prior_and_collects_native_detectors(tmp_path):
    from dataclasses import asdict

    module = load()
    prior = json.dumps([asdict(m) for m in module.MUTATIONS[:39]],
                       sort_keys=True, separators=(",", ":")).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "4ef32baf3e5603cc892389973d4fc7737344a3c4dfe36669b44ef5533ce35064"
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
        module.apply_patch(target, mutation.old, mutation.new)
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
        "76044c3f0194bf7b5bcd56861365dc2c6f2b187a1cce272e933ff8903f42df8e"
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
        module.apply_patch(target, mutation.old, mutation.new)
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
    assert len(module.MUTATIONS) == 67
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:44]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "8b1ca6e4d68db133e338fa5b6fe951dffbc47736d22dfae4fe11649ece77019e"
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
        module.apply_patch(target, mutation.old, mutation.new)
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
    assert len(module.MUTATIONS) == 67
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:47]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "597a29d44bb6967fd9a928087092e969fcccd110b319de16b17e35007c8e14b7"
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
        module.apply_patch(target, mutation.old, mutation.new)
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
    assert len(module.MUTATIONS) == 67
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:51]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "c489f727d1bb7922ace1b8698765b880613d325772f884208a5a26664132e491"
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
        module.apply_patch(target, mutation.old, mutation.new)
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
    assert len(module.MUTATIONS) == 67
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:53]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "db7c74e2bbaf04a39f4f139f0d11262c2505585dfba12219ecf5dc81fc877c12"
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
        module.apply_patch(target, mutation.old, mutation.new)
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
    assert len(module.MUTATIONS) == 67
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:55]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "621cf9531f6ca37f01733d4b7012e185f8ca30f6c1483d5a799fe778bd4f0910"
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
        module.apply_patch(target, mutation.old, mutation.new)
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
    assert len(module.MUTATIONS) == 67
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:59]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "1002a0885f5a3e746cb582a113eb8846df2e991e457da38d131c587d3f2276d6"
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
        module.apply_patch(target, mutation.old, mutation.new)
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
    assert len(module.MUTATIONS) == 67
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:63]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "a00a8dbce7697a0607c8b2ea2d756b907327b30b7bcf63938e998023f2c20e6a"
    )
    additions = module.MUTATIONS[63:]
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
        module.apply_patch(target, mutation.old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = root / "tests" / mutation.test
        result = subprocess.run(  # noqa: S603 -- fixed pytest collection only
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", str(detector)],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        (tmp_path / (mutation.name + ".collect.txt")).write_text(result.stdout + result.stderr)
        assert result.returncode == 0, result.stdout + result.stderr
        assert mutation.test.removeprefix("../") in result.stdout.splitlines()
