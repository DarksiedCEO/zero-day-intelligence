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
        "b0b913aa72bae6cc31b2800a092b57c6bbb97d910592d870b964ff79d9dd195d"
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
        "a610296b9686609208a4f8424724d621238989b26af8489915fb8d3d6235b56e"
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
        "fc77e01e995cd11508e6b963c5b8acf85558855d04c8299f607d130948eba585"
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
        "44d342e437cb8f0e662113e0630e2959dfa9fcee36752132816aea900b7b4abe"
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
    assert len(module.MUTATIONS) == 74
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:44]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "721c857d392c1f2480d54d05ca3bd8cae28582ab2c8ae5bbd1eab78eed448115"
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
    assert len(module.MUTATIONS) == 74
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:47]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "9432fd31194aeb979589a933e19c2cf5122e7aa9ff0b1d20211a9f67552db0c4"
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
    assert len(module.MUTATIONS) == 74
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:51]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "1ede6f0005e8b30d892cc5ce74269fde8eb875e34b1b8ca5b7b1fd5a7d6d164b"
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
    assert len(module.MUTATIONS) == 74
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:53]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "dadd3daa2fdcbf9d095cf740bb5aeeeae208f42cb29fde904b0618ff72cc5182"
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
    assert len(module.MUTATIONS) == 74
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:55]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "dbb549b4ffaf733812627c472f5fa22e7cfe2cb3d2f3eb76a82ec09b0764ba11"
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
    assert len(module.MUTATIONS) == 74
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:59]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "67d8a51200bbcec965b8d61390f2de0c7635c5b7bbb35cbd269352668af54e29"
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
    assert len(module.MUTATIONS) == 74
    prior = json.dumps(
        [asdict(m) for m in module.MUTATIONS[:63]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "7862c500fb74fed85e5ca662163daaa3b12d3da3c9136a564234bc29b0c2ea72"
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


@pytest.mark.parametrize(
    "prefix,prior_count,prior_hash,expected",
    [
        (
            "marker-", 67,
            "313ba653e25912ef62461f79052bc79a6e6e6a85de86834343cadc5bb44b3e3c",
            {
                "marker-schema-owner-check-omitted",
                "marker-table-grant-check-omitted",
                "marker-column-grant-check-omitted",
                "marker-shape-comparison-omitted",
            },
        ),
        (
            "queue-", 71,
            "3348f6169033f8d99abfa29c2fac6ee807756f554780b46ac9f838a87e2ffa21",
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
    assert len(module.MUTATIONS) == 74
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
        module.apply_patch(target, mutation.old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        detector = root / "tests" / mutation.test
        result = subprocess.run(  # noqa: S603 -- fixed pytest collection only
            [sys.executable, "-I", "-B", "-m", "pytest", "--collect-only", "-q", str(detector)],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert mutation.test.removeprefix("../") in result.stdout.splitlines()
