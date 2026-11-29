"""The PostgreSQL lane must retain classifier and patch fidelity."""

import importlib.util
import sys
from pathlib import Path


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
