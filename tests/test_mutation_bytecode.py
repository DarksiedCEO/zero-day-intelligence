"""The mutation runner must execute source bytes, not a stale Python cache."""

import importlib.util
import os
import sys
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "tools" / "mutation_check.py"
spec = importlib.util.spec_from_file_location("genesis_mutation_bytecode", MODULE)
assert spec and spec.loader
checker = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = checker
spec.loader.exec_module(checker)


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "project"
    (project / "src").mkdir(parents=True)
    (project / "tests").mkdir()
    (project / "pyproject.toml").write_text(
        "[tool.pytest.ini_options]\npythonpath = ['src']\n"
    )
    (project / "src" / "toy.py").write_text("VALUE = 1\n")
    (project / "tests" / "test_toy.py").write_text(
        "from toy import VALUE\n\n"
        "def test_value():\n    assert VALUE == 1\n"
    )
    return project


def test_baseline_import_does_not_write_bytecode(tmp_path: Path) -> None:
    project = _project(tmp_path)
    outcome = checker.run_tests(
        Path(sys.executable), project, "test_toy.py", tmp_path / "baseline", 30
    )
    assert outcome["classification"] == "SURVIVED"
    assert not list(project.rglob("*.pyc"))


def test_same_size_same_timestamp_mutant_is_killed(tmp_path: Path) -> None:
    project = _project(tmp_path)
    source = project / "src" / "toy.py"
    controlled_second = 1_700_000_000
    os.utime(source, (controlled_second, controlled_second))
    baseline = checker.run_tests(
        Path(sys.executable), project, "test_toy.py", tmp_path / "baseline", 30
    )
    assert baseline["classification"] == "SURVIVED"
    source.write_text("VALUE = 2\n")
    os.utime(source, (controlled_second, controlled_second))
    mutant = checker.run_tests(
        Path(sys.executable), project, "test_toy.py", tmp_path / "mutant", 30
    )
    assert mutant["classification"] == "KILLED"
