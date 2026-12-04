"""Check pinned source, unmodified mutation definitions and every raw JUnit result."""

import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def parse(data: bytes) -> Any:
    return json.loads(data)


def git_object(commit: str, name: str) -> bytes:
    require(len(commit) == 40 and all(c in "0123456789abcdef" for c in commit),
            "invalid commit identity")
    require(not Path(name).is_absolute() and ".." not in Path(name).parts,
            "invalid source path")
    result = subprocess.run(  # noqa: S603 -- fixed git and validated revision/path
        ["/usr/bin/git", "show", f"{commit}:{name}"], cwd=ROOT,
        capture_output=True, check=True)
    return result.stdout


def one_case(data: bytes, selector: str, *, killed: bool) -> None:
    require(b"<!DOCTYPE" not in data and b"<!ENTITY" not in data,
            "XML entity declaration forbidden")
    tree = ET.fromstring(data)  # noqa: S314 -- bounded hashed JUnit without declarations
    cases = list(tree.iter("testcase"))
    require(len(cases) == 1 and cases[0].get("name") == selector.split("::", 1)[1],
            "not the exact designated test")
    require(not list(tree.iter("error")) and not list(tree.iter("skipped")),
            "collection error or skip")
    require(len(list(tree.iter("failure"))) == (1 if killed else 0),
            "unexpected deliberate assertion count")


def verify() -> dict[str, object]:
    outer = parse((HERE / "manifest.json").read_bytes())
    catalog_bytes = (HERE / "catalog.json").read_bytes()
    runner_bytes = (HERE / "run.py").read_bytes()
    require(sha(catalog_bytes) == outer["catalog_sha256"] and
            sha(runner_bytes) == outer["harness_sha256"], "runner or catalog differs")
    catalog = parse(catalog_bytes)
    definitions = catalog["mutations"]
    require(len(definitions) == 14 and len({item["name"] for item in definitions}) == 14,
            "expected 14 singular definitions")
    archive_path = HERE / "raw.zip"
    require(archive_path.stat().st_size == outer["archive_bytes"] <= 4_000_000 and
            sha(archive_path.read_bytes()) == outer["archive_sha256"],
            "raw archive identity")
    files = outer["files"]
    require(isinstance(files, dict) and len(files) == 397, "raw file inventory")
    with zipfile.ZipFile(archive_path) as archive:
        names = [item.filename for item in archive.infolist()]
        require(len(names) == len(set(names)) and set(names) == set(files) and
                all(not Path(name).is_absolute() and ".." not in Path(name).parts
                    and not name.endswith("/") for name in names),
                "archive path set")
        for entry in archive.infolist():
            expected = files[entry.filename]
            require(entry.file_size == expected["bytes"] <= 250_000 and
                    sha(archive.read(entry)) == expected["sha256"],
                    "archive member differs")

        def item(name: str) -> Any:
            return parse(archive.read(name))

        report = item("report.json")
        commit, tree = catalog["prepared_pin"], catalog["prepared_tree"]
        require(report["commit"] == commit and report["tree"] == tree and
                report["state"] == "PASSED" and report["source_binding"] == "PINNED_CLEAN"
                and report["source_unchanged"] is True and
                report["harness_sha256"] == sha(runner_bytes) and
                report["catalog_sha256"] == sha(catalog_bytes) and
                report["total"] == report["killed"] == 28,
                "pinned terminal result differs")
        actual_tree = subprocess.run(  # noqa: S603 -- fixed git and validated revision
            ["/usr/bin/git", "rev-parse", f"{commit}^{{tree}}"], cwd=ROOT,
            capture_output=True, text=True, check=True)
        require(actual_tree.stdout.strip() == tree, "Git tree differs")
        before, after = item("source-before.json"), item("source-after.json")
        require(before == after and len(before) >= 100, "source inventory changed")
        for name, expected in before.items():
            require(sha(git_object(commit, name)) == expected, "pinned Git blob differs")
        auditor = git_object(commit, "tools/audit_mission_budget_lab.py")
        tests = git_object(commit, "tests/test_mission_budget_audit.py")
        require(sha(git_object(commit, "tools/mutation_check.py")) ==
                report["canonical_mutation_module_sha256"],
                "canonical classifier or runner differs")
        for lane in ("312", "314"):
            installed = item(f"interpreter-{lane}.json")
            modules = installed["module_files"]
            require(len(modules) == 28 and all(
                before["src/" + name] == value["sha256"]
                for name, value in modules.items()), "regular installed wheel differs")
        results = report["results"]
        require(len(results) == 28, "mutant result count")
        killed = 0
        for lane in ("312", "314"):
            lane_results = [entry for entry in results if entry["lane"] == lane]
            require([entry["mutation"]["name"] for entry in lane_results] ==
                    [definition["name"] for definition in definitions],
                    "mutation order or selection differs")
            for entry, definition in zip(lane_results, definitions, strict=True):
                require(entry["mutation"] == definition and
                        entry["state"] == entry["raw_canonical_classification"] == "KILLED",
                        "mutant was not classified as killed")
                require(definition["old"] != definition["new"] and
                        auditor.count(definition["old"].encode()) == 1 and
                        definition["test"].encode().split(b"::", 1)[1].split(b"[", 1)[0]
                        in tests, "mutation source or test absent")
                mutated = auditor.replace(definition["old"].encode(),
                                          definition["new"].encode(), 1)
                require(entry["target_before_sha256"] == sha(auditor) ==
                        definition["prepared_source_sha256"] and
                        entry["target_after_sha256"] == sha(mutated) and
                        entry["test_sha256"] == sha(tests) ==
                        definition["designated_test_sha256"],
                        "source patch or detector binding differs")
                prefix = f"{lane}/{definition['name']}/"
                require(item(prefix + "record.json") == entry and
                        item(prefix + "patch.json") == definition and
                        sha(archive.read(prefix + "patch.json")) == entry["patch_sha256"],
                        "individual record differs")
                clean = item(prefix + "snapshot-before.json")
                changed = item(prefix + "snapshot-patched.json")
                require(clean == before and
                        [name for name in before if before[name] != changed[name]] ==
                        [definition["path"]] and
                        changed[definition["path"]] == sha(mutated),
                        "snapshot map or singular patch differs")
                for phase, expected_state, expected_exit in (
                    ("baseline", "SURVIVED", 0), ("mutant", "KILLED", 1)
                ):
                    receipt = entry[phase]
                    require(receipt["classification"] == expected_state and
                            receipt["returncode"] == expected_exit and
                            receipt["command"][1:3] == ["-I", "-B"] and
                            any(argument.endswith(definition["test"])
                                for argument in receipt["command"]),
                            "actual process classification differs")
                    for filename, field in (
                        ("stdout.log", "stdout_sha256"),
                        ("stderr.log", "stderr_sha256"),
                        ("junit.xml", "junit_sha256"),
                        ("junit.classes.json", "exception_classes_sha256"),
                        ("mutation_exception_plugin.py", "exception_plugin_sha256"),
                    ):
                        require(sha(archive.read(prefix + phase + "/" + filename)) ==
                                receipt[field], "process output digest differs")
                    one_case(archive.read(prefix + phase + "/junit.xml"),
                             definition["test"], killed=phase == "mutant")
                    classes = item(prefix + phase + "/junit.classes.json")
                    require(classes in (["builtins.AssertionError"], ["pytest.fail"])
                            if phase == "mutant" else classes == [],
                            "unaccepted failure class")
                killed += 1
    return {"state": "REPRODUCED_SAME_TEAM", "mutations": killed,
            "clean_baselines": killed, "python_lanes": 2,
            "qualification": "HELD", "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
