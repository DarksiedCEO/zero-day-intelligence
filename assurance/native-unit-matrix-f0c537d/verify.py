"""Check exact-head native unit matrix and preserve the failed SDK control."""

import hashlib
import json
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


def git_blob(commit: str, path: str) -> bytes:
    require(len(commit) == 40 and all(c in "0123456789abcdef" for c in commit)
            and not Path(path).is_absolute() and ".." not in Path(path).parts,
            "invalid Git reference")
    return subprocess.run(  # noqa: S603 -- fixed Git and validated reference
        ["/usr/bin/git", "show", f"{commit}:{path}"], cwd=ROOT,
        capture_output=True, check=True).stdout


def junit(data: bytes) -> tuple[dict[str, int], list[ET.Element]]:
    require(len(data) < 1_000_000 and b"<!DOCTYPE" not in data and
            b"<!ENTITY" not in data, "unsafe JUnit input")
    suite = next(ET.fromstring(data).iter("testsuite"))  # noqa: S314 -- bounded XML
    counts = {name: int(suite.attrib[name]) for name in
              ("tests", "failures", "errors", "skipped")}
    cases = list(suite.iter("testcase"))
    require(len(cases) == counts["tests"] and
            sum(bool(list(case.iter("failure"))) for case in cases) ==
            counts["failures"], "JUnit case accounting differs")
    return counts, cases


def verify() -> dict[str, Any]:
    manifest = json.loads((HERE / "manifest.json").read_text())
    commit, tree = manifest["commit"], manifest["tree"]
    actual_tree = subprocess.run(  # noqa: S603 -- fixed Git and validated pin
        ["/usr/bin/git", "rev-parse", f"{commit}^{{tree}}"], cwd=ROOT,
        capture_output=True, text=True, check=True).stdout.strip()
    require(actual_tree == tree, "Git tree differs")
    archive_path = HERE / "raw.zip"
    require(archive_path.stat().st_size == manifest["archive_bytes"] and
            digest(archive_path.read_bytes()) == manifest["archive_sha256"],
            "archive identity differs")
    files = manifest["files"]
    require(len(files) == 10, "raw file inventory differs")
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)) and set(names) == set(files),
                "raw archive names differ")
        for name in names:
            require(not Path(name).is_absolute() and ".." not in Path(name).parts
                    and not name.endswith("/"), "unsafe archive path")
            data = archive.read(name)
            require(len(data) == files[name]["bytes"] and
                    digest(data) == files[name]["sha256"], "raw file changed")

        default_counts, failed_cases = junit(archive.read("default-sdk-failed.xml"))
        failures = [case for case in failed_cases if case.find("failure") is not None]
        require(default_counts == {"tests": 1414, "failures": 31,
                                   "errors": 0, "skipped": 0} and
                len(failures) == 31 and all(
                    case.get("classname") == "tests.test_owned_sysv_shm" and
                    "unknown architecture" in (case.findtext("failure") or "")
                    for case in failures), "failed default SDK result differs")
        manual_counts, _ = junit(archive.read("manual-sdk154-passed.xml"))
        require(manual_counts == {"tests": 1414, "failures": 0,
                                  "errors": 0, "skipped": 0},
                "manual SDK-qualified rerun differs")

        for abi in ("312", "314"):
            prefix = f"unit-{abi}/"
            summary = json.loads(archive.read(prefix + "summary.json"))
            counts, _ = junit(archive.read(prefix + "junit.xml"))
            require(summary["state"] == "PASS" and
                    summary["profile"] == "unit" and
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
                    summary["assurance"] == "BUILDER_ONLY_NOT_CERTIFICATION" and
                    counts == {"tests": 1414, "failures": 0,
                               "errors": 0, "skipped": 0} and
                    summary["junit"] == {"tests": 1414, "failures": 0,
                                          "errors": 0, "skips": 0},
                    "source-bound unit result differs")
            for filename, expected in summary["artifact_hashes"].items():
                require(digest(archive.read(prefix + filename)) == expected,
                        "supervisor child artifact differs")
            sources = summary["source"]["files"]
            installed = summary["installed"]["files"]
            require(len(sources) >= 100 and len(installed) == 28 and
                    summary["installed"]["editable"] is False and
                    all(installed[name] == sources["src/zero_day/" + name]
                        for name in installed), "installed source identity differs")
            for name, expected in sources.items():
                require(digest(git_blob(commit, name)) == expected,
                        "pinned source blob differs")
    return {"state": "VERIFIED_SAME_TEAM", "python312": "1414_passed",
            "python314": "1414_passed", "default_sdk": "31_linker_failures_preserved",
            "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
