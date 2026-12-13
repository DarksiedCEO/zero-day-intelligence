"""Check both retained 07d selected PostgreSQL profile receipts."""

import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SDK = "/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk"
SELECTORS = ['integration/postgres/test_source_bound_discovery.py', 'integration/postgres/test_source_evaluation.py', 'integration/postgres/test_durable_source_gate.py', 'integration/postgres/test_source_gate.py', 'integration/postgres/test_local_claim_overlap.py', 'integration/postgres/test_forecast_book.py', 'integration/postgres/test_sports.py', 'integration/postgres/test_observation_binding.py', 'integration/postgres/test_domain_case_binding.py', 'integration/postgres/test_durable_domain_manifest.py', 'integration/postgres/test_durable_domain_gate.py', 'integration/postgres/test_postgres_mission_grant.py', 'integration/postgres/test_postgres_domain_admission.py', 'integration/postgres/test_source_import.py', 'integration/postgres/test_evidence.py', 'integration/postgres/test_persistence_ack.py', 'integration/postgres/test_source_controller.py', 'integration/postgres/test_preparation_dispatch.py', 'integration/postgres/test_completion_dispatch.py', 'integration/postgres/test_dispatch_workflow.py', 'integration/postgres/test_dispatch_reconciliation.py', 'integration/postgres/test_ledger.py', 'integration/postgres/test_ledger_read_limits.py', 'integration/postgres/test_queue.py', 'integration/postgres/test_source_completion.py']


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
    expected = {f"{abi}/{name}" for abi in ("312", "314") for name in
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
            root = ET.fromstring(xml)  # noqa: S314 -- bounded XML
            suites = list(root.iter("testsuite"))
            require(len(suites) == 1, "JUnit suite inventory differs")
            suite = suites[0]
            counts = {key: int(suite.attrib[key]) for key in
                      ("tests", "failures", "errors", "skipped")}
            cases = list(suite.iter("testcase"))
            require(counts == {"tests": 558, "failures": 0, "errors": 0, "skipped": 0}
                    and len(cases) == 558, "JUnit accounting differs")
            require(not any(node.tag in {"failure", "error", "skipped"}
                            for node in root.iter()), "JUnit case outcome differs")
            require(summary["state"] == "PASS"
                    and summary["profile"] == "selected-postgres"
                    and summary["profile_version"] == 15
                    and summary["selectors"] == SELECTORS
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
                    and summary["junit"] == {"tests": 558, "failures": 0,
                                             "errors": 0, "skips": 0}
                    and summary["assurance"] == "BUILDER_ONLY_NOT_CERTIFICATION",
                    "source-bound integration result differs")
            for name, expected_digest in summary["artifact_hashes"].items():
                require(digest(archive.read(prefix + name)) == expected_digest,
                        "child artifact differs from supervisor hash")
            sources = summary["source"]["files"]
            installed = summary["installed"]["files"]
            require(len(sources) >= 100 and len(installed) == 44 and
                    summary["installed"]["editable"] is False and
                    all(installed[name] == sources["src/zero_day/" + name]
                        for name in installed), "installed source differs")
            for name, expected_digest in sources.items():
                require(digest(git_blob(commit, name)) == expected_digest,
                        "source blob differs from pinned Git")
    return {"state": "VERIFIED_SAME_TEAM", "commit": commit,
            "python312": "558_passed", "python314": "558_passed",
            "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
