"""Fixed builder-test profiles with truthful child-exit receipts, never certification."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import selectors
import signal
import stat
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MAX_CHILD_OUTPUT_BYTES = 16 * 1024 * 1024
MAX_JUNIT_BYTES = 16 * 1024 * 1024
MAX_CHILD_FILE_BYTES = 64 * 1024 * 1024
MAX_INSTALLED_PROBE_BYTES = 128 * 1024
_OUTPUT_READ_BYTES = 64 * 1024
_FILE_LIMIT_BOOTSTRAP = (
    "import os,resource,sys\n"
    "limit=int(sys.argv[1])\n"
    "resource.setrlimit(resource.RLIMIT_FSIZE,(limit,limit))\n"
    "os.execv(sys.argv[2],sys.argv[2:])\n"
)
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
from soak_laboratory import (  # noqa: E402
    SoakFailure,
    check_deadline,
    fingerprint,
    normalize_deadline,
    parse_deadline_utc,
    publish_exclusively,
    unchanged,
)

PROFILE_VERSION = 17
PROFILES = {
    "unit": ("tests",),
    "selected-postgres": tuple(
        "integration/postgres/test_" + name + ".py"
        for name in (
            "source_bound_discovery",
            "source_evaluation",
            "durable_source_gate",
            "source_gate",
            "local_claim_overlap",
            "forecast_book",
            "sports",
            "observation_binding",
            "domain_case_binding",
            "durable_domain_manifest",
            "durable_domain_gate",
            "durable_domain_admission",
            "durable_admission_lab",
            "integrated_admission_lab",
            "verify_durable_admission_packet",
            "postgres_mission_grant",
            "postgres_domain_admission",
            "source_import",
            "evidence",
            "persistence_ack",
            "source_controller",
            "preparation_dispatch",
            "completion_dispatch",
            "dispatch_workflow",
            "dispatch_reconciliation",
            "ledger",
            "ledger_read_limits",
            "queue",
            "source_completion",
        )
    ),
}


@dataclass(frozen=True)
class Options:
    profile: str = "unit"
    lane: str = ".venv"
    timeout_seconds: float = 1800
    sdk: Path | None = None
    deadline_utc: datetime | None = None

    def __post_init__(self) -> None:
        if self.profile not in PROFILES or self.lane not in (".venv", ".venv314"):
            raise ValueError("fixed profile and local interpreter lane required")
        if (
            type(self.timeout_seconds) not in (int, float)
            or not math.isfinite(self.timeout_seconds)
            or not 0 < self.timeout_seconds <= 32400
        ):
            raise ValueError("timeout must be finite in (0,32400]")
        if self.deadline_utc is not None:
            object.__setattr__(self, "deadline_utc", normalize_deadline(self.deadline_utc))
        if self.sdk is not None:
            sdk = Path(self.sdk)
            if not sdk.is_absolute() or not sdk.is_dir() or sdk.resolve() != sdk:
                raise ValueError("SDK must be an explicit absolute canonical directory")
            object.__setattr__(self, "sdk", sdk)


def interpreter(lane: str) -> Path:
    env = ROOT / lane
    cfg = env / "pyvenv.cfg"
    if (
        env.is_symlink()
        or not env.is_dir()
        or env.stat().st_uid != os.getuid()
        or env.stat().st_mode & (stat.S_IWGRP | stat.S_IWOTH)
        or not cfg.is_file()
        or cfg.is_symlink()
    ):
        raise ValueError("current-owned regular virtual environment required")
    python = env / "bin/python"
    if not python.is_file() or not os.access(python, os.X_OK):
        raise ValueError("virtual environment Python unavailable")
    return python


def selected_environment(options: Options) -> dict[str, str]:
    env = {
        "PATH": os.defpath,
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "LANG": "C.UTF-8",
    }
    if options.sdk is not None:
        env["GENESIS_TEST_SDK"] = str(options.sdk)
    return env


def bounded_child_command(argv: list[str], *, file_limit_bytes: int = MAX_CHILD_FILE_BYTES
                          ) -> list[str]:
    """Set a per-file OS limit before exec of the exact requested interpreter argv."""
    if (not argv or type(file_limit_bytes) is not int
            or not 0 < file_limit_bytes <= MAX_CHILD_FILE_BYTES):
        raise ValueError("fixed positive child file limit required")
    return [argv[0], "-I", "-c", _FILE_LIMIT_BOOTSTRAP, str(file_limit_bytes), *argv]


def tracked_clean(*, deadline: float) -> None:
    timeout = max(0.001, deadline - time.monotonic())
    result = subprocess.run(  # noqa: S603 -- fixed probe in selected owned environment
        ["/usr/bin/git", "status", "--porcelain", "--untracked-files=no"],
        cwd=ROOT,
        capture_output=True,
        timeout=timeout,
        check=True,
    )
    if result.stdout.strip():
        raise ValueError("tracked clean checkout required")


def source_inputs(deadline: float) -> dict[str, Any]:
    tracked_clean(deadline=deadline)
    value = fingerprint(deadline=deadline)
    names = subprocess.check_output(  # noqa: S603 -- fixed Git reads and pinned names
        [
            "/usr/bin/git",
            "ls-tree",
            "-r",
            "--name-only",
            "-z",
            value["commit"],
            "--",
            "tests",
            "integration",
            "conftest.py",
        ],
        cwd=ROOT,
        timeout=max(0.001, deadline - time.monotonic()),
    )
    expected_python = {raw.decode() for raw in names.split(b"\0") if raw.endswith(b".py")}
    closed_python_inventory(expected_python, deadline)
    for raw in names.split(b"\0"):
        if not raw or not raw.endswith(b".py"):
            continue
        check_deadline(deadline, None)
        name = raw.decode()
        path = ROOT / name
        if path.resolve() != path or not path.is_file() or path.stat().st_size > 1024 * 1024:
            raise ValueError("test source route/capacity changed")
        content = path.read_bytes()
        expected = subprocess.check_output(  # noqa: S603 -- fixed Git reads and pinned names
            ["/usr/bin/git", "cat-file", "blob", value["commit"] + ":" + name],
            cwd=ROOT,
            timeout=max(0.001, deadline - time.monotonic()),
        )
        if content != expected:
            raise ValueError("test source differs from pinned Git blob")
        value["files"][name] = hashlib.sha256(content).hexdigest()
    return value


def closed_python_inventory(expected: set[str], deadline: float) -> None:
    """Inspect disk, including Git-ignored code, before pytest can load conftests."""
    actual: set[str] = set()
    entries = 0
    for folder in (ROOT / "tests", ROOT / "integration"):
        if not folder.exists():
            continue
        if folder.resolve() != folder or not folder.is_dir():
            raise ValueError("Python inventory root route changed")
        for directory, directories, files in os.walk(folder, followlinks=False):
            check_deadline(deadline, None)
            for name in [*directories, *files]:
                entries += 1
                if entries > 10000:
                    raise ValueError("Python inventory entry capacity exceeded")
                path = Path(directory) / name
                if path.is_symlink():
                    raise ValueError("Python inventory symlink route refused")
                if name.endswith(".py") and name in files:
                    if not path.is_file() or path.stat().st_nlink != 1 or path.resolve() != path:
                        raise ValueError("Python inventory file route changed")
                    actual.add(str(path.relative_to(ROOT)))
    root_conftest = ROOT / "conftest.py"
    if root_conftest.exists() or root_conftest.is_symlink():
        if root_conftest.is_symlink() or not root_conftest.is_file():
            raise ValueError("Python inventory root conftest route refused")
        actual.add("conftest.py")
    if actual != expected:
        raise ValueError(
            "Python inventory differs from Git: extra="
            + repr(sorted(actual - expected))
            + "; missing="
            + repr(sorted(expected - actual))
        )


INSTALLED_PROBE = """import hashlib,importlib.metadata,json,sys
from pathlib import Path
import zero_day
p=Path(zero_day.__file__).resolve().parent
d=importlib.metadata.distribution("zero-day-intelligence")
u=json.loads(d.read_text("direct_url.json") or "{}")
files={x.name:hashlib.sha256(x.read_bytes()).hexdigest() for x in sorted(p.glob("*.py"))}
print(json.dumps({"package":str(p),"editable":u.get("dir_info",{}).get("editable",False),
"files":files,"executable":sys.executable,
"executable_sha256":hashlib.sha256(Path(sys.executable).resolve().read_bytes()).hexdigest()}))
"""


def validate_installed(value: dict[str, Any], python: Path) -> None:
    package = Path(value["package"])
    if (
        value.get("editable") is not False
        or not package.is_relative_to(ROOT / python.parent.parent.name)
        or package.resolve() != package
    ):
        raise ValueError("installed regular wheel in selected environment required")
    expected = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted((ROOT / "src/zero_day").glob("*.py"))
    }
    if not expected or value.get("files") != expected:
        raise ValueError("installed runtime does not match pinned source")
    if value.get("executable_sha256") != hashlib.sha256(python.resolve().read_bytes()).hexdigest():
        raise ValueError("selected interpreter bytes changed")


def check_installed(python: Path, env: dict[str, str], deadline: float) -> dict[str, Any]:
    argv = [str(python), "-I", "-c", INSTALLED_PROBE]
    if time.monotonic() >= deadline:
        raise TimeoutError("installed manifest deadline expired")
    child = subprocess.Popen(  # noqa: S603 -- fixed probe in selected owned environment
        argv, cwd=ROOT, env=env, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, start_new_session=True,
    )
    output = bytearray()
    captured_bytes = 0
    try:
        if child.stdout is None or child.stderr is None:
            raise ValueError("installed manifest pipes unavailable")
        with selectors.DefaultSelector() as reader:
            for pipe in (child.stdout, child.stderr):
                os.set_blocking(pipe.fileno(), False)
                reader.register(pipe, selectors.EVENT_READ)
            while reader.get_map() or child.poll() is None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("installed manifest deadline expired")
                for key, _ in reader.select(min(0.25, remaining)):
                    available = MAX_INSTALLED_PROBE_BYTES - captured_bytes
                    data = os.read(key.fd, min(_OUTPUT_READ_BYTES, available + 1))
                    if not data:
                        reader.unregister(key.fileobj)
                    elif len(data) > available:
                        raise ValueError("installed manifest capacity exceeded")
                    else:
                        captured_bytes += len(data)
                        if key.fileobj is child.stdout:
                            output.extend(data)
        if time.monotonic() >= deadline:
            raise TimeoutError("installed manifest deadline expired")
        if child.returncode != 0:
            raise subprocess.CalledProcessError(child.returncode, argv)
        value = json.loads(output)
    except BaseException:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.wait()
        raise
    finally:
        if child.stdout is not None:
            child.stdout.close()
        if child.stderr is not None:
            child.stderr.close()
    if not isinstance(value, dict):
        raise ValueError("installed manifest must be an object")
    validate_installed(value, python)
    return value


def execute_child(
    argv: list[str],
    env: dict[str, str],
    output: Path,
    timeout_seconds: float,
    deadline_utc: datetime | None,
) -> dict[str, Any]:
    start = time.monotonic()
    started = datetime.now(UTC)
    deadline = start + timeout_seconds
    record: dict[str, Any] = {
        "started_at": started.isoformat(),
        "started_monotonic_seconds": start,
        "returncode": None,
        "timed_out": False,
        "forced": False,
        "shutdown_actions": [],
        "output_limit_bytes": MAX_CHILD_OUTPUT_BYTES,
        "output_captured_bytes": 0,
        "output_limit_exceeded": False,
    }
    with (output / "stdout.log").open("xb") as stdout, (output / "stderr.log").open("xb") as stderr:
        try:
            check_deadline(deadline, deadline_utc)
            child = subprocess.Popen(  # noqa: S603 -- fixed profile argv, no shell
                argv, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, start_new_session=True
            )
        except Exception as exc:
            record["launch_error"] = type(exc).__name__ + ": " + str(exc)
        else:
            record["pid"] = child.pid
            pipes_open = True
            try:
                if child.stdout is None or child.stderr is None:
                    raise ValueError("child output pipes unavailable")
                with selectors.DefaultSelector() as reader:
                    for pipe, sink in ((child.stdout, stdout), (child.stderr, stderr)):
                        os.set_blocking(pipe.fileno(), False)
                        reader.register(pipe, selectors.EVENT_READ, sink)
                    while reader.get_map() or child.poll() is None:
                        check_deadline(deadline, deadline_utc)
                        remaining = min(0.25, max(0.001, deadline - time.monotonic()))
                        for key, _ in reader.select(remaining):
                            available = MAX_CHILD_OUTPUT_BYTES - record["output_captured_bytes"]
                            data = os.read(key.fd, min(_OUTPUT_READ_BYTES, available + 1))
                            if not data:
                                reader.unregister(key.fileobj)
                                pipes_open = bool(reader.get_map())
                                continue
                            if len(data) > available:
                                if available:
                                    key.data.write(data[:available])
                                    record["output_captured_bytes"] += available
                                record["output_limit_exceeded"] = True
                                raise ValueError("child output byte limit exceeded")
                            key.data.write(data)
                            record["output_captured_bytes"] += len(data)
                        if not reader.get_map() and child.poll() is None:
                            try:
                                child.wait(timeout=remaining)
                            except subprocess.TimeoutExpired:
                                pass
                check_deadline(deadline, deadline_utc)
            except BaseException as exc:
                record["timed_out"] = isinstance(exc, (TimeoutError, SoakFailure))
                record["wait_error"] = type(exc).__name__ + ": " + str(exc)
                for sig, grace in [(signal.SIGINT, 10), (signal.SIGTERM, 5), (signal.SIGKILL, 5)]:
                    if (child.poll() is not None and not record["output_limit_exceeded"]
                            and not pipes_open):
                        break
                    record["shutdown_actions"].append({"signal": int(sig), "grace_seconds": grace})
                    if sig != signal.SIGINT:
                        record["forced"] = True
                    try:
                        os.killpg(child.pid, sig)
                    except ProcessLookupError:
                        pass
                    except PermissionError:
                        # A hosted runner may deny signalling a process group
                        # after the direct child has exited while a descendant
                        # still owns its output pipe. Keep the timeout failure,
                        # record the denied cleanup, and try the owned child.
                        record.setdefault("shutdown_signal_denials", []).append(int(sig))
                        if child.poll() is None:
                            try:
                                child.send_signal(sig)
                            except (ProcessLookupError, PermissionError):
                                record.setdefault("shutdown_child_denials", []).append(int(sig))
                    try:
                        child.wait(timeout=grace)
                    except subprocess.TimeoutExpired:
                        pass
            finally:
                if child.stdout is not None:
                    child.stdout.close()
                if child.stderr is not None:
                    child.stderr.close()
            record["returncode"] = child.poll()
            record["child_reaped"] = record["returncode"] is not None
    record["wait_finished_at"] = datetime.now(UTC).isoformat()
    record["wait_finished_monotonic_seconds"] = time.monotonic()
    record["elapsed_through_wait_seconds"] = record["wait_finished_monotonic_seconds"] - start
    return record


def _bounded_artifact(path: Path, limit: int) -> bytes:
    """Read one regular artifact with a byte cap and stable descriptor identity."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        before = os.fstat(descriptor)
        if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                or before.st_size > limit):
            raise ValueError("regular bounded artifact required")
        with os.fdopen(os.dup(descriptor), "rb", buffering=0) as stream:
            raw = stream.read(limit + 1)
        after = os.fstat(descriptor)
        path_after = path.lstat()
        def identity(info: os.stat_result) -> tuple[int, ...]:
            return (info.st_dev, info.st_ino, info.st_size,
                    info.st_mtime_ns, info.st_ctime_ns)
        if (len(raw) != before.st_size or len(raw) > limit
                or identity(before) != identity(after)
                or identity(after) != identity(path_after)):
            raise ValueError("artifact changed during bounded read")
        return raw
    finally:
        os.close(descriptor)


def _junit_counts(raw: bytes) -> dict[str, int]:
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw or b"\x00" in raw:
        raise ValueError("JUnit declarations forbidden")
    root = ET.fromstring(raw.decode("utf-8"))  # noqa: S314 -- bounded UTF8; no DTD/entities
    cases = list(root.iter("testcase"))
    suites = list(root.iter("testsuite"))
    counts = {
        "tests": len(cases),
        "failures": sum(c.find("failure") is not None for c in cases),
        "errors": sum(c.find("error") is not None for c in cases),
        "skips": sum(c.find("skipped") is not None for c in cases),
    }
    # Pytest emits a single suite. Reject aggregate/nested ambiguity rather than guess.
    if len(suites) != 1 or any(
        int(suites[0].get(k, "-1")) != v
        for k, v in {
            "tests": counts["tests"],
            "failures": counts["failures"],
            "errors": counts["errors"],
            "skipped": counts["skips"],
        }.items()
    ):
        raise ValueError("JUnit aggregate totals disagree with cases")
    return counts


def junit_counts(path: Path) -> dict[str, int]:
    return _junit_counts(_bounded_artifact(path, MAX_JUNIT_BYTES))


def publish(output: Path, value: dict[str, Any]) -> None:
    """Own fresh output only; revoke the visible receipt on observed finalization failure."""
    temporary = output / "summary.pending"
    final = output / "summary.json"
    renamed = False
    staged_owned = False
    try:
        with temporary.open("x") as stream:
            staged_owned = True
            json.dump(value, stream, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        publish_exclusively(temporary, final)
        renamed = True
        descriptor = os.open(output, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    except BaseException:
        if renamed:
            final.unlink(missing_ok=True)
        if staged_owned:
            temporary.unlink(missing_ok=True)
        raise


def run(options: Options, output: Path) -> dict[str, Any]:
    output = Path(output)
    artifacts = ROOT / "artifacts"
    if (
        not output.is_absolute()
        or not output.is_relative_to(artifacts)
        or output == artifacts
        or output.parent.resolve() != output.parent
        or artifacts.is_symlink()
    ):
        raise ValueError("fresh canonical output directory under checkout artifacts required")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    run_started = time.monotonic()
    summary: dict[str, Any] = {
        "state": "FAILED",
        "profile": options.profile,
        "profile_version": PROFILE_VERSION,
        "selectors": list(PROFILES[options.profile]),
        "requested_timeout_seconds": options.timeout_seconds,
        "deadline_utc": options.deadline_utc.isoformat() if options.deadline_utc else None,
        "sdk_option": str(options.sdk) if options.sdk else None,
        "started_at": datetime.now(UTC).isoformat(),
        "artifact_hashes": {},
    }
    junit_body: bytes | None = None
    try:
        check_deadline(None, options.deadline_utc)
        inspection = time.monotonic() + 15
        source = source_inputs(inspection)
        summary["tracked_clean_before"] = True
        summary["source"] = source
        python = interpreter(options.lane)
        env = selected_environment(options)
        summary["selected_environment"] = env
        summary["installed"] = check_installed(python, env, inspection)
        check_deadline(None, options.deadline_utc)
        argv = [
            str(python),
            "-I",
            "-m",
            "pytest",
            *PROFILES[options.profile],
            "-q",
            "-p",
            "no:cacheprovider",
            "-c",
            str(ROOT / "pyproject.toml"),
            "--confcutdir=" + str(ROOT),
            "--junitxml=" + str(output / "junit.xml"),
        ]
        summary["pytest_argv"] = argv
        argv = bounded_child_command(argv)
        summary["argv"] = argv
        summary["child_file_limit_bytes"] = MAX_CHILD_FILE_BYTES
        summary["cwd"] = str(ROOT)
        summary["child"] = execute_child(
            argv, env, output, options.timeout_seconds, options.deadline_utc
        )
        postcheck = time.monotonic() + 15
        unchanged(source, deadline=postcheck)
        tracked_clean(deadline=postcheck)
        summary["tracked_clean_after"] = True
        after = source_inputs(postcheck)
        if after != source:
            raise ValueError("source identity changed during verification")
        summary["source_unchanged"] = True
        junit_body = _bounded_artifact(output / "junit.xml", MAX_JUNIT_BYTES)
        counts = _junit_counts(junit_body)
        summary["junit"] = counts
        child = summary["child"]
        if (
            child["returncode"] == 0
            and not child["timed_out"]
            and not child["forced"]
            and not child["output_limit_exceeded"]
            and "launch_error" not in child
            and "wait_error" not in child
            and counts["tests"] > 0
            and not any(counts[k] for k in ("failures", "errors", "skips"))
        ):
            summary["state"] = "PASS"
        else:
            summary["error"] = "child exit/deadline or JUnit gate failed"
    except Exception as exc:
        summary["error"] = type(exc).__name__ + ": " + str(exc)
    for name in ("stdout.log", "stderr.log", "junit.xml"):
        path = output / name
        try:
            body = _bounded_artifact(
                path, MAX_JUNIT_BYTES if name == "junit.xml" else MAX_CHILD_OUTPUT_BYTES
            )
            if name == "junit.xml" and junit_body is not None and body != junit_body:
                raise ValueError("JUnit changed after evaluation")
            summary["artifact_hashes"][name] = hashlib.sha256(body).hexdigest()
        except (OSError, ValueError) as exc:
            summary["state"] = "FAILED"
            summary.setdefault("artifact_hash_errors", {})[name] = (
                type(exc).__name__ + ": " + str(exc)
            )
    if summary["state"] == "PASS" and set(summary["artifact_hashes"]) != {
        "stdout.log", "stderr.log", "junit.xml"
    }:
        summary["state"] = "FAILED"
        summary["error"] = "required artifact hash missing"
    summary["elapsed_before_publication_seconds"] = time.monotonic() - run_started
    summary["recorded_before_publication_at"] = datetime.now(UTC).isoformat()
    summary["assurance"] = "BUILDER_ONLY_NOT_CERTIFICATION"
    publish(output, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=tuple(PROFILES), required=True)
    parser.add_argument(
        "--interpreter", dest="lane", choices=(".venv", ".venv314"), default=".venv"
    )
    parser.add_argument("--timeout-seconds", type=float, default=1800)
    parser.add_argument("--deadline-utc", type=parse_deadline_utc)
    parser.add_argument("--sdk", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        options = Options(
            args.profile, args.lane, args.timeout_seconds, args.sdk, args.deadline_utc
        )
        receipt = run(options, args.output)
    except Exception as exc:
        print("verification failed: " + type(exc).__name__ + ": " + str(exc), file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "state": receipt["state"],
                "summary": str(args.output / "summary.json"),
                "publication_finished_at": datetime.now(UTC).isoformat(),
            }
        )
    )
    return 0 if receipt["state"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
