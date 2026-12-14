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
        applied = checker.current_mutation(item)
        assert (root / "src/zero_day" / applied.path).read_text().count(applied.old) == 1
        assert applied.old != applied.new
        assert (root / "tests" / item.test.split("::")[0]).is_file()


def test_scout_mutations_extend_exact_prior_catalog_and_collect_detectors() -> None:
    import hashlib
    from dataclasses import asdict

    prior = json.dumps(
        [asdict(item) for item in checker.MUTATIONS[:74]],
        sort_keys=True, separators=(",", ":"),
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "89a390a642bcba14b5b91b3479ce7f2cf080efdfe93dea3c9352786f2bb00adb"
    )
    additions = checker.MUTATIONS[74:]
    assert {item.name for item in additions} == {
        "scout-postrun-worker-hash-ignored",
        "scout-ordered-output-check-ignored",
    }
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        target = root / "src/zero_day" / mutation.path
        assert target.read_text().count(mutation.old) == 1
        detector = root / "tests" / mutation.test.split("::")[0]
        assert detector.is_file()


@pytest.mark.parametrize("mutation", checker.MUTATIONS[74:], ids=lambda item: item.name)
def test_scout_mutants_are_killed_by_assertions(tmp_path: Path, mutation) -> None:
    root = Path(__file__).resolve().parents[1]
    snapshot = tmp_path / mutation.name
    checker.copy_snapshot(root, snapshot)
    baseline = checker.run_tests(
        Path(sys.executable), snapshot, mutation.test, tmp_path / "baseline", 30
    )
    assert baseline["classification"] == "SURVIVED", baseline
    target = snapshot / "src/zero_day" / mutation.path
    checker.apply_patch(target, mutation.old, mutation.new)
    compile(target.read_text(), str(target), "exec")
    mutant = checker.run_tests(
        Path(sys.executable), snapshot, mutation.test, tmp_path / "mutant", 30
    )
    assert mutant["classification"] == "KILLED", mutant


def test_rebased_original_clock_mutants_still_detect_defects(tmp_path: Path) -> None:
    for name in ("policy-expiry-ignored", "evaluation-chronology-ignored"):
        catalog = next(item for item in checker.MUTATIONS if item.name == name)
        applied = checker.current_mutation(catalog)
        assert applied.old != catalog.old and applied.new == catalog.new
        snapshot = tmp_path / name
        checker.copy_snapshot(Path(__file__).resolve().parents[1], snapshot)
        baseline = checker.run_tests(
            Path(sys.executable), snapshot, applied.test, tmp_path / (name + "-baseline"), 30,
        )
        assert baseline["classification"] == "SURVIVED", baseline
        target = snapshot / "src/zero_day" / applied.path
        checker.apply_patch(target, applied.old, applied.new)
        compile(target.read_text(), str(target), "exec")
        mutant = checker.run_tests(
            Path(sys.executable), snapshot, applied.test, tmp_path / (name + "-mutant"), 30,
        )
        assert mutant["classification"] == "KILLED", mutant


def test_memory_evidence_cap_mutants_detect_missing_guards(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    names = (
        "memory-evidence-record-cap-omitted",
        "memory-evidence-source-byte-cap-omitted",
        "memory-evidence-span-quote-cap-omitted",
        "memory-evidence-binding-quote-cap-omitted",
        "memory-evidence-raw-lock-omitted",
    )
    for name in names:
        mutation = next(item for item in checker.MUTATIONS if item.name == name)
        snapshot = tmp_path / name
        checker.copy_snapshot(root, snapshot)
        baseline = checker.run_tests(
            Path(sys.executable), snapshot, mutation.test, tmp_path / (name + "-baseline"), 30,
        )
        assert baseline["classification"] == "SURVIVED", baseline
        target = snapshot / "src/zero_day" / mutation.path
        checker.apply_patch(target, mutation.old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        mutant = checker.run_tests(
            Path(sys.executable), snapshot, mutation.test, tmp_path / (name + "-mutant"), 30,
        )
        assert mutant["classification"] == "KILLED", mutant


def test_expiry_mutants_detect_early_expiry_version_and_stale_parent(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    names = (
        "evidence-expiry-before-deadline-admitted",
        "evidence-expiry-version-ignored",
        "evidence-stale-parent-admitted",
    )
    for name in names:
        mutation = next(item for item in checker.MUTATIONS if item.name == name)
        snapshot = tmp_path / name
        checker.copy_snapshot(root, snapshot)
        baseline = checker.run_tests(
            Path(sys.executable), snapshot, mutation.test, tmp_path / (name + "-baseline"), 30,
        )
        assert baseline["classification"] == "SURVIVED", baseline
        target = snapshot / "src/zero_day" / mutation.path
        checker.apply_patch(target, mutation.old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        mutant = checker.run_tests(
            Path(sys.executable), snapshot, mutation.test, tmp_path / (name + "-mutant"), 30,
        )
        assert mutant["classification"] == "KILLED", mutant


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


def test_source_import_catalog_preserves_original_core_and_adds_closed_detectors(tmp_path):
    import hashlib
    from dataclasses import asdict

    original = json.dumps(
        [asdict(m) for m in checker.MUTATIONS[:18]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(original).hexdigest() == (
        "545e1d8e285aaf691b986d180c41f3350daee89178a1ad178455d8a4ca84ceb1"
    )
    additions = [m for m in checker.MUTATIONS if m.name.startswith("source-import-")]
    assert {m.name for m in additions} == {
        "source-import-probability-bounds-after-float",
        "source-import-flat-guard-omitted",
        "source-import-expected-sha-ignored",
        "source-import-duplicate-key-guard-omitted",
    }
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        snapshot = tmp_path / mutation.name
        checker.copy_snapshot(root, snapshot)
        target = snapshot / "src/zero_day" / mutation.path
        baseline = checker.run_tests(
            Path(sys.executable),
            snapshot,
            mutation.test,
            tmp_path / (mutation.name + "-baseline"),
            30,
        )
        assert baseline["classification"] == "SURVIVED", baseline
        checker.apply_patch(target, mutation.old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        result = checker.run_tests(
            Path(sys.executable),
            snapshot,
            mutation.test,
            tmp_path / (mutation.name + "-mutant"),
            30,
        )
        assert result["classification"] == "KILLED", result


def test_validation_error_detector_is_inconclusive(tmp_path):
    junit = report(
        tmp_path / "validation.xml",
        '<testcase><failure message="ValidationError">invalid contract</failure></testcase>',
    )
    junit.with_suffix(".classes.json").write_text(
        json.dumps(["pydantic_core._pydantic_core.ValidationError"])
    )
    assert checker.classify(1, junit) == "INCONCLUSIVE"


def test_bound_observation_core_catalog_preserves_prior_entries_and_distinguishes(tmp_path):
    import hashlib
    from dataclasses import asdict

    prior = json.dumps([asdict(m) for m in checker.MUTATIONS[:22]],
                       sort_keys=True, separators=(",", ":")).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "a88bf3d0f2c88a71fbcd62f4b34cc046aa442829db093bb3314f14654dd4d6de"
    )
    additions = [m for m in checker.MUTATIONS if m.name.startswith("observation-binding-")]
    assert {m.name for m in additions} == {
        "observation-binding-actual-ack-python-revalidation-omitted",
        "observation-binding-complete-source-span-omitted",
    }
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        snapshot = tmp_path / mutation.name
        checker.copy_snapshot(root, snapshot)
        baseline = checker.run_tests(Path(sys.executable), snapshot, mutation.test,
                                     tmp_path / (mutation.name + "-baseline"), 30)
        assert baseline["classification"] == "SURVIVED", baseline
        target = snapshot / "src/zero_day" / mutation.path
        checker.apply_patch(target, mutation.old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        mutated = checker.run_tests(Path(sys.executable), snapshot, mutation.test,
                                    tmp_path / (mutation.name + "-mutant"), 30)
        assert mutated["classification"] == "KILLED", mutated


def test_source_gate_core_catalog_preserves_prior_and_distinguishes_scope_defects(tmp_path):
    import hashlib
    from dataclasses import asdict

    prior = json.dumps([asdict(m) for m in checker.MUTATIONS[:24]],
                       sort_keys=True, separators=(",", ":")).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "676b14c2e7754a8f301af728e15be573608d1523ee3c021e6e9ec0c4a93b35a2"
    )
    additions = [m for m in checker.MUTATIONS if m.name.startswith("source-gate-")]
    assert {m.name for m in additions} == {
        "source-gate-overlong-schema-admitted",
        "source-gate-binding-reference-database-omitted",
    }
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        snapshot = tmp_path / mutation.name
        checker.copy_snapshot(root, snapshot)
        baseline = checker.run_tests(Path(sys.executable), snapshot, mutation.test,
                                     tmp_path / (mutation.name + "-baseline"), 30)
        assert baseline["classification"] == "SURVIVED", baseline
        target = snapshot / "src/zero_day" / mutation.path
        checker.apply_patch(target, mutation.old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        mutant = checker.run_tests(Path(sys.executable), snapshot, mutation.test,
                                   tmp_path / (mutation.name + "-mutant"), 30)
        assert mutant["classification"] == "KILLED", mutant


def test_durable_admission_core_catalog_preserves_prior_and_detects_defects(tmp_path):
    import hashlib
    from dataclasses import asdict
    from xml.etree import ElementTree

    prior = json.dumps(
        [asdict(m) for m in checker.MUTATIONS[:26]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "cce3a4defa47459ab0df1a8afab0114197331ea64639bd39704cf70ce78feead"
    )
    expected = {
        "durable-admission-capacity-reservation-omitted": {
            "full_count", "full_bytes", "one_byte_short",
        },
        "durable-admission-canonical-receipt-check-omitted": {
            "space", "missing", "duplicate", "hash",
        },
    }
    additions = [m for m in checker.MUTATIONS if m.name.startswith("durable-admission-")]
    assert {m.name for m in additions} == expected.keys()
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        snapshot = tmp_path / mutation.name
        checker.copy_snapshot(root, snapshot)
        baseline_dir = tmp_path / (mutation.name + "-baseline")
        baseline = checker.run_tests(
            Path(sys.executable), snapshot, mutation.test, baseline_dir, 30
        )
        assert baseline["classification"] == "SURVIVED", baseline
        target = snapshot / "src/zero_day" / mutation.path
        checker.apply_patch(target, mutation.old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        evidence = tmp_path / (mutation.name + "-mutant")
        mutant = checker.run_tests(Path(sys.executable), snapshot, mutation.test, evidence, 30)
        assert mutant["classification"] == "KILLED", mutant
        cases = ElementTree.parse(evidence / "junit.xml").iter("testcase")  # noqa: S314
        failed = {case.attrib["name"] for case in cases if case.find("failure") is not None}
        method = mutation.test.split("::")[1]
        assert failed == {f"{method}[{param}]" for param in expected[mutation.name]}


def test_intrinsic_and_startup_catalog_preserves_prior_and_detects_new_guards(tmp_path):
    import hashlib
    from dataclasses import asdict
    from xml.etree import ElementTree

    prior = json.dumps(
        [asdict(m) for m in checker.MUTATIONS[:28]], sort_keys=True, separators=(",", ":")
    ).encode()
    assert hashlib.sha256(prior).hexdigest() == (
        "10bdb4519d5d5e48b6f6b346948edff648adb7b32eb7d3b9e0f12cde4cb23238"
    )
    expected = {
        "intrinsic-current-admission-head-inconsistent-accepted": {
            "earlier", "same-sequence-different-hash",
        },
        "intrinsic-durable-admission-minimum-source-events-ignored": {"1", "64"},
        "intrinsic-guarded-score-clipped-loss-bound-ignored": {"log_loss", "baseline_log_loss"},
        "source-preparation-post-reservation-cutoff-ignored": None,
    }
    assert len(checker.MUTATIONS) == 76
    assert {m.name for m in checker.MUTATIONS[70:74]} == {
        "synth-copied-worker-hash-ignored",
        "synth-final-cutoff-recheck-ignored",
        "evaluator-invalid-field-detail-exposed",
        "evaluator-hostile-forecast-timezone-unfrozen",
    }
    assert len({item.name for item in checker.MUTATIONS[:54]}) == 54
    additions = checker.MUTATIONS[28:32]
    assert {m.name for m in additions} == expected.keys()
    root = Path(__file__).resolve().parents[1]
    for mutation in additions:
        snapshot = tmp_path / mutation.name
        checker.copy_snapshot(root, snapshot)
        baseline = checker.run_tests(
            Path(sys.executable), snapshot, mutation.test,
            tmp_path / (mutation.name + "-baseline"), 30,
        )
        assert baseline["classification"] == "SURVIVED", baseline
        target = snapshot / "src/zero_day" / mutation.path
        checker.apply_patch(target, mutation.old, mutation.new)
        compile(target.read_text(), str(target), "exec")
        evidence = tmp_path / (mutation.name + "-mutant")
        mutant = checker.run_tests(Path(sys.executable), snapshot, mutation.test, evidence, 30)
        assert mutant["classification"] == "KILLED", mutant
        classes = json.loads((evidence / "junit.classes.json").read_text())
        assert classes and set(classes) <= {"builtins.AssertionError", "pytest.fail"}
        cases = ElementTree.parse(evidence / "junit.xml").iter("testcase")  # noqa: S314
        failed = {case.attrib["name"] for case in cases if case.find("failure") is not None}
        method = mutation.test.split("::")[1]
        params = expected[mutation.name]
        assert failed == ({method} if params is None else {f"{method}[{p}]" for p in params})


def test_process_spawn_mutant_is_appended_and_killed(tmp_path: Path) -> None:
    mutation = checker.MUTATIONS[32]
    assert mutation.name == "process-spawn-denial-proof-inverted"
    root = Path(__file__).resolve().parents[1]
    snapshot = tmp_path / mutation.name
    checker.copy_snapshot(root, snapshot)
    baseline = checker.run_tests(
        Path(sys.executable), snapshot, mutation.test, tmp_path / "baseline", 30
    )
    assert baseline["classification"] == "SURVIVED", baseline
    target = snapshot / "src/zero_day" / mutation.path
    checker.apply_patch(target, mutation.old, mutation.new)
    compile(target.read_text(), str(target), "exec")
    mutant = checker.run_tests(
        Path(sys.executable), snapshot, mutation.test, tmp_path / "mutant", 30
    )
    assert mutant["classification"] == "KILLED", mutant


@pytest.mark.parametrize("mutation", checker.MUTATIONS[47:49], ids=lambda item: item.name)
def test_sqlite_schema_mutants_are_detected(tmp_path: Path, mutation) -> None:
    assert len(checker.MUTATIONS) == 76
    assert len({item.name for item in checker.MUTATIONS[:54]}) == 54
    assert {item.name for item in checker.MUTATIONS[47:49]} == {
        "sqlite-ledger-partial-schema-accepted",
        "sqlite-ledger-shape-comparison-omitted",
    }
    root = Path(__file__).resolve().parents[1]
    snapshot = tmp_path / mutation.name
    checker.copy_snapshot(root, snapshot)
    baseline = checker.run_tests(
        Path(sys.executable), snapshot, mutation.test, tmp_path / "baseline", 30
    )
    assert baseline["classification"] == "SURVIVED", baseline
    target = snapshot / "src/zero_day" / mutation.path
    checker.apply_patch(target, mutation.old, mutation.new)
    compile(target.read_text(), str(target), "exec")
    mutant = checker.run_tests(
        Path(sys.executable), snapshot, mutation.test, tmp_path / "mutant", 30
    )
    assert mutant["classification"] == "KILLED", mutant


def test_sports_mutants_extend_the_unchanged_prior_catalog() -> None:
    assert tuple(m.name for m in checker.MUTATIONS[33:38]) == (
        "sports-quote-after-forecast-accepted",
        "sports-event-before-cutoff-accepted",
        "sports-changed-frozen-baseline-accepted",
        "sports-result-before-event-accepted",
        "sports-result-after-controller-time-accepted",
    )
    assert all(m.path == "sports.py" and m.test.startswith("test_sports.py::")
               for m in checker.MUTATIONS[33:38])


def test_sports_source_mutants_are_closed_to_five_dangerous_relaxations() -> None:
    assert tuple(m.name for m in checker.MUTATIONS[38:43]) == (
        "sports-source-duplicate-key-accepted",
        "sports-source-outcome-label-accepted",
        "sports-source-real-marker-accepted",
        "sports-source-byte-hash-forged",
        "sports-source-oversize-accepted",
    )
    assert all(m.path == "sports.py" and m.test.startswith("test_sports.py::")
               for m in checker.MUTATIONS[38:43])


@pytest.mark.parametrize(
    "name",
    ["evaluation-declared-sample-limit-ignored", "evaluation-underreported-sample-limit-ignored"],
)
def test_evaluation_limit_mutants_are_killed_by_named_regressions(
    tmp_path: Path, name: str
) -> None:
    from xml.etree import ElementTree

    assert tuple(m.name for m in checker.MUTATIONS[43:45]) == (
        "evaluation-declared-sample-limit-ignored",
        "evaluation-underreported-sample-limit-ignored",
    )
    mutation = next(m for m in checker.MUTATIONS if m.name == name)
    root = Path(__file__).resolve().parents[1]
    snapshot = tmp_path / name
    checker.copy_snapshot(root, snapshot)
    baseline = checker.run_tests(
        Path(sys.executable), snapshot, mutation.test, tmp_path / "baseline", 30,
    )
    assert baseline["classification"] == "SURVIVED", baseline
    target = snapshot / "src/zero_day" / mutation.path
    checker.apply_patch(target, mutation.old, mutation.new)
    compile(target.read_text(), str(target), "exec")
    evidence = tmp_path / "mutant"
    changed = checker.run_tests(Path(sys.executable), snapshot, mutation.test, evidence, 30)
    assert changed["classification"] == "KILLED", changed
    classes = json.loads((evidence / "junit.classes.json").read_text())
    assert classes and set(classes) <= {"builtins.AssertionError", "pytest.fail"}
    cases = ElementTree.parse(evidence / "junit.xml").iter("testcase")  # noqa: S314
    assert {case.attrib["name"] for case in cases if case.find("failure") is not None} == {
        mutation.test.split("::")[1]
    }


@pytest.mark.parametrize(
    "name",
    ["queue-scalar-preflight-omitted", "queue-incremental-output-cap-omitted"],
)
def test_queue_input_bound_mutants_are_killed_by_named_regressions(
    tmp_path: Path, name: str
) -> None:
    assert tuple(m.name for m in checker.MUTATIONS[45:47]) == (
        "queue-scalar-preflight-omitted",
        "queue-incremental-output-cap-omitted",
    )
    mutation = next(m for m in checker.MUTATIONS if m.name == name)
    root = Path(__file__).resolve().parents[1]
    snapshot = tmp_path / name
    checker.copy_snapshot(root, snapshot)
    baseline = checker.run_tests(
        Path(sys.executable), snapshot, mutation.test, tmp_path / "baseline", 30,
    )
    assert baseline["classification"] == "SURVIVED", baseline
    target = snapshot / "src/zero_day" / mutation.path
    checker.apply_patch(target, mutation.old, mutation.new)
    compile(target.read_text(), str(target), "exec")
    mutant = checker.run_tests(
        Path(sys.executable), snapshot, mutation.test, tmp_path / "mutant", 30,
    )
    assert mutant["classification"] == "KILLED", mutant


@pytest.mark.parametrize("mutation", checker.MUTATIONS[57:60], ids=lambda item: item.name)
def test_local_claim_overlap_mutants_are_killed_by_behavior(
    tmp_path: Path, mutation
) -> None:
    assert tuple(m.name for m in checker.MUTATIONS[57:60]) == (
        "claim-overlap-current-validity-bypassed",
        "claim-overlap-record-version-ignored",
        "claim-overlap-nonmatching-text-admitted",
    )
    assert mutation.path == "local_claim_overlap.py"
    assert mutation.test.startswith("test_local_claim_overlap.py::")
    root = Path(__file__).resolve().parents[1]
    snapshot = tmp_path / mutation.name
    checker.copy_snapshot(root, snapshot)
    baseline = checker.run_tests(
        Path(sys.executable), snapshot, mutation.test, tmp_path / "baseline", 30,
    )
    assert baseline["classification"] == "SURVIVED", baseline
    target = snapshot / "src/zero_day" / mutation.path
    checker.apply_patch(target, mutation.old, mutation.new)
    compile(target.read_text(), str(target), "exec")
    mutant = checker.run_tests(
        Path(sys.executable), snapshot, mutation.test, tmp_path / "mutant", 30,
    )
    assert mutant["classification"] == "KILLED", mutant


@pytest.mark.parametrize("mutation", checker.MUTATIONS[60:63], ids=lambda item: item.name)
def test_new_crossref_and_series_mutants_are_killed_by_behavior(
    tmp_path: Path, mutation
) -> None:
    assert tuple(m.name for m in checker.MUTATIONS[60:63]) == (
        "crossref-own-source-recheck-omitted",
        "sports-series-prior-resolution-ignored",
        "sports-series-receipt-score-count-ignored",
    )
    root = Path(__file__).resolve().parents[1]
    snapshot = tmp_path / mutation.name
    checker.copy_snapshot(root, snapshot)
    baseline = checker.run_tests(
        Path(sys.executable), snapshot, mutation.test, tmp_path / "baseline", 30,
    )
    assert baseline["classification"] == "SURVIVED", baseline
    target = snapshot / "src/zero_day" / mutation.path
    checker.apply_patch(target, mutation.old, mutation.new)
    compile(target.read_text(), str(target), "exec")
    mutant = checker.run_tests(
        Path(sys.executable), snapshot, mutation.test, tmp_path / "mutant", 30,
    )
    assert mutant["classification"] == "KILLED", mutant


@pytest.mark.parametrize("mutation", checker.MUTATIONS[63:65], ids=lambda item: item.name)
def test_advertising_boundary_mutants_are_killed_by_behavior(
    tmp_path: Path, mutation
) -> None:
    assert tuple(m.name for m in checker.MUTATIONS[63:65]) == (
        "advertising-equal-exposure-resolution-admitted",
        "advertising-receipt-score-recomputation-omitted",
    )
    root = Path(__file__).resolve().parents[1]
    snapshot = tmp_path / mutation.name
    checker.copy_snapshot(root, snapshot)
    baseline = checker.run_tests(
        Path(sys.executable), snapshot, mutation.test, tmp_path / "baseline", 30,
    )
    assert baseline["classification"] == "SURVIVED", baseline
    target = snapshot / "src/zero_day" / mutation.path
    checker.apply_patch(target, mutation.old, mutation.new)
    compile(target.read_text(), str(target), "exec")
    mutant = checker.run_tests(
        Path(sys.executable), snapshot, mutation.test, tmp_path / "mutant", 30,
    )
    assert mutant["classification"] == "KILLED", mutant


@pytest.mark.parametrize("mutation", checker.MUTATIONS[65:67], ids=lambda item: item.name)
def test_cross_domain_boundary_mutants_are_killed_by_behavior(
    tmp_path: Path, mutation
) -> None:
    assert tuple(m.name for m in checker.MUTATIONS[65:67]) == (
        "cross-domain-late-source-admitted",
        "cross-domain-selected-offset-relabelled",
    )
    root = Path(__file__).resolve().parents[1]
    snapshot = tmp_path / mutation.name
    checker.copy_snapshot(root, snapshot)
    baseline = checker.run_tests(
        Path(sys.executable), snapshot, mutation.test, tmp_path / "baseline", 30,
    )
    assert baseline["classification"] == "SURVIVED", baseline
    target = snapshot / "src/zero_day" / mutation.path
    checker.apply_patch(target, mutation.old, mutation.new)
    compile(target.read_text(), str(target), "exec")
    mutant = checker.run_tests(
        Path(sys.executable), snapshot, mutation.test, tmp_path / "mutant", 30,
    )
    assert mutant["classification"] == "KILLED", mutant


def test_sports_receipt_score_replay_mutant_is_killed(tmp_path: Path) -> None:
    mutation = next(
        m for m in checker.MUTATIONS if m.name == "sports-series-receipt-score-replay-omitted"
    )
    assert mutation.name == "sports-series-receipt-score-replay-omitted"
    root = Path(__file__).resolve().parents[1]
    snapshot = tmp_path / mutation.name
    checker.copy_snapshot(root, snapshot)
    baseline = checker.run_tests(
        Path(sys.executable), snapshot, mutation.test, tmp_path / "baseline", 30,
    )
    assert baseline["classification"] == "SURVIVED", baseline
    target = snapshot / "src/zero_day" / mutation.path
    checker.apply_patch(target, mutation.old, mutation.new)
    compile(target.read_text(), str(target), "exec")
    mutant = checker.run_tests(
        Path(sys.executable), snapshot, mutation.test, tmp_path / "mutant", 30,
    )
    assert mutant["classification"] == "KILLED", mutant


def test_integrated_transfer_digest_mutant_is_killed(tmp_path: Path) -> None:
    mutation = next(
        m for m in checker.MUTATIONS if m.name == "integrated-transfer-digest-unchecked"
    )
    assert mutation.name == "integrated-transfer-digest-unchecked"
    root = Path(__file__).resolve().parents[1]
    snapshot = tmp_path / mutation.name
    checker.copy_snapshot(root, snapshot)
    baseline = checker.run_tests(
        Path(sys.executable), snapshot, mutation.test, tmp_path / "baseline", 30,
    )
    assert baseline["classification"] == "SURVIVED", baseline
    target = snapshot / "src/zero_day" / mutation.path
    checker.apply_patch(target, mutation.old, mutation.new)
    compile(target.read_text(), str(target), "exec")
    mutant = checker.run_tests(
        Path(sys.executable), snapshot, mutation.test, tmp_path / "mutant", 30,
    )
    assert mutant["classification"] == "KILLED", mutant
