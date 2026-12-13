"""Check both retained current installed-wheel-gated full native unit profile receipts."""

import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SDK = "/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(value: bool, message: str) -> None:
    if not value:
        raise ValueError(message)


def git_blob(commit: str, path: str) -> bytes:
    require(len(commit) == 40 and all(c in "0123456789abcdef" for c in commit)
            and not Path(path).is_absolute() and ".." not in Path(path).parts,
            "invalid Git reference")
    return subprocess.run(  # noqa: S603 -- fixed local Git with validated reference
        ["/usr/bin/git", "show", f"{commit}:{path}"], cwd=ROOT,
        capture_output=True, check=True,
    ).stdout


def verify() -> dict[str, object]:
    manifest = json.loads((HERE / "manifest.json").read_text())
    commit, tree = manifest["commit"], manifest["tree"]
    require(len(tree) == 40 and all(c in "0123456789abcdef" for c in tree),
            "invalid tree")
    actual_tree = subprocess.run(  # noqa: S603 -- fixed local Git with validated pin
        ["/usr/bin/git", "rev-parse", f"{commit}^{{tree}}"], cwd=ROOT,
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    require(actual_tree == tree, "Git tree differs")
    raw = (HERE / "raw.zip").read_bytes()
    require(len(raw) == manifest["archive_bytes"] and
            digest(raw) == manifest["archive_sha256"], "archive changed")
    files = manifest["files"]
    expected = {f"{abi}/{name}" for abi in ("312", "314", "failed-314") for name in
                ("summary.json", "junit.xml", "stdout.log", "stderr.log")}
    require(set(files) == expected, "raw inventory changed")
    with zipfile.ZipFile(HERE / "raw.zip") as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)) and set(names) == expected,
                "archive inventory changed")
        for name in names:
            data = archive.read(name)
            require(len(data) == files[name]["bytes"] and
                    digest(data) == files[name]["sha256"], "raw file changed")
        for abi in ("312", "314"):
            prefix = f"{abi}/"
            summary = json.loads(archive.read(prefix + "summary.json"))
            xml = archive.read(prefix + "junit.xml")
            require(len(xml) < 1_000_000 and b"<!DOCTYPE" not in xml and
                    b"<!ENTITY" not in xml, "unsafe JUnit")
            suite = next(ET.fromstring(xml).iter("testsuite"))  # noqa: S314 -- bounded XML
            counts = {key: int(suite.attrib[key]) for key in
                      ("tests", "failures", "errors", "skipped")}
            cases = list(suite.iter("testcase"))
            require(counts == {"tests": 1600, "failures": 0, "errors": 0, "skipped": 0}
                    and len(cases) == 1600, "JUnit accounting differs")
            require(summary["state"] == "PASS"
                    and summary["profile"] == "unit"
                    and summary["profile_version"] == 9
                    and summary["selectors"] == ["tests"]
                    and summary["source"]["commit"] == commit
                    and summary["source"]["tree"] == tree
                    and summary["sdk_option"] == SDK
                    and summary["selected_environment"]["GENESIS_TEST_SDK"] == SDK
                    and summary["tracked_clean_before"] is True
                    and summary["tracked_clean_after"] is True
                    and summary["source_unchanged"] is True
                    and summary["child"]["returncode"] == 0
                    and summary["child"]["child_reaped"] is True
                    and summary["child"]["forced"] is False
                    and summary["junit"] == {"tests": 1600, "failures": 0,
                                             "errors": 0, "skips": 0}
                    and summary["assurance"] == "BUILDER_ONLY_NOT_CERTIFICATION",
                    "source-bound integration result differs")
            for name, expected_digest in summary["artifact_hashes"].items():
                require(digest(archive.read(prefix + name)) == expected_digest,
                        "child artifact differs from supervisor hash")
            sources = summary["source"]["files"]
            installed = summary["installed"]["files"]
            require(len(sources) >= 100 and len(installed) == 32 and
                    summary["installed"]["editable"] is False and
                    all(installed[name] == sources["src/zero_day/" + name]
                        for name in installed), "installed source differs")
            for name, expected_digest in sources.items():
                require(digest(git_blob(commit, name)) == expected_digest,
                        "source blob differs from pinned Git")
        failed = json.loads(archive.read("failed-314/summary.json"))
        successful = json.loads(archive.read("314/summary.json"))
        xml = archive.read("failed-314/junit.xml")
        require(len(xml) < 1_000_000 and b"<!DOCTYPE" not in xml and
                b"<!ENTITY" not in xml, "unsafe failed JUnit")
        suite = next(ET.fromstring(xml).iter("testsuite"))  # noqa: S314 -- bounded XML
        counts = {key: int(suite.attrib[key]) for key in
                  ("tests", "failures", "errors", "skipped")}
        cases = list(suite.iter("testcase"))
        failures = [(case, case.find("failure")) for case in cases
                    if case.find("failure") is not None]
        require(counts == {"tests": 1600, "failures": 1, "errors": 0, "skipped": 0}
                and len(cases) == 1600 and len(failures) == 1
                and failures[0][0].get("classname") == "tests.test_owned_sysv_shm"
                and failures[0][0].get("name") ==
                    "test_private_key_is_rejected_before_any_ipc_syscall"
                and "subprocess.TimeoutExpired" in
                    str(failures[0][1].get("message")),
                "initial failed unit attempt differs")
        require(failed["state"] == "FAILED"
                and failed["profile"] == "unit"
                and failed["profile_version"] == 9
                and failed["selectors"] == ["tests"]
                and failed["source"] == successful["source"]
                and failed["installed"] == successful["installed"]
                and failed["selected_environment"] == successful["selected_environment"]
                and failed["sdk_option"] == SDK
                and failed["tracked_clean_before"] is True
                and failed["tracked_clean_after"] is True
                and failed["source_unchanged"] is True
                and failed["child"]["returncode"] == 1
                and failed["child"]["child_reaped"] is True
                and failed["child"]["forced"] is False
                and failed["junit"] == {"tests": 1600, "failures": 1,
                                        "errors": 0, "skips": 0}
                and failed["assurance"] == "BUILDER_ONLY_NOT_CERTIFICATION",
                "initial failed supervisor receipt differs")
        for name, expected_digest in failed["artifact_hashes"].items():
            require(digest(archive.read("failed-314/" + name)) == expected_digest,
                    "initial failed artifact differs")
    return {"state": "VERIFIED_SAME_TEAM", "commit": commit,
            "python312": "1600_passed", "python314": "1600_passed",
            "python314_first_attempt": "1_timeout_failure_retained",
            "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
