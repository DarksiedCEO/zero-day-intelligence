"""A local receipt inventory cannot promote same-team builder evidence."""

import hashlib
import importlib.util
import json
import sys
from dataclasses import asdict, replace
from pathlib import Path
from types import SimpleNamespace

import pytest


def load():
    tools = Path(__file__).resolve().parents[1] / "tools"
    sys.path.insert(0, str(tools))
    spec = importlib.util.spec_from_file_location(
        "qualification_readiness", tools / "qualification_readiness.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True) + "\n")


def fixture(tmp_path: Path, monkeypatch):
    module = load()
    root = tmp_path / "subject"
    (root / "artifacts").mkdir(parents=True)
    (root / "pyproject.toml").write_text("[project]\nname = 'fixture'\n")
    identity = ("a" * 40, "b" * 40)
    monkeypatch.setattr(module, "git_identity", lambda _root: identity)
    source_hashes = {"pyproject.toml": sha((root / "pyproject.toml").read_bytes())}
    mutation = module.PG_MUTATIONS[0]
    monkeypatch.setattr(module, "CORE_MUTATIONS", (mutation,))
    monkeypatch.setattr(module, "PG_MUTATIONS", (mutation,))
    passed = b'<testsuite tests="1" failures="0" errors="0" skipped="0">' \
        b'<testcase classname="x" name="y"/></testsuite>'
    failed = (
        b'<testsuite tests="1" failures="1" errors="0" skipped="0">'
        b'<testcase classname="x" name="y"><failure message="detected"/>'
        b'</testcase></testsuite>'
    )
    dirs = []
    for name, profile in (("unit312", "unit"), ("unit314", "unit"),
                          ("pg312", "selected-postgres"), ("pg314", "selected-postgres")):
        directory = root / "artifacts" / name
        directory.mkdir()
        count = module.MIN_NATIVE_CASES[profile]
        native_junit = (
            f'<testsuite tests="{count}" failures="0" errors="0" skipped="0">'
            + "".join(f'<testcase classname="x" name="n{index}"/>' for index in range(count))
            + "</testsuite>"
        ).encode()
        for filename, data in (("stdout.log", b"1 passed\n"),
                               ("stderr.log", b""), ("junit.xml", native_junit)):
            (directory / filename).write_bytes(data)
        selectors = list(module.PROFILES[profile])
        write_json(directory / "summary.json", {
            "state": "PASS", "profile": profile,
            "profile_version": module.PROFILE_VERSION, "selectors": selectors,
            "source": {"commit": identity[0], "tree": identity[1], "files": source_hashes,
                       "python": "3.12.14" if name.endswith("312") else "3.14.4"},
            "tracked_clean_before": True, "tracked_clean_after": True,
            "source_unchanged": True, "child": {"returncode": 0, "timed_out": False},
            "pytest_argv": [
                "/fixture/python", "-I", "-m", "pytest", *selectors,
                "-q", "-p", "no:cacheprovider", "-c", str(root / "pyproject.toml"),
                "--confcutdir=" + str(root), "--junitxml=" + str(directory / "junit.xml"),
            ],
            "junit": {"tests": count, "failures": 0, "errors": 0, "skips": 0},
            "artifact_hashes": {
                filename: sha((directory / filename).read_bytes())
                for filename in ("stdout.log", "stderr.log", "junit.xml")
            },
        })
        dirs.append(directory)
    for name, postgres in (("core", False), ("postgres", True)):
        directory = root / "artifacts" / name
        phases = {}
        for phase, data in (("baseline", passed), ("mutant", failed)):
            folder = directory / mutation.name / phase
            folder.mkdir(parents=True)
            contents = {
                "stdout.log": b"output\n", "stderr.log": b"",
                "mutation_exception_plugin.py": b"# plugin\n",
                "junit.classes.json": b"[]\n", "junit.xml": data,
            }
            for filename, body in contents.items():
                (folder / filename).write_bytes(body)
            phases[phase] = {
                "classification": "SURVIVED" if phase == "baseline" else "KILLED",
                "returncode": 0 if phase == "baseline" else 1,
                "stdout_sha256": sha(contents["stdout.log"]),
                "stderr_sha256": sha(contents["stderr.log"]),
                "exception_plugin_sha256": sha(contents["mutation_exception_plugin.py"]),
                "exception_classes_sha256": sha(contents["junit.classes.json"]),
                "junit_sha256": sha(data),
            }
        report = {
            "source_binding": "PINNED_CLEAN", "source_unchanged": True,
            "source_hashes": source_hashes, "killed": 1, "total": 1,
            "results": [{
                "state": "KILLED", "mutation": asdict(mutation),
                "baseline": phases["baseline"], "mutant": phases["mutant"],
            }],
        }
        if postgres:
            report.update({"git_identity": list(identity), "state": "PASSED",
                           "lifecycle": {"stopped": True}})
        else:
            report["git_base_identity"] = {"commit": identity[0], "tree": identity[1]}
        write_json(directory / "report.json", report)
        dirs.append(directory)
    return module, root, dirs


def test_consistent_builder_records_still_hold_qualification(tmp_path, monkeypatch):
    module, root, paths = fixture(tmp_path, monkeypatch)
    report = module.readiness(root, *paths)
    assert report["state"] == "LOCAL_BUILDER_EVIDENCE_CONSISTENT"
    assert report["qualification"] == "HELD"
    assert report["production"] == "NOT_CERTIFIED"
    assert set(report["external_gates"].values()) == {"HELD"}
    assert report["checks"]["unit_python312"]["tests"] == 1000
    assert report["checks"]["postgres_mutations"]["killed"] == 1


def test_resolved_mutation_anchor_retains_catalog_binding(tmp_path, monkeypatch):
    module, root, paths = fixture(tmp_path, monkeypatch)
    catalog_entry = module.CORE_MUTATIONS[0]
    resolved = replace(catalog_entry, old="resolved source anchor")
    monkeypatch.setattr(module, "current_mutation", lambda item: resolved)
    report_path = paths[4] / "report.json"
    report = json.loads(report_path.read_text())
    report["results"][0]["mutation"] = asdict(resolved)
    report["results"][0]["catalog_mutation"] = asdict(catalog_entry)
    write_json(report_path, report)
    assert module.readiness(root, *paths)["checks"]["core_mutations"]["killed"] == 1
    del report["results"][0]["catalog_mutation"]
    write_json(report_path, report)
    with pytest.raises(module.ReadinessDenied):
        module.readiness(root, *paths)


def test_counterfeit_junit_rehashed_outer_receipt_is_denied(tmp_path, monkeypatch):
    module, root, paths = fixture(tmp_path, monkeypatch)
    summary_path = paths[0] / "summary.json"
    summary = json.loads(summary_path.read_text())
    bad = (
        b'<testsuite tests="1" failures="1"><testcase classname="x" name="y">'
        b'<failure/></testcase></testsuite>'
    )
    (paths[0] / "junit.xml").write_bytes(bad)
    summary["artifact_hashes"]["junit.xml"] = sha(bad)
    write_json(summary_path, summary)
    with pytest.raises(module.ReadinessDenied):
        module.readiness(root, *paths)


def test_rehashed_skipped_native_case_is_denied(tmp_path, monkeypatch):
    module, root, paths = fixture(tmp_path, monkeypatch)
    summary_path = paths[0] / "summary.json"
    summary = json.loads(summary_path.read_text())
    skipped = (
        b'<testsuite tests="1" failures="0" errors="0" skipped="1">'
        b'<testcase classname="x" name="y"><skipped/></testcase></testsuite>'
    )
    (paths[0] / "junit.xml").write_bytes(skipped)
    summary["artifact_hashes"]["junit.xml"] = sha(skipped)
    summary["junit"]["skips"] = 1
    write_json(summary_path, summary)
    with pytest.raises(module.ReadinessDenied):
        module.readiness(root, *paths)


def test_wrong_revision_and_empty_test_inventory_are_denied(tmp_path, monkeypatch):
    module, root, paths = fixture(tmp_path, monkeypatch)
    summary_path = paths[1] / "summary.json"
    summary = json.loads(summary_path.read_text())
    summary["source"]["commit"] = "c" * 40
    write_json(summary_path, summary)
    with pytest.raises(module.ReadinessDenied):
        module.readiness(root, *paths)
    summary["source"]["commit"] = "a" * 40
    summary["junit"]["tests"] = 0
    write_json(summary_path, summary)
    with pytest.raises(module.ReadinessDenied):
        module.readiness(root, *paths)


def test_subset_profile_command_is_denied_despite_passing_cases(tmp_path, monkeypatch):
    module, root, paths = fixture(tmp_path, monkeypatch)
    summary_path = paths[2] / "summary.json"
    summary = json.loads(summary_path.read_text())
    summary["selectors"] = summary["selectors"][:1]
    summary["pytest_argv"] = (
        summary["pytest_argv"][:4] + summary["selectors"]
        + summary["pytest_argv"][4 + len(module.PROFILES["selected-postgres"]):]
    )
    write_json(summary_path, summary)
    with pytest.raises(module.ReadinessDenied):
        module.readiness(root, *paths)


def test_zero_mutants_and_qualification_promotion_are_denied(tmp_path, monkeypatch):
    module, root, paths = fixture(tmp_path, monkeypatch)
    report_path = paths[4] / "report.json"
    report = json.loads(report_path.read_text())
    report.update({"total": 0, "killed": 0, "results": []})
    write_json(report_path, report)
    with pytest.raises(module.ReadinessDenied):
        module.readiness(root, *paths)
    monkeypatch.setattr(module, "primitive_registry", lambda: tuple(
        SimpleNamespace(qualification="QUALIFIED") for _ in range(5)
    ))
    with pytest.raises(module.ReadinessDenied):
        module.readiness(root, *paths)


def test_reused_interpreter_and_counterfeit_mutant_are_denied(tmp_path, monkeypatch):
    module, root, paths = fixture(tmp_path, monkeypatch)
    reused = paths.copy()
    reused[1] = paths[0]
    with pytest.raises(module.ReadinessDenied):
        module.readiness(root, *reused)
    name = module.CORE_MUTATIONS[0].name
    mutant_junit = paths[4] / name / "mutant" / "junit.xml"
    clean = (paths[4] / name / "baseline" / "junit.xml").read_bytes()
    mutant_junit.write_bytes(clean)
    report_path = paths[4] / "report.json"
    report = json.loads(report_path.read_text())
    report["results"][0]["mutant"]["junit_sha256"] = sha(clean)
    write_json(report_path, report)
    with pytest.raises(module.ReadinessDenied):
        module.readiness(root, *paths)


def test_omitted_catalog_control_and_tampered_stdout_are_denied(tmp_path, monkeypatch):
    module, root, paths = fixture(tmp_path, monkeypatch)
    extra = replace(module.CORE_MUTATIONS[0], name="omitted-guard")
    monkeypatch.setattr(module, "CORE_MUTATIONS", (*module.CORE_MUTATIONS, extra))
    with pytest.raises(module.ReadinessDenied):
        module.readiness(root, *paths)
    monkeypatch.setattr(module, "CORE_MUTATIONS", module.CORE_MUTATIONS[:1])
    name = module.CORE_MUTATIONS[0].name
    (paths[4] / name / "baseline" / "stdout.log").write_bytes(b"forged output\n")
    with pytest.raises(module.ReadinessDenied):
        module.readiness(root, *paths)


def test_mutation_receipt_symlink_is_denied(tmp_path, monkeypatch):
    module, root, paths = fixture(tmp_path, monkeypatch)
    name = module.CORE_MUTATIONS[0].name
    baseline = paths[4] / name / "baseline"
    original = baseline / "junit.xml"
    copy = baseline / "junit-copy.xml"
    original.rename(copy)
    original.symlink_to(copy)
    with pytest.raises(module.ReadinessDenied):
        module.readiness(root, *paths)
