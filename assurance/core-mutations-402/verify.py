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
    archive_path = HERE / "raw.zip"
    require(
        archive_path.stat().st_size == outer["archive_bytes"] <= 2_000_000
        and sha(archive_path.read_bytes()) == outer["archive_sha256"],
        "archive identity",
    )
    files = outer["files"]
    require(isinstance(files, dict) and len(files) == 331, "raw file inventory")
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
            and report["total"] == report["killed"] == 33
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
            len(results) == 33 and len({item["mutation"]["name"] for item in results}) == 33,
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
    restricted = outer["restricted_attempt"]
    prior_path = HERE / "restricted.zip"
    require(
        prior_path.stat().st_size == restricted["archive_bytes"] <= 100_000
        and sha(prior_path.read_bytes()) == restricted["archive_sha256"],
        "restricted attempt archive changed",
    )
    with zipfile.ZipFile(prior_path) as prior:
        require(
            set(prior.namelist()) == set(restricted["files"]) and len(prior.namelist()) == 7,
            "restricted attempt inventory changed",
        )
        for name, claim in restricted["files"].items():
            body = prior.read(name)
            require(
                len(body) == claim["bytes"] <= 250_000 and sha(body) == claim["sha256"],
                "restricted attempt member changed",
            )
        failed = parse(prior.read("report.json"))
        require(
            failed["git_base_identity"] == {"commit": commit, "tree": tree}
            and failed["total"] == 33
            and failed["killed"] == 31
            and {
                item["mutation"]["name"]
                for item in failed["results"]
                if item["state"] == "INCONCLUSIVE"
            }
            == {
                "explicit-process-info-deny-removed",
                "process-spawn-denial-proof-inverted",
            },
            "restricted attempt disposition changed",
        )
        for name in ("explicit-process-info-deny-removed", "process-spawn-denial-proof-inverted"):
            require(
                b"sandbox_apply: Operation not permitted"
                in prior.read(name + "/baseline/junit.xml"),
                "native sandbox baseline failure differs",
            )
    return {
        "state": "VERIFIED_SAME_TEAM",
        "clean_baselines": 33,
        "killed": 33,
        "certification": "HELD",
    }


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
