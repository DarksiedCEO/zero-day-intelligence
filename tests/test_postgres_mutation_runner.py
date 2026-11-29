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
    assert 5 <= len(module.MUTATIONS) <= 7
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
    root = Path(__file__).resolve().parents[1]
    for folder in ("src", "tests", "tools", "integration", ".venv/bin"):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / ".venv/bin/python").symlink_to(root / ".venv/bin/python")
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
