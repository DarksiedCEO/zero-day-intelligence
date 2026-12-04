"""Check pinned selected-PostgreSQL profiles and 44 planted defect receipts."""

import hashlib
import json
import posixpath
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SDK = "/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def git_blob(commit: str, name: str) -> bytes:
    require(len(commit) == 40 and all(c in "0123456789abcdef" for c in commit)
            and not Path(name).is_absolute() and ".." not in Path(name).parts,
            "invalid Git reference")
    return subprocess.run(  # noqa: S603 -- fixed Git and validated object
        ["/usr/bin/git", "show", f"{commit}:{name}"], cwd=ROOT,
        capture_output=True, check=True).stdout


def cases(data: bytes, selected: str | None, killed: bool) -> tuple[int, int]:
    require(len(data) <= 300_000 and b"<!DOCTYPE" not in data and
            b"<!ENTITY" not in data, "unsafe JUnit input")
    root = ET.fromstring(data)  # noqa: S314 -- bounded hashed XML
    tests = list(root.iter("testcase"))
    failures = list(root.iter("failure"))
    require(bool(tests) and not list(root.iter("error")) and
            not list(root.iter("skipped")) and
            (bool(failures) if killed else not failures),
            "JUnit baseline or mutant result differs")
    if selected is not None:
        name = selected.split("::", 1)[1].split("[", 1)[0]
        require(all(test.get("name") == name or
                    str(test.get("name")).startswith(name + "[") for test in tests),
                "selected test differs")
    return len(tests), len(failures)


def verify() -> dict[str, Any]:
    manifest = json.loads((HERE / "manifest.json").read_text())
    commit, tree = manifest["commit"], manifest["tree"]
    actual_tree = subprocess.run(  # noqa: S603 -- fixed Git and checked pin
        ["/usr/bin/git", "rev-parse", f"{commit}^{{tree}}"], cwd=ROOT,
        capture_output=True, text=True, check=True).stdout.strip()
    require(actual_tree == tree, "Git tree differs")
    archive_path = HERE / "raw.zip"
    require(archive_path.stat().st_size == manifest["archive_bytes"] and
            digest(archive_path.read_bytes()) == manifest["archive_sha256"],
            "archive identity differs")
    files = manifest["files"]
    require(len(files) == 452, "raw file inventory differs")
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)) and set(names) == set(files),
                "archive member set differs")
        for name in names:
            require(not Path(name).is_absolute() and ".." not in Path(name).parts
                    and not name.endswith("/"), "unsafe archive member")
            raw = archive.read(name)
            require(len(raw) == files[name]["bytes"] <= 300_000 and
                    digest(raw) == files[name]["sha256"], "raw artifact changed")

        for abi in ("312", "314"):
            prefix = f"profile-{abi}/"
            summary = json.loads(archive.read(prefix + "summary.json"))
            junit = archive.read(prefix + "junit.xml")
            require(summary["state"] == "PASS" and
                    summary["profile"] == "selected-postgres" and
                    summary["profile_version"] == 3 and
                    summary["source"]["commit"] == commit and
                    summary["source"]["tree"] == tree and
                    summary["sdk_option"] == SDK and
                    summary["selected_environment"]["GENESIS_TEST_SDK"] == SDK and
                    summary["tracked_clean_before"] is True and
                    summary["tracked_clean_after"] is True and
                    summary["source_unchanged"] is True and
                    summary["child"]["returncode"] == 0 and
                    summary["child"]["child_reaped"] is True and
                    summary["child"]["forced"] is False and
                    summary["junit"] == {"tests": 287, "failures": 0,
                                         "errors": 0, "skips": 0} and
                    summary["assurance"] == "BUILDER_ONLY_NOT_CERTIFICATION" and
                    cases(junit, None, killed=False) == (287, 0),
                    "source-bound integration result differs")
            for name, expected in summary["artifact_hashes"].items():
                require(digest(archive.read(prefix + name)) == expected,
                        "integration child artifact differs")
            sources = summary["source"]["files"]
            installed = summary["installed"]["files"]
            require(len(sources) >= 100 and len(installed) == 28 and
                    summary["installed"]["editable"] is False and
                    all(installed[name] == sources["src/zero_day/" + name]
                        for name in installed), "installed runtime differs")
            for name, expected in sources.items():
                require(digest(git_blob(commit, name)) == expected,
                        "pinned source blob differs")

        report = json.loads(archive.read("mutation/report.json"))
        lifecycle = json.loads(archive.read("mutation/server/lifecycle.json"))
        require(report["git_identity"] == [commit, tree] and
                report["source_binding"] == "PINNED_CLEAN" and
                report["source_unchanged"] is True and
                report["state"] == "PASSED" and
                report["total"] == report["killed"] == 44 and
                report["lifecycle"] == lifecycle and
                lifecycle["server_started"] is True and
                lifecycle["stopped"] is True and
                lifecycle["faults"] == [],
                "mutation campaign terminal result differs")
        hashes = report["source_hashes"]
        require(len(hashes) >= 100, "mutation source map too small")
        for name, expected in hashes.items():
            require(digest(git_blob(commit, name)) == expected,
                    "mutation subject source differs")
        results = report["results"]
        require(len(results) == 44 and len({row["mutation"]["name"]
                for row in results}) == 44, "mutation roster differs")
        for row in results:
            mutation = row["mutation"]
            name, path, selected = mutation["name"], mutation["path"], mutation["test"]
            source = git_blob(commit, "src/zero_day/" + path)
            test_path = posixpath.normpath("tests/" + selected.split("::", 1)[0])
            require(test_path.startswith(("tests/", "integration/postgres/")),
                    "mutation detector path escapes")
            detector = git_blob(commit, test_path)
            old, new = mutation["old"].encode(), mutation["new"].encode()
            require(old != new and source.count(old) == 1 and
                    row["source_before_sha256"] == digest(source) and
                    row["source_after_sha256"] == digest(source.replace(old, new, 1)) and
                    row["test_sha256"] == digest(detector) and
                    row["patch_sha256"] == digest(json.dumps(
                        mutation, sort_keys=True).encode()) and
                    row["state"] == "KILLED", "mutation patch or detector differs")
            for phase, classification, exit_code in (
                ("baseline", "SURVIVED", 0), ("mutant", "KILLED", 1)
            ):
                receipt = row[phase]
                require(receipt["classification"] == classification and
                        receipt["returncode"] == exit_code and
                        receipt["command"][1:3] == ["-I", "-B"] and
                        any(arg.endswith(selected) for arg in receipt["command"]),
                        "mutation process classification differs")
                prefix = f"mutation/{name}/{phase}/"
                for filename, field in (
                    ("stdout.log", "stdout_sha256"),
                    ("stderr.log", "stderr_sha256"),
                    ("junit.xml", "junit_sha256"),
                    ("junit.classes.json", "exception_classes_sha256"),
                    ("mutation_exception_plugin.py", "exception_plugin_sha256"),
                ):
                    require(digest(archive.read(prefix + filename)) == receipt[field],
                            "mutation process artifact differs")
                test_count, failures = cases(archive.read(prefix + "junit.xml"),
                                             selected, killed=phase == "mutant")
                classes = json.loads(archive.read(prefix + "junit.classes.json"))
                require(test_count >= 1 and len(classes) == failures and all(
                    kind in ("builtins.AssertionError", "pytest.fail") for kind in classes),
                    "mutation exception class differs")
    return {"state": "VERIFIED_SAME_TEAM", "selected_postgres_312": "287_passed",
            "selected_postgres_314": "287_passed", "mutations": "44_of_44_killed",
            "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
