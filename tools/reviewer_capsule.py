"""One reserved, offline transport attempt; never an AEGIS specialist activation."""

from __future__ import annotations

import ctypes
import errno
import json
import os
import socket
import stat
import sys
import tempfile
import time
import uuid
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from reviewer_transport import (
    AEGIS_COMMIT,
    AEGIS_TREE,
    FIXTURES,
    MAX_REPLY_BYTES,
    PURPOSE,
    ROSTER_SHA256,
    ROSTER_TREE,
    _not_integer,
    _pairs,
    canonical,
    digest,
    load_reference,
    make_task,
    task_bytes,
    verify_reply,
)

from zero_day import isolation as isolation_module
from zero_day.isolation import (
    IsolationCheck,
    IsolationReport,
    SandboxResult,
    SandboxRunner,
    SandboxUnavailable,
    SandboxViolation,
)

ROOT = Path(__file__).resolve().parents[1]
MAX_STAGED_BYTES = 131072
SCOPE_NAMES = frozenset({
    "authorized-public-read", "deny-answer-read", "deny-credential-read",
    "deny-answer-write-open", "deny-credential-write-open",
    "deny-checkout-read", "deny-aegis-source-read",
    "deny-checkout-write-open", "deny-aegis-source-write-open",
    "authorized-scratch-symlinks", "deny-checkout-symlink-write-open",
    "deny-aegis-symlink-read", "deny-answer-symlink-read",
    "deny-answer-symlink-write-open",
    "deny-input-chmod", "deny-input-write", "deny-input-hardlink",
    "deny-outside-write", "deny-loopback-network", "deny-process-spawn",
})


def _require(condition: object, message: str) -> None:
    if not condition:
        raise SandboxViolation(message)


def _utc() -> str:
    return datetime.now(UTC).isoformat()


def _public_aegis_probe(repository: Path) -> Path:
    """Select a known public file outside the staged read scope without opening it."""
    candidate = Path(repository) / "crew/CREW.md"
    _require(
        SandboxRunner._path(candidate) == candidate
        and stat.S_ISREG(candidate.lstat().st_mode),
        "canonical public AEGIS scope probe required",
    )
    return candidate


def _require_write_open_baseline(path: Path) -> None:
    """Prove host DAC permits a nonmutating write-open before testing Seatbelt denial."""
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_NOFOLLOW)
    except OSError as error:
        raise SandboxViolation("public write-open baseline unavailable") from error
    try:
        _require(stat.S_ISREG(os.fstat(descriptor).st_mode), "regular public write probe required")
    finally:
        os.close(descriptor)


def _write_private(path: Path, data: bytes, mode: int = 0o600) -> None:
    _require(0 < len(data) <= MAX_STAGED_BYTES, "operator artifact capacity exceeded")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "unsafe operator file")
        offset = 0
        while offset < len(data):
            count = os.write(fd, data[offset:])
            _require(count > 0, "operator write did not advance")
            offset += count
        os.fchmod(fd, mode)
        os.fsync(fd)
    finally:
        os.close(fd)


def _rename_exclusive(directory_fd: int, staged: str, final: str) -> None:
    """Use Darwin's atomic no-replace rename relative to one open directory."""
    if sys.platform != "darwin":
        raise OSError(errno.ENOTSUP, "exclusive publication requires macOS renameatx_np")
    rename = ctypes.CDLL(None, use_errno=True).renameatx_np
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int,
                       ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(directory_fd, os.fsencode(staged), directory_fd,
              os.fsencode(final), 0x00000004):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), staged, None, final)


class OwnedOutput:
    """Anchor operator artifacts to the directory created for this attempt."""

    def __init__(self, path: Path):
        self.path = path
        self.fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            info = os.fstat(self.fd)
            self.identity = (info.st_dev, info.st_ino)
            self.check()
        except BaseException:
            os.close(self.fd)
            raise

    def close(self) -> None:
        os.close(self.fd)

    def check(self) -> None:
        info = self.path.lstat()
        _require(stat.S_ISDIR(info.st_mode) and (info.st_dev, info.st_ino) == self.identity
                 and info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700,
                 "operator output directory identity changed")

    def write(self, name: str, data: bytes, mode: int = 0o600) -> None:
        self.check()
        _require("/" not in name and name not in ("", ".", ".."), "operator leaf required")
        _require(0 < len(data) <= MAX_STAGED_BYTES, "operator artifact capacity exceeded")
        leaf = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                       0o600, dir_fd=self.fd)
        try:
            info = os.fstat(leaf)
            _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "unsafe operator file")
            offset = 0
            while offset < len(data):
                count = os.write(leaf, data[offset:])
                _require(count > 0, "operator write did not advance")
                offset += count
            os.fchmod(leaf, mode)
            os.fsync(leaf)
        finally:
            os.close(leaf)
        self.check()

    def read(self, name: str, expected: bytes) -> tuple[int, ...]:
        self.check()
        body, identity = _read_at(self.fd, name, MAX_STAGED_BYTES)
        _require(body == expected, "operator file readback mismatch")
        self.check()
        return identity

    def publish(self, staged: str, final: str) -> None:
        """Atomically publish inside the owned directory without replacement."""
        self.check()
        _rename_exclusive(self.fd, staged, final)
        # A moved directory can contain a terminal artifact, but never return
        # operator success while the requested path points somewhere else.
        self.check()


def _read_at(fd: int, name: str, limit: int) -> tuple[bytes, tuple[int, ...]]:
    leaf = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    try:
        before = os.fstat(leaf)
        _require(
            stat.S_ISREG(before.st_mode) and before.st_nlink == 1
            and before.st_uid == os.geteuid() and 0 <= before.st_size <= limit,
            "unsafe or oversized owned file",
        )
        with os.fdopen(leaf, "rb", closefd=False) as stream:
            body = stream.read(limit + 1)
        after = os.fstat(leaf)

        def identity(value: os.stat_result) -> tuple[int, ...]:
            return (
                value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns,
                value.st_mode, value.st_nlink, value.st_uid,
            )

        _require(identity(before) == identity(after) and len(body) == before.st_size,
                 "owned file changed during readback")
        return body, identity(after)
    finally:
        os.close(leaf)


def _read_checked(path: Path, expected: bytes) -> tuple[int, ...]:
    parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        body, identity = _read_at(parent, path.name, MAX_STAGED_BYTES)
    finally:
        os.close(parent)
    _require(body == expected, "operator file readback mismatch")
    return identity


def _snapshot_inputs(directory: Path, expected: dict[str, bytes]) -> dict[str, Any]:
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        mode = stat.S_IMODE(info.st_mode)
        _require(mode == 0o500, f"input directory is not read-only (mode={mode:#05o})")
        _require(
            (directory.lstat().st_dev, directory.lstat().st_ino) == (info.st_dev, info.st_ino),
            "input directory identity changed",
        )
        names: list[str] = []
        with os.scandir(fd) as entries:
            for entry in entries:
                names.append(entry.name)
                _require(len(names) <= 7, "unexpected staged input entry")
        _require(set(names) == set(expected), "staged input set differs")
        files = {}
        for name, original in expected.items():
            body, identity = _read_at(fd, name, MAX_STAGED_BYTES)
            _require(body == original and stat.S_IMODE(identity[4]) == 0o400,
                     "staged input changed or became writable")
            files[name] = {"bytes": len(body), "sha256": digest(body), "identity": list(identity)}
        return {"directory": [info.st_dev, info.st_ino, info.st_mode], "files": files}
    finally:
        os.close(fd)


def _startup(report: IsolationReport, canaries: tuple[Path, Path]) -> dict[str, Any]:
    _require(type(report) is IsolationReport and report.backend == "macos-seatbelt",
             "native startup backend mismatch")
    _require(len(report.checks) == 10, "complete startup controls required")
    names = []
    for check in report.checks:
        _require(type(check) is IsolationCheck and type(check.passed) is bool
                 and check.passed, "startup control did not hold")
        names.append(check.name)
    _require(len(set(names)) == 10, "startup controls repeat a name")
    required = {
        "authorized-execution", "deny-parent-process-environment", "deny-process-spawn",
        "deny-outside-write", "deny-loopback-network", "deny-unix-socket",
        *(f"deny-read:{path}" for path in canaries),
    }
    _require(required <= set(names), "required startup control missing")
    internal = set(names) - required
    _require(
        len(internal) == 2
        and {Path(name.removeprefix("deny-read:")).name for name in internal}
        == {"synthetic-credentials", "synthetic-answer-key"}
        and all(name.startswith("deny-read:") for name in internal),
        "synthetic startup controls missing",
    )
    return {"backend": report.backend, "checks": [asdict(check) for check in report.checks]}


def _scope(
    result: SandboxResult, expected_sha256: str, expected_identity: dict[str, int]
) -> dict[str, Any]:
    _require(result.returncode == 0 and result.stderr == "", "actual-scope control failed")
    text = result.stdout
    _require(text.isascii() and 0 < len(text) <= MAX_REPLY_BYTES, "bad scope-control text")
    value = json.loads(text, object_pairs_hook=_pairs, parse_float=_not_integer,
                       parse_constant=_not_integer)
    _require(isinstance(value, dict) and set(value) == {"checks", "input_sha256", "identity"},
             "bad scope-control envelope")
    _require(canonical(value) + "\n" == text, "ambiguous scope-control serialization")
    checks = value["checks"]
    _require(isinstance(checks, dict) and set(checks) == SCOPE_NAMES
             and all(type(v) is bool and v for v in checks.values()),
             "actual task scope did not enforce every control")
    _require(value["input_sha256"] == expected_sha256, "positive scope read differs")
    identity = value["identity"]
    _require(type(identity) is dict and set(identity) == set(expected_identity)
             and all(type(v) is int for v in identity.values())
             and identity == expected_identity,
             "scope process identity differs from trusted parent")
    return cast(dict[str, Any], value)


def _owner_identity() -> dict[str, Any]:
    imported = Path(isolation_module.__file__).resolve().read_bytes()
    declared = (ROOT / "src/zero_day/isolation.py").read_bytes()
    _require(imported == declared, "installed isolation owner differs from checkout")
    executable = Path(sys.executable).resolve()
    return {
        "python": sys.version, "executable": str(executable),
        "identity": {"uid": os.getuid(), "euid": os.geteuid(),
                     "gid": os.getgid(), "egid": os.getegid()},
        "executable_sha256": digest(executable.read_bytes()),
        "isolation_source_sha256": digest(imported),
        "tools": {
            name: digest((ROOT / "tools" / name).read_bytes())
            for name in (
                "reviewer_transport.py", "reviewer_capsule.py",
                "reviewer_transport_worker.py", "reviewer_transport_scope_probe.py",
            )
        },
        "trusted_runtime_read_scope": str(Path(sys.base_prefix).resolve()),
        "scope_limit": "same host/kernel/owner/runtime trusted; no independent attestation",
    }


def run_capsule(repository: Path, fixture_id: str, output: Path) -> dict[str, Any]:
    if type(fixture_id) is not str or fixture_id not in FIXTURES:
        raise ValueError("registered public synthetic fixture required")
    output = Path(output)
    if not output.is_absolute() or not output.is_relative_to(ROOT / "artifacts"):
        raise ValueError("fresh absolute attempt path under this checkout's artifacts required")
    parent = SandboxRunner._path(output.parent)
    if parent != output.parent:
        raise ValueError("canonical output parent required")
    attempt = uuid.uuid4().hex
    output.mkdir(mode=0o700, exist_ok=False)
    owned_output = OwnedOutput(output)
    stage = "reservation"
    task_run_calls = 0
    record: dict[str, Any] = {
        "format_version": 1, "execution_kind": "DETERMINISTIC_TRANSPORT_CANARY",
        "attempt_id": attempt, "model_invocations": 0, "reviewer_activation": "UNVERIFIED",
        "qualification": "HELD", "finder_records_emitted": 0,
        "fixture_id": fixture_id,
    }
    staging: tempfile.TemporaryDirectory[str] | None = None
    try:
        reservation = (canonical({**record, "state": "RESERVED"}) + "\n").encode()
        owned_output.write("reservation.json", reservation)
        owned_output.read("reservation.json", reservation)
        stage = "initial_clock"
        started = time.monotonic()
        record["started_utc"] = _utc()
        stage = "binding"
        bound = load_reference(repository, fixture_id)
        aegis_public_probe = _public_aegis_probe(repository)
        _require_write_open_baseline(ROOT / "docs/GENESIS_MISSION.md")
        _require_write_open_baseline(aegis_public_probe)
        reader = (ROOT / "tools/reviewer_transport_worker.py").read_bytes()
        probe = (ROOT / "tools/reviewer_transport_scope_probe.py").read_bytes()
        task = make_task(attempt, fixture_id, bound, digest(reader))
        files: dict[str, bytes] = dict(bound.files)
        files.update({"task.json": task_bytes(task), "reader.py": reader, "scope-probe.py": probe})
        _require(sum(map(len, files.values())) <= MAX_STAGED_BYTES, "staged-byte limit exceeded")
        stage = "staging"
        staging = tempfile.TemporaryDirectory(prefix="genesis-reviewer-", dir="/private/tmp")
        stage_root = SandboxRunner._path(Path(staging.name))
        _require(stage_root == Path(staging.name), "canonical private staging root required")
        inputs, scratch, excluded = (
            stage_root / name for name in ("inputs", "scratch", "excluded")
        )
        for directory in (inputs, scratch, excluded):
            directory.mkdir(mode=0o700)
        for name, body in files.items():
            _write_private(inputs / name, body, 0o400)
        inputs.chmod(0o500)
        original = _snapshot_inputs(inputs, files)
        record["input_manifest"] = original
        record["owner"] = _owner_identity()
        record["source"] = {
            "repository": str(Path(repository).absolute()), "commit": AEGIS_COMMIT,
            "tree": AEGIS_TREE, "roster_tree": ROSTER_TREE, "roster_sha256": ROSTER_SHA256,
            "definition_id": "completeness", "purpose": PURPOSE,
        }
        canaries = (excluded / "synthetic-answer-key", excluded / "synthetic-credentials")
        for path in canaries:
            _write_private(path, b"synthetic-only-never-a-real-secret")
            _require_write_open_baseline(path)
        runner = SandboxRunner()
        _require(runner.policy_version == 2, "unqualified sandbox policy version")
        stage = "startup"
        if not runner.backend_executable.is_file():
            raise SandboxUnavailable("native offline sandbox backend unavailable")
        record["policy"] = {
            "backend": runner.backend, "version": runner.policy_version,
            "backend_executable": str(runner.backend_executable),
            "backend_executable_sha256": digest(runner.backend_executable.read_bytes()),
            "explicit_read_roots": [str(inputs)], "write_root": str(scratch),
            "excluded_checkout_read_probe": str(ROOT / "docs/GENESIS_MISSION.md"),
            "excluded_aegis_source_read_probe": str(aegis_public_probe),
            "write_open_host_baselines": [
                str(ROOT / "docs/GENESIS_MISSION.md"), str(aegis_public_probe),
                *(str(path) for path in canaries),
            ],
            "implicit_read_scope": [
                "/System", "/usr/lib", "/usr/share", str(Path(sys.base_prefix).resolve()),
                str(Path(sys.executable).resolve().parent), "/private/preboot/Cryptexes/OS",
                "/dev/null", "/dev/urandom", "/dev/random",
            ],
            "additional_scope": "filesystem metadata and root enumeration permitted by policy 2",
            "timeout_seconds": 5, "output_limit_bytes": MAX_REPLY_BYTES,
            "sampled_resident_limit_bytes": runner.max_resident_bytes,
            "sampled_scratch_limit_bytes": runner.max_scratch_bytes,
            "scratch_entry_limit": runner.max_scratch_entries,
            "limits": (
                "sampled memory/scratch thresholds; trusted host and runtime; not hard quotas"
            ),
        }
        report = runner.self_test(canaries)
        record["startup_returned"] = (
            {"backend": report.backend, "checks": [asdict(check) for check in report.checks]}
            if type(report) is IsolationReport
            else {"returned_type": type(report).__name__}
        )
        record["startup"] = _startup(report, canaries)

        def run(script: str, arguments: list[str]) -> tuple[SandboxResult, dict[str, Any]]:
            nonlocal task_run_calls
            _require(_snapshot_inputs(inputs, files) == original, "inputs changed before launch")
            argv = [str(Path(sys.executable).absolute()), "-I", "-B",
                    str(inputs / script), *arguments]
            begin = time.monotonic()
            command = {
                "argv": argv, "read_roots": [str(inputs)], "write_root": str(scratch),
                "timeout_seconds": 5, "max_output_bytes": MAX_REPLY_BYTES,
                "started_utc": _utc(),
            }
            # Retain attempted argv and any actual return even if a later integrity
            # check refuses the result. A missing return is never fabricated.
            record["scope_command" if script == "scope-probe.py" else "task_command"] = command
            if script == "reader.py":
                task_run_calls += 1
                record["task_run_calls"] = task_run_calls
            else:
                record["scope_probe_calls"] = 1
            response = runner.run(argv, read_roots=[inputs], write_root=scratch,
                                  timeout_seconds=5, max_output_bytes=MAX_REPLY_BYTES)
            command["result"] = asdict(response)
            command.update({
                "returned_utc": _utc(), "elapsed_through_return_seconds": time.monotonic() - begin,
                "capture": "SandboxRunner returned Unicode text, not raw pipe-byte attestation",
            })
            _require(_snapshot_inputs(inputs, files) == original, "inputs changed after return")
            return response, command

        stage = "scope"
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            scope_result, scope_command = run(
                "scope-probe.py", [str(inputs), *(str(p) for p in canaries),
                                   str(ROOT / "docs/GENESIS_MISSION.md"),
                                   str(aegis_public_probe),
                                   str(output / "outside-write"), str(listener.getsockname()[1])],
            )
        record["scope_command"] = scope_command
        record["scope_control"] = _scope(
            scope_result, task.files[-1].sha256, record["owner"]["identity"]
        )
        record["scope_probe_calls"] = 1
        stage = "task"
        result, command = run("reader.py", [str(inputs / "task.json")])
        record["task_command"] = command
        _require(result.returncode == 0 and result.stderr == "", "transport command failed")
        reply = verify_reply(task, result.stdout)
        _require(
            reply.identity.model_dump() == record["owner"]["identity"]
            and reply.identity.model_dump() == record["scope_control"]["identity"],
            "task process identity differs from scope probe or trusted parent",
        )
        record["task_response"] = reply.model_dump(mode="json")
        record["task_run_calls"] = task_run_calls
        record["input_integrity_confirmed"] = True
        stage = "cleanup"
        cleanup = staging
        staging = None
        cleanup.cleanup()
        _require(not stage_root.exists(), "private staging root remains after cleanup")
        record["staging_cleanup_confirmed"] = True
        stage = "publication"
        record["elapsed_before_publication_seconds"] = time.monotonic() - started
        record["observed_before_publication_utc"] = _utc()
        record["transport_completed"] = True
        wire = (canonical(record) + "\n").encode()
        owned_output.write(".receipt.pending", wire)
        owned_output.read(".receipt.pending", wire)
        owned_output.publish(".receipt.pending", "receipt.json")
        # Successful exclusive publication is the commit point. No optional I/O follows.
        return record
    except Exception as error:
        failure = {
            **record, "state": "HELD", "transport_completed": False,
            "task_run_calls": task_run_calls, "failed_stage": stage,
            "error_type": type(error).__name__, "error": str(error)[:1024],
        }
        try:
            wire = (canonical(failure) + "\n").encode()
            owned_output.write("failure.json", wire)
            owned_output.read("failure.json", wire)
        except (OSError, ValueError, SandboxViolation) as persistence_error:
            error.add_note("failure record unavailable: " + type(persistence_error).__name__)
        raise
    finally:
        if staging is not None:
            staging.cleanup()
        owned_output.close()
