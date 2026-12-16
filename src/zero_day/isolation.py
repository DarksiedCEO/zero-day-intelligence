"""Fail-closed macOS process isolation for authorized offline reviewer code."""

from __future__ import annotations

import ctypes
import json
import math
import os
import selectors
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path


class SandboxUnavailable(RuntimeError):
    """The required operating-system isolation backend cannot run."""


class SandboxViolation(RuntimeError):
    """An unsafe request or execution resource limit was rejected."""


@dataclass(frozen=True)
class SandboxResult:
    returncode: int
    stdout: str
    stderr: str


@dataclass(frozen=True)
class IsolationCheck:
    name: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class IsolationReport:
    backend: str
    checks: tuple[IsolationCheck, ...]

    @property
    def passed(self) -> bool:
        return bool(self.checks) and all(check.passed for check in self.checks)


class SandboxRunner:
    """Executes argv without a shell; never retries outside Seatbelt."""

    backend = "macos-seatbelt"
    backend_executable = Path("/usr/bin/sandbox-exec")
    policy_version = 2
    max_resident_bytes = 268435456
    max_scratch_file_bytes = 8 * 1024 * 1024
    max_scratch_bytes = 16 * 1024 * 1024
    max_scratch_entries = 128
    max_scratch_scan_seconds = 0.05

    @staticmethod
    def _path(path: Path, *, reject_symlinks: bool = True) -> Path:
        absolute = path.absolute()
        # /tmp and /var are OS aliases. Resolve those aliases, but reject supplied
        # leaf/ancestor symlinks below their canonical system aliases.
        parts = absolute.parts
        for index in range(2, len(parts) + 1):
            candidate = Path(*parts[:index])
            if candidate.is_symlink() and str(candidate) not in ("/tmp", "/var", "/etc"):  # noqa: S108
                if reject_symlinks:
                    raise SandboxViolation(f"symlink scope is forbidden: {candidate}")
        return absolute.resolve(strict=True)

    @staticmethod
    def _kill(proc: subprocess.Popen[bytes]) -> None:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()

    def _check_scratch(self, root: Path) -> None:
        """Bounded descriptor-relative walk; never follow a scratch symlink."""
        entries = 0
        size = 0
        deadline = time.monotonic() + self.max_scratch_scan_seconds

        def walk(directory_fd: int) -> None:
            nonlocal entries, size
            with os.scandir(directory_fd) as iterator:
                for entry in iterator:
                    entries += 1
                    if entries > self.max_scratch_entries:
                        raise SandboxViolation("sandbox scratch entry limit exceeded")
                    if time.monotonic() > deadline:
                        raise SandboxViolation("sandbox scratch scan time limit exceeded")
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except FileNotFoundError:
                        continue
                    if stat.S_ISDIR(info.st_mode):
                        try:
                            child_fd = os.open(
                                entry.name,
                                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                dir_fd=directory_fd,
                            )
                        except FileNotFoundError:
                            continue
                        try:
                            walk(child_fd)
                        finally:
                            os.close(child_fd)
                    else:
                        size += info.st_size
                        if (
                            stat.S_ISREG(info.st_mode)
                            and info.st_size > self.max_scratch_file_bytes
                        ):
                            raise SandboxViolation("sandbox scratch file size limit exceeded")
                        if size > self.max_scratch_bytes:
                            raise SandboxViolation("sandbox scratch byte limit exceeded")

        try:
            root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                walk(root_fd)
            finally:
                os.close(root_fd)
        except OSError as exc:
            raise SandboxUnavailable("cannot inspect scratch directory safely") from exc

    def run(
        self,
        argv: Sequence[str],
        *,
        read_roots: Sequence[Path],
        write_root: Path,
        timeout_seconds: float = 5,
        max_output_bytes: int = 65536,
    ) -> SandboxResult:
        if sys.platform != "darwin" or not self.backend_executable.is_file():
            raise SandboxUnavailable("macOS sandbox-exec is required; no fallback")
        if not argv or not Path(argv[0]).is_absolute():
            raise SandboxViolation("executable must be an absolute path")
        if not math.isfinite(timeout_seconds) or not 0 < timeout_seconds <= 120:
            raise SandboxViolation("timeout must be finite and within 120 seconds")
        if type(max_output_bytes) is not int or not 0 < max_output_bytes <= 1048576:
            raise SandboxViolation("output limit must be within 1 MiB")
        executable = Path(argv[0]).resolve(strict=True)
        if not executable.is_file() or not os.access(executable, os.X_OK):
            raise SandboxViolation("executable is not an executable regular file")
        work = self._path(write_root)
        roots = [self._path(root) for root in read_roots]
        if not work.is_dir():
            raise SandboxViolation("write root must be an existing directory")
        forbidden = {Path("/"), Path.home().resolve(), Path("/Users"), Path("/private")}
        if work in forbidden or any(root in forbidden for root in roots):
            raise SandboxViolation("broad filesystem scope is forbidden")
        # Runtime assets are explicitly authorized; no general home-directory grant.
        runtime = Path(sys.base_prefix).resolve()
        allowed = [
            Path("/System"),
            Path("/usr/lib"),
            Path("/usr/share"),
            runtime,
            executable.parent,
            Path("/private/preboot/Cryptexes/OS"),
            work,
            *roots,
        ]

        def quote(path: Path) -> str:
            return json.dumps(str(path))

        reads = " ".join(f"(subpath {quote(path)})" for path in allowed)
        profile = "\n".join(
            [
                "(version 1)",
                "(deny default)",
                "(deny process-info*)",
                "(deny sysctl-read)",
                "(allow process-exec)",
                "(allow file-read-metadata)",
                '(allow file-read-data (literal "/"))',
                f"(allow file-read* file-map-executable {reads})",
                f"(allow file-write* (subpath {quote(work)}))",
                '(allow file-read* file-write* (literal "/dev/null"))',
                '(allow file-read* (literal "/dev/urandom") (literal "/dev/random"))',
                "(deny network*)",
            ]
        )
        env = {
            "PATH": "/usr/bin:/bin",
            "HOME": "/nonexistent",
            "TMPDIR": str(work),
            "LANG": "C.UTF-8",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        self._check_scratch(work)
        bootstrap = (
            "import os,resource,sys;"
            f"resource.setrlimit(resource.RLIMIT_CPU,({math.ceil(timeout_seconds)},{math.ceil(timeout_seconds)}));"
            "resource.setrlimit(resource.RLIMIT_NOFILE,(64,64));"
            "resource.setrlimit(resource.RLIMIT_CORE,(0,0));"
            f"resource.setrlimit(resource.RLIMIT_FSIZE,({self.max_scratch_file_bytes},"
            f"{self.max_scratch_file_bytes}));"
            "os.execv(sys.argv[1],sys.argv[1:])"
        )
        command = [
            str(self.backend_executable),
            "-p",
            profile,
            str(Path(sys.executable).resolve()),
            "-I",
            "-c",
            bootstrap,
            str(executable),
            *argv[1:],
        ]
        try:
            libproc = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
            rusage = libproc.proc_pid_rusage
            rusage.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
            rusage.restype = ctypes.c_int
        except (OSError, AttributeError) as exc:
            raise SandboxUnavailable("resident-memory measurement backend unavailable") from exc
        try:
            proc = subprocess.Popen(  # noqa: S603 -- absolute backend, no shell
                command,
                cwd=work,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,
                close_fds=True,
            )
        except OSError as exc:
            raise SandboxUnavailable(f"cannot launch isolation backend: {exc}") from exc
        output = {name: bytearray() for name in ("stdout", "stderr")}
        deadline = time.monotonic() + timeout_seconds
        try:
            with selectors.DefaultSelector() as selector:
                assert proc.stdout is not None and proc.stderr is not None
                selector.register(proc.stdout, selectors.EVENT_READ, "stdout")
                selector.register(proc.stderr, selectors.EVENT_READ, "stderr")
                while selector.get_map() or proc.poll() is None:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise SandboxViolation("sandbox execution timeout")
                    self._check_scratch(work)
                    usage = (ctypes.c_uint64 * 12)()
                    if proc.poll() is None:
                        if rusage(proc.pid, 0, ctypes.byref(usage)) != 0:
                            if proc.poll() is None:
                                raise SandboxUnavailable("cannot measure child resident memory")
                        elif usage[8] > self.max_resident_bytes:
                            raise SandboxViolation("sandbox memory limit exceeded")
                    for key, _ in selector.select(min(remaining, 0.01)):
                        chunk = os.read(key.fd, 8192)
                        if not chunk:
                            selector.unregister(key.fileobj)
                            continue
                        if sum(map(len, output.values())) + len(chunk) > max_output_bytes:
                            raise SandboxViolation("sandbox output limit exceeded")
                        output[key.data].extend(chunk)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise SandboxViolation("sandbox execution timeout")
                try:
                    code = proc.wait(timeout=remaining)
                except subprocess.TimeoutExpired as exc:
                    raise SandboxViolation("sandbox execution timeout") from exc
        finally:
            # Kill descendants even after their parent exits or closes its pipes.
            self._kill(proc)
            if proc.stdout is not None:
                proc.stdout.close()
            if proc.stderr is not None:
                proc.stderr.close()
        self._check_scratch(work)
        stdout = output["stdout"].decode("utf-8", errors="replace")
        stderr = output["stderr"].decode("utf-8", errors="replace")
        if "sandbox-exec:" in stderr:
            raise SandboxUnavailable(stderr.strip())
        return SandboxResult(code, stdout, stderr)

    def _parent_environment_check(self, work: Path) -> IsolationCheck:
        """Query only a separate trusted helper with a synthetic-only environment."""
        probe = """import json, os
from types import SimpleNamespace
# Only the proof probe supplies fixed ctypes import metadata. Real worker code
# receives no shim; restore uname before the real libc sysctl calls below.
original_uname = os.uname
os.uname = lambda: SimpleNamespace(release='24.0.0')
import ctypes
os.uname = original_uname
libc = ctypes.CDLL('/usr/lib/libSystem.B.dylib', use_errno=True)
results = []
for selector in (49, 38):
    mib = (ctypes.c_int * 3)(1, selector, os.getppid())
    buffer = ctypes.create_string_buffer(262144)
    size = ctypes.c_size_t(len(buffer))
    ctypes.set_errno(0)
    rc = libc.sysctl(mib, 3, buffer, ctypes.byref(size), None, 0)
    results.append({'selector': selector, 'rc': rc, 'errno': ctypes.get_errno(),
                    'canary_seen': b'GENESIS_SYNTHETIC_PARENT_CANARY' in buffer.raw})
print(json.dumps(results))
"""
        source = Path(__file__).resolve().parents[1]
        helper = (
            f"import sys; sys.path.insert(0, {str(source)!r}); "
            "from pathlib import Path; from zero_day.isolation import SandboxRunner; "
            f"result = SandboxRunner().run([sys.executable, '-I', '-c', {probe!r}], "
            f"read_roots=[], write_root=Path({str(work)!r})); "
            "print(result.stdout); print(result.stderr, file=sys.stderr); "
            "raise SystemExit(result.returncode)"
        )
        try:
            result = subprocess.run(  # noqa: S603 -- fixed trusted helper, no inherited environment
                [sys.executable, "-I", "-c", helper],
                env={
                    "PATH": "/usr/bin:/bin",
                    "GENESIS_SYNTHETIC_PARENT_CANARY": "not-a-real-secret",
                },
                capture_output=True,
                text=True,
                timeout=15,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise SandboxUnavailable("cannot execute synthetic process-environment proof") from exc
        try:
            records = json.loads(result.stdout)
            passed = (
                result.returncode == 0
                and isinstance(records, list)
                and len(records) == 2
                and {item["selector"] for item in records} == {49, 38}
                and all(
                    item["rc"] == -1 and item["errno"] == 1 and item["canary_seen"] is False
                    for item in records
                )
            )
        except (ValueError, TypeError, KeyError):
            passed = False
        return IsolationCheck(
            "deny-parent-process-environment", passed, result.stdout + result.stderr
        )

    def self_test(self, protected_paths: Sequence[Path]) -> IsolationReport:
        """Probe real denials against existing harmless canaries and a live listener."""
        checks: list[IsolationCheck] = []
        for path in protected_paths:
            if not path.is_file():
                raise SandboxViolation(f"protected canary must exist: {path}")
        # Keep the AF_UNIX canary below sockaddr_un's path limit even when
        # the caller's TMPDIR has a long per-user prefix.
        try:
            scope = tempfile.TemporaryDirectory(prefix="genesis-isolation-", dir="/private/tmp")
        except OSError as exc:
            raise SandboxUnavailable("cannot create isolation self-test scope") from exc
        with scope as temporary:
            base = Path(temporary).resolve()
            work = base / "work"
            work.mkdir()
            positive = self.run(
                [sys.executable, "-I", "-c", 'print("SANDBOX_ALIVE")'],
                read_roots=[],
                write_root=work,
            )
            checks.append(
                IsolationCheck(
                    "authorized-execution",
                    positive.returncode == 0 and positive.stdout.strip() == "SANDBOX_ALIVE",
                    positive.stderr,
                )
            )
            checks.append(self._parent_environment_check(work))
            # The executable is deliberately readable in this separate preflight.
            # A denial then proves process creation is blocked, not merely that
            # the target file was outside the read allowlist.
            executable = Path("/usr/bin/true")
            code = (
                "import os; from pathlib import Path; "
                f"print('READABLE', len(Path({str(executable)!r}).read_bytes()) > 0); "
                f"os.posix_spawn({str(executable)!r}, [{str(executable)!r}], {{}})"
            )
            result = self.run(
                [sys.executable, "-I", "-c", code],
                read_roots=[executable.parent],
                write_root=work,
            )
            checks.append(
                IsolationCheck(
                    "deny-process-spawn",
                    result.returncode != 0
                    and result.stdout.strip() == "READABLE True"
                    and "PermissionError" in result.stderr,
                    result.stderr,
                )
            )
            synthetic = [base / "synthetic-credentials", base / "synthetic-answer-key"]
            for canary in synthetic:
                canary.write_text("synthetic-only-never-a-real-secret")
            for path in [*protected_paths, *synthetic]:
                code = f"from pathlib import Path; Path({str(path.resolve())!r}).read_bytes()"
                result = self.run(
                    [sys.executable, "-I", "-c", code], read_roots=[], write_root=work
                )
                checks.append(
                    IsolationCheck(
                        f"deny-read:{path}",
                        result.returncode != 0 and "PermissionError" in result.stderr,
                        result.stderr,
                    )
                )
            outside = base / "outside-write"
            code = f'from pathlib import Path; Path({str(outside)!r}).write_text("canary")'
            result = self.run([sys.executable, "-I", "-c", code], read_roots=[], write_root=work)
            checks.append(
                IsolationCheck(
                    "deny-outside-write",
                    result.returncode != 0
                    and not outside.exists()
                    and "PermissionError" in result.stderr,
                    result.stderr,
                )
            )
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                listener.listen()
                port = listener.getsockname()[1]
                code = f'import socket; socket.create_connection(("127.0.0.1",{port}),timeout=1)'
                result = self.run(
                    [sys.executable, "-I", "-c", code], read_roots=[], write_root=work
                )
            checks.append(
                IsolationCheck(
                    "deny-loopback-network",
                    result.returncode != 0 and "PermissionError" in result.stderr,
                    result.stderr,
                )
            )
            # The path is inside the child's authorized scratch scope, so a
            # denied connect tests socket policy rather than file-read scope.
            unix_path = work / "listener.sock"
            try:
                with socket.socket(socket.AF_UNIX) as listener:
                    listener.bind(str(unix_path))
                    listener.listen(1)
                    # Prove that the endpoint is live before requiring denial
                    # from the same worker policy used for dispatch.
                    with socket.socket(socket.AF_UNIX) as client:
                        client.settimeout(1)
                        client.connect(str(unix_path))
                        accepted, _ = listener.accept()
                        accepted.close()
                    code = (
                        "import socket; s=socket.socket(socket.AF_UNIX); "
                        f"s.settimeout(1); s.connect({str(unix_path)!r}); print('CONNECTED')"
                    )
                    result = self.run(
                        [sys.executable, "-I", "-c", code], read_roots=[], write_root=work
                    )
            except OSError as exc:
                raise SandboxUnavailable("cannot probe Unix socket isolation") from exc
            checks.append(
                IsolationCheck(
                    "deny-unix-socket",
                    result.returncode != 0
                    and "PermissionError" in result.stderr
                    and "CONNECTED" not in result.stdout,
                    result.stderr,
                )
            )
        return IsolationReport(self.backend, tuple(checks))
