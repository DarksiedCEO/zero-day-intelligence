"""Start only a fresh, private worktree-owned PostgreSQL laboratory instance."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import stat
import subprocess
import tempfile
import threading
import time
import uuid
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from zero_day.postgres import PostgresConfig

LIFECYCLE_VERSION = 2

ROOT = Path(__file__).resolve().parents[1]
SOURCE_SHA256 = "441dfae4280cae3e0425e5f876f80559fb0731c140f1aae22b3e5a54d0411bfd"


def marker_matches(path: Path, expected: dict[str, str]) -> bool:
    """Inspect only the exact small regular marker created by this owner.

    No JSON decoding, symlink traversal or blocking FIFO open is necessary to
    compare a closed controller-generated marker. Shutdown never depends on it.
    """
    body = json.dumps(expected).encode()
    if len(body) > 4096:
        return False
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size != len(body):
                return False
            return os.read(descriptor, len(body) + 1) == body
        finally:
            os.close(descriptor)
    except OSError:
        return False


@contextmanager
def _cancellation_guard() -> Iterator[None]:
    """Convert ordinary job cancellation into stack unwinding; restore the caller."""
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("owned PostgreSQL lifecycle requires the main thread")

    def cancelled(signum: int, _frame: object) -> None:
        raise SystemExit(128 + signum)

    previous = signal.signal(signal.SIGTERM, cancelled)
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, previous)


@contextmanager
def _defer_cleanup_signals() -> Iterator[None]:
    """Finish bounded owned shutdown before delivering another cancellation."""
    previous = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM, signal.SIGINT})
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, previous)


@contextmanager
def _defer_startup_cancellation() -> Iterator[None]:
    """Finish resource registration and retain a child ready for shutdown.

    Handler deferral, rather than a blocked signal mask, lets the exec'd server
    retain ordinary SIGTERM behavior. A pending cancellation is delivered only
    after setup or bounded readiness returns, inside the owned cleanup.
    """
    pending: list[int] = []

    def remember(signum: int, _frame: object) -> None:
        pending.append(signum)

    previous = {
        signum: signal.signal(signum, remember) for signum in (signal.SIGTERM, signal.SIGINT)
    }
    try:
        yield
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)
        if pending:
            raise SystemExit(128 + pending[0])


def validate_artifact_root(path: Path) -> Path:
    absolute = path.absolute()
    resolved = absolute.resolve()
    if not resolved.is_relative_to((ROOT / "artifacts").resolve()):
        raise ValueError("PostgreSQL artifact root must remain inside the worktree")
    if any(p.is_symlink() for p in (absolute, *absolute.parents)):
        raise ValueError("PostgreSQL artifact root symlinks are forbidden")
    return resolved


def validate_server_binaries(pg_bin: Path) -> Path:
    pg_bin = pg_bin.resolve()
    manifest_path = pg_bin.parent.parent / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text())
        executable = pg_bin / "postgres"
        if manifest["sha256"] != SOURCE_SHA256 or manifest["version"] != "18.7":
            raise ValueError
        if hashlib.sha256(executable.read_bytes()).hexdigest() != manifest["server_binary_sha256"]:
            raise ValueError
        if not pg_bin.is_relative_to((ROOT / "artifacts").resolve()):
            raise ValueError
        if any(not (pg_bin / name).is_file() for name in ("initdb", "pg_ctl", "psql")):
            raise ValueError
        for name in ("postgres", "initdb", "pg_ctl", "psql"):
            if (
                hashlib.sha256((pg_bin / name).read_bytes()).hexdigest()
                != manifest["binaries_sha256"][name]
            ):
                raise ValueError
    except (OSError, KeyError, ValueError, TypeError):
        raise ValueError("verified PostgreSQL source/binary manifest required") from None
    return pg_bin


def require_complete_discovery(packet: object, fixture: str) -> None:
    expected = "HELD" if fixture == "positive" else "NO_DISCOVERY"
    required = (
        "STARTED",
        "SCOUTED",
        "SYNTHESIZED",
        "EXPERIMENTED",
        "CHALLENGED",
        "ARBITRATED",
        expected,
    )
    if (
        getattr(packet, "persistence_backend", None) != "postgresql-laboratory"
        or getattr(packet, "outcome", None) != expected
        or getattr(packet, "stage_history", None) != required
        or not getattr(packet, "evaluations", ())
    ):
        raise RuntimeError("requested PostgreSQL discovery profile did not complete all stages")


class OwnedPostgresSession:
    """Explicit restart authority retained by the creator, never serialized."""

    def __init__(self, config: PostgresConfig, restart: Callable[[], None]):
        self.config = config
        self._restart = restart
        self._active = True

    def restart(self) -> None:
        if not self._active:
            raise RuntimeError("owned PostgreSQL session is closed")
        self._restart()


@contextmanager
def owned_postgres(pg_bin: Path, *, artifact_root: Path) -> Iterator[PostgresConfig]:
    with owned_postgres_session(pg_bin, artifact_root=artifact_root) as session:
        yield session.config


@contextmanager
def owned_postgres_session(pg_bin: Path, *, artifact_root: Path) -> Iterator[OwnedPostgresSession]:
    with _cancellation_guard():
        with _owned_postgres(pg_bin, artifact_root=artifact_root) as session:
            yield session


@contextmanager
def _owned_postgres(pg_bin: Path, *, artifact_root: Path) -> Iterator[OwnedPostgresSession]:
    artifact_root = validate_artifact_root(artifact_root)
    pg_bin = validate_server_binaries(pg_bin)
    artifact_root.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="run-", dir=artifact_root)).resolve()
    run.chmod(0o700)
    data = run / "data"
    socket = run / "socket"
    socket.mkdir(mode=0o700)
    lab_id = "lab-" + uuid.uuid4().hex
    marker = {"kind": "zero-day-postgres-lab", "lab_id": lab_id, "data_dir": str(data)}
    marker_path = run / ".genesis-postgres-lab.json"
    marker_path.write_text(json.dumps(marker))
    marker_path.chmod(0o600)
    passfile = run / ".genesis-empty-pgpass"
    passfile.touch(mode=0o600)
    alias: Path | None = None
    link: Path | None = None
    alias_marker: Path | None = None
    env = {
        "PATH": "/usr/bin:/bin",
        "LANG": "C",
        "LC_ALL": "C",
        "PGPASSFILE": str(passfile),
        "PGSERVICEFILE": "/dev/null",
        "PGCONNECT_TIMEOUT": "1",
    }
    user = "genesis_lab"
    database = "genesis_lab_" + uuid.uuid4().hex
    port = 57439
    records: list[dict[str, object]] = []

    def command(
        name: str, args: Sequence[str], timeout: int = 30
    ) -> subprocess.CompletedProcess[str]:
        # All executables are hash-checked above; argument vectors are generated locally.
        result = subprocess.run(  # noqa: S603
            list(args),
            env=env,
            cwd=run,
            text=True,  # noqa: S603
            capture_output=True,
            timeout=timeout,
        )
        (run / f"{name}.stdout.log").write_text(result.stdout)
        (run / f"{name}.stderr.log").write_text(result.stderr)
        records.append({"name": name, "argv": list(args), "exit_code": result.returncode})
        if result.returncode:
            raise RuntimeError(f"owned PostgreSQL command failed: {name}")
        return result

    processes: list[dict[str, object]] = []
    child: subprocess.Popen[bytes] | None = None
    active: dict[str, object] | None = None

    def stop() -> None:
        nonlocal child
        if child is None:
            return
        assert active is not None
        shutdown = {"method": "Popen.send_signal", "signal": 2,
                    "attempted": False, "forced": False}
        active["shutdown"] = shutdown
        unexpected = child.poll() is not None
        if not unexpected:
            shutdown["attempted"] = True
            child.send_signal(signal.SIGINT)
        try:
            code = child.wait(timeout=20)
        except subprocess.TimeoutExpired:
            shutdown["forced"] = True
            child.kill()
            try:
                code = child.wait(timeout=5)
            except subprocess.TimeoutExpired as exc:
                active.update(reaped=False, returncode=None)
                raise RuntimeError(
                    "owned PostgreSQL forced containment did not reap child"
                ) from exc
        active.update(reaped=True, returncode=code)
        child = None
        if unexpected or code != 0 or shutdown["forced"]:
            raise RuntimeError("owned PostgreSQL child did not shut down normally")

    def start_uninterrupted() -> None:
        nonlocal child, active
        argv = [str(pg_bin / "postgres"), "-D", str(data)]
        attempts: list[dict[str, object]] = []
        active = {"argv": argv,
                  "parent_owned": True, "started": False, "ready": False,
                  "readiness_attempts": attempts, "reaped": False, "returncode": None}
        processes.append(active)
        with (run / "server.log").open("ab") as log:
            try:
                child = subprocess.Popen(  # noqa: S603 -- verified own executable
                    argv, env=env, cwd=run, stdin=subprocess.DEVNULL,
                    stdout=log, stderr=log, close_fds=True, start_new_session=True,
                )
            except OSError as exc:
                active["launch_failure"] = type(exc).__name__
                raise
        active.update(pid=child.pid, started=True)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and len(attempts) < 200:
            if child.poll() is not None:
                raise RuntimeError("owned PostgreSQL child exited before readiness")
            args = [str(pg_bin / "psql"), "-X", "-w", "-h", str(link),
                    "-p", str(port), "-U", user, "-d", "postgres",
                    "-v", "ON_ERROR_STOP=1", "-c", "SELECT 1"]
            result = subprocess.run(args, env=env, cwd=run, text=True,  # noqa: S603
                                    capture_output=True, timeout=2)
            name = f"readiness-{len(processes)}-{len(attempts)}"
            (run / f"{name}.stdout.log").write_text(result.stdout)
            (run / f"{name}.stderr.log").write_text(result.stderr)
            attempts.append({"name": name, "argv": args, "exit_code": result.returncode})
            if result.returncode == 0:
                active["ready"] = True
                return
            time.sleep(0.05)
        raise RuntimeError("owned PostgreSQL readiness deadline exceeded")

    def start() -> None:
        # Deliver cancellation only after the child can handle fast shutdown.
        with _defer_startup_cancellation():
            start_uninterrupted()

    stopped = False
    try:
        # A cancellation inside mkdtemp may occur before its returned path has
        # been assigned. Remember it until the cleanup has precise ownership.
        # Deliver it before initdb, so cancelled setup never starts a server.
        with _defer_startup_cancellation():
            alias = Path(tempfile.mkdtemp(prefix="genesis-pg-", dir="/private/tmp"))
            alias.chmod(0o700)
            link = alias / "socket"
            link.symlink_to(socket, target_is_directory=True)
            alias_marker = alias / "owner.json"
            alias_marker.write_text(json.dumps({"lab_id": lab_id, "target": str(socket)}))
            alias_marker.chmod(0o600)
        command(
            "initdb",
            [
                str(pg_bin / "initdb"),
                "-D",
                str(data),
                "-U",
                user,
                "--auth-local=trust",
                "--auth-host=reject",
                "--no-locale",
                "--encoding=UTF8",
            ],
        )
        data.chmod(0o700)
        with (data / "postgresql.conf").open("a") as stream:
            stream.write(f"\nlisten_addresses = ''\nport = {port}\n")
            stream.write("unix_socket_directories = '" + str(link).replace("'", "''") + "'\n")
            stream.write("unix_socket_permissions = 0700\nmax_connections = 24\n")
        start()
        command(
            "create-database",
            [
                str(pg_bin / "psql"),
                "-X",
                "-w",
                "-h",
                str(link),
                "-p",
                str(port),
                "-U",
                user,
                "-d",
                "postgres",
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                f'CREATE DATABASE "{database}"',
            ],
        )
        config = PostgresConfig(
            socket_dir=link,
            data_dir=data,
            owned_root=run,
            database=database,
            user=user,
            port=port,
            lab_id=lab_id,
        )
        with config.connect() as connection:
            row = connection.execute(
                "SELECT version(), current_database(), current_user"
            ).fetchone()
        (run / "server-identity.json").write_text(json.dumps(row, indent=2) + "\n")
        (run / "connection.json").write_text(
            json.dumps(
                {
                    "socket_dir": str(link),
                    "data_dir": str(data),
                    "owned_root": str(run),
                    "database": database,
                    "user": user,
                    "port": port,
                    "lab_id": lab_id,
                },
                indent=2,
            )
            + "\n"
        )
        def restart() -> None:
            with _defer_cleanup_signals():
                if not marker_matches(marker_path, marker):
                    raise RuntimeError("owned database marker changed")
                stop()
            start()
            with config.connect() as connection:
                if connection.execute("SELECT 1").fetchone() != (1,):
                    raise RuntimeError("owned restart identity query failed")

        session = OwnedPostgresSession(config, restart)
        try:
            yield session
        finally:
            session._active = False
    finally:
        with _defer_cleanup_signals():
            faults = []
            try:
                stop()
            except RuntimeError as exc:
                faults.append(str(exc))
            finally:
                stopped = all(
                    entry.get("started") is False or entry.get("reaped") is True
                    for entry in processes
                )
            for entry in processes:
                if "launch_failure" in entry:
                    faults.append("owned PostgreSQL process capacity or launch failure")
            if not marker_matches(marker_path, marker):
                faults.append("owned database marker changed")
            try:
                if stopped and alias is not None:
                    expected = {"lab_id": lab_id, "target": str(socket)}
                    if (alias_marker is None or not marker_matches(alias_marker, expected)
                            or link is None or not link.is_symlink() or link.resolve() != socket):
                        faults.append("owned socket identity changed; refusing cleanup")
                    else:
                        link.unlink()
                        alias_marker.unlink()
                        alias.rmdir()
            except (OSError, ValueError) as exc:
                faults.append(str(exc))
            (run / "lifecycle.json").write_text(json.dumps({
                "lifecycle_version": LIFECYCLE_VERSION, "lab_id": lab_id,
                "commands": records, "processes": processes,
                "server_started": any(entry["started"] for entry in processes),
                "stopped": stopped, "faults": faults,
                "socket_alias": str(link) if link is not None else None,
                "socket_target": str(socket),
            }, indent=2) + "\n")
            if faults:
                raise RuntimeError("; ".join(faults))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pg-bin", type=Path, required=True)
    parser.add_argument("--artifacts", type=Path, default=ROOT / "artifacts/postgres-integration")
    parser.add_argument(
        "--discover",
        action="store_true",
        help="run both synthetic discovery missions through the real queue/ledger",
    )
    args = parser.parse_args()
    with owned_postgres(args.pg_bin, artifact_root=args.artifacts) as config:
        with config.connect() as connection:
            if connection.execute("SELECT 6*7").fetchone() != (42,):
                raise RuntimeError(
                    "owned PostgreSQL smoke query did not return the expected result"
                )
        if args.discover:
            from zero_day.controller import Controller, laboratory_principals
            from zero_day.fixtures import synthetic_fixture
            from zero_day.isolation import SandboxRunner
            from zero_day.job_queue import JobQueue, JobStatus
            from zero_day.postgres import PostgresLedger

            schema = "genesis_" + uuid.uuid4().hex
            ledger = PostgresLedger(config, schema=schema)
            queue = JobQueue(config, schema=schema)
            summaries = []
            for kind in ("positive", "negative"):
                mission, observations, cases = synthetic_fixture(kind)
                queue.enqueue(
                    mission.tenant_id,
                    mission.mission_id,
                    f"discovery-{kind}",
                    {"fixture": kind},
                    max_attempts=1,
                )
                now = datetime.now(UTC)
                lease = queue.claim(
                    mission.tenant_id,
                    mission.mission_id,
                    "lab-controller",
                    now=now,
                    lease_seconds=120,
                )
                if lease is None:
                    raise RuntimeError("queued laboratory mission was not claimed")
                controller = Controller(ledger, SandboxRunner())
                principals = laboratory_principals(mission, now=now)
                packet = controller.run(
                    mission, observations, cases, principals=principals, now=now
                )
                try:
                    require_complete_discovery(packet, kind)
                except RuntimeError:
                    queue.fail(lease, error_code="discovery_incomplete", now=datetime.now(UTC))
                    raise
                replay = controller.run(
                    mission, observations, cases, principals=principals, now=now
                )
                if replay != packet:
                    raise RuntimeError("PostgreSQL packet replay changed")
                encoded = packet.model_dump_json(indent=2) + "\n"
                (config.owned_root / f"{kind}-packet.json").write_text(encoded)
                complete = queue.complete(
                    lease,
                    result={
                        "packet_sha256": hashlib.sha256(encoded.encode()).hexdigest(),
                        "outcome": packet.outcome.value,
                    },
                    now=datetime.now(UTC),
                )
                if complete.status is not JobStatus.SUCCEEDED:
                    raise RuntimeError("laboratory job delivery was not acknowledged")
                summaries.append(
                    {
                        "fixture": kind,
                        "outcome": packet.outcome.value,
                        "backend": packet.persistence_backend,
                        "certification": packet.certification,
                        "queue_status": complete.status.value,
                        "replay_identical": True,
                    }
                )
            (config.owned_root / "discovery-summary.json").write_text(
                json.dumps(summaries, indent=2) + "\n"
            )
            print(json.dumps({"discovery": summaries}))
        print(
            json.dumps(
                {
                    "database": config.database,
                    "transport": "private Unix socket",
                    "production_certified": False,
                }
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
