"""A cognitive process cannot reach the authority plane's private database socket."""
import sys

from zero_day.isolation import SandboxRunner


def test_cognitive_worker_cannot_connect_owned_unix_database(pg_config, tmp_path):
    with pg_config.connect() as database:
        assert database.execute("SELECT 6*7").fetchone() == (42,)
    socket = pg_config.socket_dir / f".s.PGSQL.{pg_config.port}"
    assert socket.exists()
    code = (
        'import socket;print("UNIX_CONNECT_STARTED",flush=True);'
        'client=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);'
        f'client.connect({str(socket)!r});print("UNEXPECTED_CONNECTION")'
    )
    result = SandboxRunner().run(
        [sys.executable, "-I", "-c", code], read_roots=[], write_root=tmp_path,
    )
    assert "UNIX_CONNECT_STARTED" in result.stdout
    assert "UNEXPECTED_CONNECTION" not in result.stdout
    assert result.returncode != 0 and "PermissionError" in result.stderr
    with pg_config.connect() as database:
        assert database.execute("SELECT 6*7").fetchone() == (42,)
