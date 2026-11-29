"""Mutation evidence must distinguish killed defects from broken execution."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

PATH = Path(__file__).resolve().parents[1] / "tools" / "mutation_check.py"
spec = importlib.util.spec_from_file_location("genesis_mutation_check", PATH)
assert spec and spec.loader
checker = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = checker
spec.loader.exec_module(checker)


def report(path: Path, body: str) -> Path:
    path.write_text(f"<testsuites><testsuite>{body}</testsuite></testsuites>")
    classes = []
    if "<failure" in body:
        classes = [
            "pytest.fail"
            if "Failed: " in body
            else "builtins.AssertionError"
            if "AssertionError" in body
            else "builtins.AttributeError"
        ]
    path.with_suffix(".classes.json").write_text(json.dumps(classes))
    return path


def test_core_roster_targets_are_unique_and_present() -> None:
    root = Path(__file__).resolve().parents[1]
    assert len(checker.MUTATIONS) >= 18
    assert len({item.name for item in checker.MUTATIONS}) == len(checker.MUTATIONS)
    for item in checker.MUTATIONS:
        assert (root / "src/zero_day" / item.path).read_text().count(item.old) == 1
        assert item.old != item.new
        assert (root / "tests" / item.test.split("::")[0]).is_file()


def test_genuine_assertion_failure_kills_mutant(tmp_path: Path) -> None:
    junit = report(
        tmp_path / "result.xml",
        '<testcase><failure message="AssertionError">assert False</failure></testcase>',
    )
    assert checker.classify(1, junit) == "KILLED"


@pytest.mark.parametrize(
    "body",
    [
        '<testcase><error message="collection failed"/></testcase>',
        '<testcase><failure message="AttributeError">unexpected exception</failure></testcase>',
        "<testcase><skipped/></testcase>",
        "",
    ],
)
def test_runner_errors_and_absent_coverage_never_kill(tmp_path: Path, body: str) -> None:
    assert checker.classify(1, report(tmp_path / "result.xml", body)) == "INCONCLUSIVE"


def test_clean_executed_test_survives(tmp_path: Path) -> None:
    assert checker.classify(0, report(tmp_path / "result.xml", "<testcase/>")) == "SURVIVED"


def test_missing_or_malformed_junit_is_inconclusive(tmp_path: Path) -> None:
    path = tmp_path / "missing.xml"
    assert checker.classify(1, path) == "INCONCLUSIVE"
    path.write_text("not XML")
    assert checker.classify(1, path) == "INCONCLUSIVE"


def test_patch_rejects_ambiguous_source_without_modifying_it(tmp_path: Path) -> None:
    path = tmp_path / "code.py"
    path.write_text("guard\nguard\n")
    with pytest.raises(ValueError, match="exactly once"):
        checker.apply_patch(path, "guard", "disabled")
    assert path.read_text() == "guard\nguard\n"


def test_skipped_baseline_cannot_qualify_for_mutation(tmp_path: Path) -> None:
    assert (
        checker.classify(0, report(tmp_path / "result.xml", "<testcase><skipped/></testcase>"))
        == "INCONCLUSIVE"
    )


def test_failed_expected_rejection_is_a_real_kill(tmp_path: Path) -> None:
    junit = report(
        tmp_path / "result.xml",
        '<testcase><failure message="Failed: DID NOT RAISE ValueError"/></testcase>',
    )
    assert checker.classify(1, junit) == "KILLED"


def test_assertion_text_cannot_hide_non_test_exit(tmp_path: Path) -> None:
    junit = report(
        tmp_path / "result.xml", '<testcase><failure message="AssertionError"/></testcase>'
    )
    assert checker.classify(2, junit) == "INCONCLUSIVE"


def test_explicit_pytest_fail_is_a_deliberate_assertion(tmp_path: Path) -> None:
    junit = report(
        tmp_path / "result.xml",
        '<testcase><failure message="Failed: forbidden dispatch was reached">'
        "Failed: forbidden dispatch was reached</failure></testcase>",
    )
    assert checker.classify(1, junit) == "KILLED"
