"""Check the clean-pin core mutation run against Git and original process output."""

import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMMIT = "645e951bc5112adf5669d085b14c22c820c82ad4"
TREE = "a754f61c055ca8b023858ca9dfa966aa3c54e76d"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def parse(data: bytes) -> Any:
    return json.loads(data)


def git_object(commit: str, name: str) -> bytes:
    require(
        len(commit) == 40
        and all(c in "0123456789abcdef" for c in commit)
        and not Path(name).is_absolute()
        and ".." not in Path(name).parts,
        "invalid Git object reference",
    )
    return subprocess.run(  # noqa: S603 -- fixed git with validated object reference
        ["/usr/bin/git", "show", f"{commit}:{name}"], cwd=ROOT, capture_output=True, check=True
    ).stdout


def selected_cases(data: bytes, test: str, killed: bool) -> int:
    require(
        len(data) <= 100_000 and b"<!DOCTYPE" not in data and b"<!ENTITY" not in data,
        "unsafe JUnit structure",
    )
    tree = ET.fromstring(data)  # noqa: S314 -- bounded hashed JUnit, no declarations
    cases = list(tree.iter("testcase"))
    selected = test.split("::", 1)[1].split("[", 1)[0]
    failures = list(tree.iter("failure"))
    require(
        bool(cases)
        and all(
            case.get("name") == selected or str(case.get("name")).startswith(selected + "[")
            for case in cases
        )
        and not list(tree.iter("error"))
        and not list(tree.iter("skipped"))
        and (bool(failures) if killed else not failures),
        "baseline or mutant test result differs",
    )
    return len(failures)


def verify() -> dict[str, object]:
    outer = parse((HERE / "manifest.json").read_bytes())
    require(outer["commit"] == COMMIT and outer["tree"] == TREE, "producer pin differs")
    archive_path = HERE / "raw.zip"
    require(
        archive_path.stat().st_size == outer["archive_bytes"] <= 2_000_000
        and sha(archive_path.read_bytes()) == outer["archive_sha256"],
        "archive identity",
    )
    files = outer["files"]
    require(isinstance(files, dict) and len(files) == 431, "raw file inventory")
    with zipfile.ZipFile(archive_path) as archive:
        names = [entry.filename for entry in archive.infolist()]
        require(
            len(names) == len(set(names))
            and set(names) == set(files)
            and all(
                not Path(name).is_absolute()
                and ".." not in Path(name).parts
                and not name.endswith("/")
                for name in names
            ),
            "archive member set",
        )
        for entry in archive.infolist():
            expected = files[entry.filename]
            require(
                entry.file_size == expected["bytes"] <= 250_000
                and sha(archive.read(entry)) == expected["sha256"],
                "raw member changed",
            )
        report = parse(archive.read("report.json"))
        commit, tree = outer["commit"], outer["tree"]
        require(
            report["git_base_identity"] == {"commit": commit, "tree": tree}
            and report["source_binding"] == "PINNED_CLEAN"
            and report["source_unchanged"] is True
            and report["total"] == report["killed"] == 43
            and report["original_mutations"] == {"killed": 13, "total": 13},
            "terminal mutation claim differs",
        )
        actual_tree = subprocess.run(  # noqa: S603 -- fixed git and validated revision
            ["/usr/bin/git", "rev-parse", f"{commit}^{{tree}}"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        require(
            actual_tree.stdout.strip() == tree
            and sha(git_object(commit, "tools/mutation_check.py")) == report["tool_sha256"],
            "source tree or harness differs",
        )
        hashes = report["source_hashes"]
        require(len(hashes) >= 100, "source map too small")
        for name, expected in hashes.items():
            require(sha(git_object(commit, name)) == expected, "Git source blob differs")
        results = report["results"]
        require(
            len(results) == 43 and len({item["mutation"]["name"] for item in results}) == 43,
            "mutation roster changed",
        )
        for item in results:
            mutation = item["mutation"]
            name, path, selector = mutation["name"], mutation["path"], mutation["test"]
            source = git_object(commit, "src/zero_day/" + path)
            detector = git_object(commit, "tests/" + selector.split("::", 1)[0])
            old, new = mutation["old"].encode(), mutation["new"].encode()
            require(
                old != new
                and source.count(old) == 1
                and item["source_before_sha256"] == sha(source)
                and item["source_after_sha256"] == sha(source.replace(old, new, 1))
                and item["test_sha256"] == sha(detector)
                and item["patch_sha256"] == sha(json.dumps(mutation, sort_keys=True).encode()),
                "mutant patch or detector differs",
            )
            require(item["state"] == "KILLED", "mutant not killed")
            for phase, expected_state, expected_exit in (
                ("baseline", "SURVIVED", 0),
                ("mutant", "KILLED", 1),
            ):
                receipt = item[phase]
                require(
                    receipt["classification"] == expected_state
                    and receipt["returncode"] == expected_exit
                    and receipt["command"][1:3] == ["-I", "-B"]
                    and any(arg.endswith(selector) for arg in receipt["command"]),
                    "process classification or command differs",
                )
                prefix = name + "/" + phase + "/"
                for filename, field in (
                    ("stdout.log", "stdout_sha256"),
                    ("stderr.log", "stderr_sha256"),
                    ("junit.xml", "junit_sha256"),
                    ("junit.classes.json", "exception_classes_sha256"),
                    ("mutation_exception_plugin.py", "exception_plugin_sha256"),
                ):
                    require(
                        sha(archive.read(prefix + filename)) == receipt[field],
                        "process output differs",
                    )
                failure_count = selected_cases(
                    archive.read(prefix + "junit.xml"), selector, killed=phase == "mutant"
                )
                classes = parse(archive.read(prefix + "junit.classes.json"))
                require(
                    len(classes) == failure_count
                    and all(kind in ("builtins.AssertionError", "pytest.fail") for kind in classes),
                    "unaccepted exception class",
                )
    failed_bytes = (HERE / "failed-report.json").read_bytes()
    require(len(failed_bytes) == outer["failed_report_bytes"] <= 250_000
            and sha(failed_bytes) == outer["failed_report_sha256"],
            "failed attempt identity differs")
    failed = parse(failed_bytes)
    require(failed["git_base_identity"] == {
                "commit": "8216127cabe65ed849b41938d4d3cf02343127eb",
                "tree": "6a6108f3025cb63c8cd5e468b20a5c01fd1a2219",
            }
            and failed["source_binding"] == "PINNED_CLEAN"
            and failed["source_unchanged"] is True
            and failed["total"] == 43 and failed["killed"] == 42
            and [x["mutation"]["name"] for x in failed["results"]
                 if x["state"] != "KILLED"] == ["sports-source-oversize-accepted"]
            and sha(git_object(
                "8216127cabe65ed849b41938d4d3cf02343127eb",
                "tools/mutation_check.py",
            )) == failed["tool_sha256"],
            "failed attempt was hidden or rebound")
    return {
        "state": "VERIFIED_SAME_TEAM",
        "clean_baselines": 43,
        "killed": 43,
        "certification": "HELD",
    }


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
