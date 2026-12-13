"""Check local builder receipts before an independent Block 20 handoff.

This reads existing artifacts only. A producer controlling the host can forge
all of them; the result never qualifies an agent or certifies a release.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path, PurePosixPath
from typing import Any, cast

from audit_laboratory_evidence import AuditError, junit, parse_json
from mutation_check import MUTATIONS as CORE_MUTATIONS
from mutation_check import current_mutation
from postgres_mutation_check import MUTATIONS as PG_MUTATIONS
from verify_laboratory import PROFILE_VERSION, PROFILES

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from zero_day.registry import primitive_registry, registry_digest  # noqa: E402

HEX40 = re.compile(r"[0-9a-f]{40}\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,127}\Z")
MAX_JSON = 32 * 1024 * 1024
MAX_FILE = 16 * 1024 * 1024
MAX_MUTANTS = 512
MIN_NATIVE_CASES = {"unit": 1000, "selected-postgres": 300}


class ReadinessDenied(ValueError):
    """A local receipt is missing, inconsistent or insufficient."""


def require(condition: object) -> None:
    if not condition:
        raise ReadinessDenied("local qualification-readiness evidence is insufficient")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_file(path: Path, *, limit: int = MAX_FILE) -> bytes:
    require(path.is_file() and path.resolve(strict=True) == path.absolute())
    require(path.stat().st_size <= limit)
    return path.read_bytes()


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = parse_json(read_file(path, limit=MAX_JSON))
    except (AuditError, OSError, UnicodeError):
        raise ReadinessDenied("invalid local receipt") from None
    require(type(value) is dict)
    return cast(dict[str, Any], value)


def hex_digest(value: object, *, length: int = 64) -> str:
    require(type(value) is str)
    value = cast(str, value)
    pattern = HEX40 if length == 40 else HEX64
    require(pattern.fullmatch(value) is not None)
    return value


def exact_int(value: object, *, minimum: int = 0) -> int:
    require(type(value) is int and value >= minimum)
    return cast(int, value)


def artifact_path(root: Path, supplied: Path, name: str) -> Path:
    artifacts = (root / "artifacts").resolve(strict=True)
    path = supplied.resolve(strict=True)
    require(path.is_relative_to(artifacts) and path.name == name)
    require(not supplied.is_symlink())
    require(all(not parent.is_symlink() for parent in (supplied, *supplied.parents)))
    return path


def git_identity(root: Path) -> tuple[str, str]:
    def git(*args: str) -> str:
        return subprocess.run(  # noqa: S603 -- fixed executable and local literal Git arguments
            ["/usr/bin/git", *args], cwd=root, check=True,
            capture_output=True, text=True, timeout=10,
        ).stdout.strip()

    try:
        require(git("status", "--porcelain", "--untracked-files=all") == "")
        commit = hex_digest(git("rev-parse", "HEAD"), length=40)
        tree = hex_digest(git("rev-parse", "HEAD^{tree}"), length=40)
    except (subprocess.SubprocessError, OSError):
        raise ReadinessDenied("clean local Git identity unavailable") from None
    return commit, tree


def check_sources(root: Path, hashes: object) -> None:
    require(type(hashes) is dict and 1 <= len(hashes) <= 512)
    hashes = cast(dict[object, object], hashes)
    for name, expected in hashes.items():
        require(type(name) is str)
        name = cast(str, name)
        require("\\" not in name and "\x00" not in name)
        parts = PurePosixPath(name)
        require(not parts.is_absolute() and str(parts) == name)
        require(all(part not in {".", ".."} for part in parts.parts))
        require(name.startswith(("src/", "tests/", "tools/", "integration/"))
                or name in {"pyproject.toml", "uv.lock"})
        path = root / name
        require(path.resolve().is_relative_to(root.resolve()) and path.is_file()
                and not path.is_symlink())
        require(sha256(read_file(path)) == hex_digest(expected))


def check_native(
    root: Path, directory: Path, identity: tuple[str, str], profile: str, python_minor: str
) -> dict[str, object]:
    path = artifact_path(root, directory, directory.name)
    summary_path = path / "summary.json"
    summary = read_json(summary_path)
    require(summary.get("state") == "PASS" and summary.get("profile") == profile)
    require(summary.get("profile_version") == PROFILE_VERSION)
    selectors = list(PROFILES[profile])
    require(summary.get("selectors") == selectors)
    source = summary.get("source")
    require(type(source) is dict)
    source = cast(dict[str, Any], source)
    require((source.get("commit"), source.get("tree")) == identity)
    require(type(source.get("python")) is str)
    require(source["python"].startswith(python_minor + "."))
    require(summary.get("tracked_clean_before") is True)
    require(summary.get("tracked_clean_after") is True)
    require(summary.get("source_unchanged") is True)
    child = summary.get("child")
    require(type(child) is dict and type(child.get("returncode")) is int)
    child = cast(dict[str, Any], child)
    require(child["returncode"] == 0 and child.get("timed_out") is False)
    argv = summary.get("pytest_argv")
    require(type(argv) is list and len(argv) == len(selectors) + 11)
    argv = cast(list[Any], argv)
    require(argv[1:4] == ["-I", "-m", "pytest"])
    require(argv[4:4 + len(selectors)] == selectors)
    require(argv[4 + len(selectors):] == [
        "-q", "-p", "no:cacheprovider", "-c", str(root / "pyproject.toml"),
        "--confcutdir=" + str(root), "--junitxml=" + str(path / "junit.xml"),
    ])
    hashes = summary.get("artifact_hashes")
    require(type(hashes) is dict and set(hashes) == {"stdout.log", "stderr.log", "junit.xml"})
    hashes = cast(dict[str, Any], hashes)
    for name, expected in hashes.items():
        require(sha256(read_file(path / name)) == hex_digest(expected))
    try:
        counts, _, _ = junit(read_file(path / "junit.xml"))
    except (AuditError, ValueError, UnicodeError):
        raise ReadinessDenied("invalid native JUnit results") from None
    declared = summary.get("junit")
    require(type(declared) is dict)
    declared = cast(dict[str, Any], declared)
    require(counts == {
        "total": exact_int(declared.get("tests"), minimum=1),
        "failures": exact_int(declared.get("failures")),
        "errors": exact_int(declared.get("errors")),
        "skips": exact_int(declared.get("skips")),
    })
    require(counts["total"] >= MIN_NATIVE_CASES[profile])
    require(counts["failures"] == 0 and counts["errors"] == 0 and counts["skips"] == 0)
    check_sources(root, source.get("files"))
    return {"profile": profile, "tests": counts["total"],
            "skips": counts["skips"], "summary_sha256": sha256(read_file(summary_path))}


def check_mutations(
    root: Path, directory: Path, identity: tuple[str, str], *, postgres: bool
) -> dict[str, object]:
    path = artifact_path(root, directory, directory.name)
    report_path = path / "report.json"
    report = read_json(report_path)
    require(report.get("source_binding") == "PINNED_CLEAN")
    require(report.get("source_unchanged") is True)
    if postgres:
        require(report.get("git_identity") == list(identity))
        require(report.get("state") == "PASSED")
        require(report.get("lifecycle", {}).get("stopped") is True)
    else:
        require(report.get("git_base_identity") == {
            "commit": identity[0], "tree": identity[1],
        })
    total = exact_int(report.get("total"), minimum=1)
    require(total <= MAX_MUTANTS and exact_int(report.get("killed")) == total)
    results = report.get("results")
    require(type(results) is list and len(results) == total)
    results = cast(list[Any], results)
    catalogue = PG_MUTATIONS if postgres else CORE_MUTATIONS
    require(total == len(catalogue))
    for result, catalog_entry in zip(results, catalogue, strict=True):
        require(type(result) is dict)
        resolved = catalog_entry if postgres else current_mutation(catalog_entry)
        require(result.get("mutation") == asdict(resolved))
        if resolved is catalog_entry:
            require("catalog_mutation" not in result)
        else:
            require(result.get("catalog_mutation") == asdict(catalog_entry))
    seen: set[str] = set()
    for result in results:
        require(type(result) is dict and result.get("state") == "KILLED")
        mutation = result.get("mutation")
        require(type(mutation) is dict)
        name = mutation.get("name")
        require(type(name) is str and NAME.fullmatch(name) is not None and name not in seen)
        seen.add(name)
        for phase, expected_class in (("baseline", "SURVIVED"), ("mutant", "KILLED")):
            receipt = result.get(phase)
            require(type(receipt) is dict and receipt.get("classification") == expected_class)
            require(type(receipt.get("returncode")) is int)
            require((receipt["returncode"] == 0) == (phase == "baseline"))
            phase_root = path / name / phase
            for filename, field in (
                ("stdout.log", "stdout_sha256"),
                ("stderr.log", "stderr_sha256"),
                ("mutation_exception_plugin.py", "exception_plugin_sha256"),
                ("junit.classes.json", "exception_classes_sha256"),
                ("junit.xml", "junit_sha256"),
            ):
                require(sha256(read_file(phase_root / filename)) == hex_digest(receipt.get(field)))
            data = read_file(phase_root / "junit.xml")
            try:
                counts, _, _ = junit(data)
            except (AuditError, ValueError, UnicodeError):
                raise ReadinessDenied("invalid mutation JUnit results") from None
            require(counts["total"] > 0 and counts["errors"] == 0 and counts["skips"] == 0)
            require((counts["failures"] == 0) if phase == "baseline"
                    else (counts["failures"] > 0))
    check_sources(root, report.get("source_hashes"))
    return {"mutations": total, "killed": total,
            "report_sha256": sha256(read_file(report_path))}


def readiness(
    root: Path, unit312: Path, unit314: Path, postgres312: Path,
    postgres314: Path, core_mutations: Path, postgres_mutations: Path,
) -> dict[str, object]:
    root = root.resolve(strict=True)
    identity = git_identity(root)
    definitions = primitive_registry()
    require(len(definitions) == 5)
    require(all(item.qualification == "UNQUALIFIED_LABORATORY" for item in definitions))
    require(len({item.resolve() for item in (
        unit312, unit314, postgres312, postgres314, core_mutations, postgres_mutations,
    )}) == 6)
    checks = {
        "unit_python312": check_native(root, unit312, identity, "unit", "3.12"),
        "unit_python314": check_native(root, unit314, identity, "unit", "3.14"),
        "postgres_python312": check_native(
            root, postgres312, identity, "selected-postgres", "3.12"
        ),
        "postgres_python314": check_native(
            root, postgres314, identity, "selected-postgres", "3.14"
        ),
        "core_mutations": check_mutations(root, core_mutations, identity, postgres=False),
        "postgres_mutations": check_mutations(root, postgres_mutations, identity, postgres=True),
    }
    return {
        "state": "LOCAL_BUILDER_EVIDENCE_CONSISTENT",
        "qualification": "HELD", "production": "NOT_CERTIFIED",
        "source_commit": identity[0], "source_tree": identity[1],
        "registry_digest": registry_digest(), "primitive_count": 5,
        "checks": checks,
        "external_gates": {name: "HELD" for name in (
            "independent_reviewer", "protected_holdout", "independent_signer", "hosted_ci"
        )},
        "limitations": [
            "Local consistency does not prove that the recorded commands ran.",
            "A producer controlling the host can forge all local receipts.",
            "No specialist qualification, independent AEGIS verdict or production "
            "certification is established.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("unit-312", "unit-314", "postgres-312", "postgres-314",
                 "core-mutations", "postgres-mutations"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = readiness(
            ROOT, args.unit_312, args.unit_314, args.postgres_312,
            args.postgres_314, args.core_mutations, args.postgres_mutations,
        )
        output = args.output.absolute()
        require(output.resolve().is_relative_to((ROOT / "artifacts").resolve()))
        require(not output.exists())
        output.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    except (ReadinessDenied, OSError) as exc:
        print(f"HELD: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({"state": result["state"], "qualification": "HELD",
                      "output": str(output)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
