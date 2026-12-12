from pathlib import Path

import pytest

from zero_day.postgres import PostgresConfig, PostgresScopeError


@pytest.fixture(autouse=True)
def operator_scope(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)


def config(tmp_path: Path, **changes: object) -> PostgresConfig:
    values = dict(
        socket_dir=tmp_path / "socket",
        data_dir=tmp_path / "data",
        owned_root=tmp_path,
        database="genesis_lab_test",
        user="lab",
        port=5432,
        lab_id="test",
    )
    values.update(changes)
    return PostgresConfig(**values)


@pytest.mark.parametrize("database", ["postgres", "genesis_lab_x host=evil", "genesis_lab_é"])
def test_rejects_database_before_connection(tmp_path: Path, database: str) -> None:
    with pytest.raises(PostgresScopeError):
        config(tmp_path, database=database).connect()


def test_missing_owned_marker_fails_closed(tmp_path: Path) -> None:
    with pytest.raises(PostgresScopeError):
        config(tmp_path).connect()


def test_rejects_external_socket(tmp_path: Path) -> None:
    with pytest.raises(PostgresScopeError):
        config(tmp_path, socket_dir=Path("/tmp")).connect()  # noqa: S108


def owned_config(tmp_path: Path) -> PostgresConfig:
    import json

    root = tmp_path / "artifacts" / "lab"
    root.mkdir(parents=True, mode=0o700)
    (root / "data").mkdir(mode=0o700)
    (root / "socket").mkdir(mode=0o700)
    marker = root / ".genesis-postgres-lab.json"
    marker.write_text(
        json.dumps(
            {"kind": "zero-day-postgres-lab", "lab_id": "test", "data_dir": str(root / "data")}
        )
    )
    marker.chmod(0o600)
    denial_file = root / ".genesis-empty-pgpass"
    denial_file.touch(mode=0o600)
    return config(root)


@pytest.mark.parametrize("fault", ["oversized", "public", "hardlink", "directory"])
def test_unsafe_root_marker_rejected(tmp_path: Path, fault: str) -> None:
    import os

    settings = owned_config(tmp_path)
    marker = settings.owned_root / ".genesis-postgres-lab.json"
    if fault == "oversized":
        marker.write_bytes(b" " * 4097)
    elif fault == "public":
        marker.chmod(0o644)
    elif fault == "hardlink":
        os.link(marker, settings.owned_root / "second-link")
    else:
        marker.unlink()
        marker.mkdir()
    with pytest.raises(PostgresScopeError):
        settings._validate()


def test_root_fifo_marker_rejected_without_blocking(tmp_path: Path) -> None:
    import os
    import threading

    settings = owned_config(tmp_path)
    marker = settings.owned_root / ".genesis-postgres-lab.json"
    marker.unlink()
    os.mkfifo(marker, 0o600)
    outcome: list[BaseException | None] = []

    def validate() -> None:
        try:
            settings._validate()
        except BaseException as error:
            outcome.append(error)
        else:
            outcome.append(None)

    reader = threading.Thread(target=validate, daemon=True)
    reader.start()
    reader.join(timeout=1)
    assert not reader.is_alive(), "FIFO marker blocked scope validation"
    assert len(outcome) == 1 and isinstance(outcome[0], PostgresScopeError)


def test_rejects_libpq_host_list_before_driver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from dataclasses import replace

    import zero_day.postgres as postgres

    settings = owned_config(tmp_path)
    socket = settings.owned_root / "socket,unapproved-host"
    settings.socket_dir.rename(socket)
    calls: list[object] = []
    monkeypatch.setattr(postgres.psycopg, "connect", lambda **kwargs: calls.append(kwargs))
    with pytest.raises(PostgresScopeError):
        replace(settings, socket_dir=socket).connect()
    assert calls == []


def test_rejects_public_permissions(tmp_path: Path) -> None:
    settings = owned_config(tmp_path)
    settings.data_dir.chmod(0o755)
    with pytest.raises(PostgresScopeError):
        settings.connect()


def test_server_identity_checked_before_return(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import zero_day.postgres as postgres

    settings = owned_config(tmp_path)

    class UnexpectedServer:
        closed = False

        def execute(self, query: object) -> "UnexpectedServer":
            assert str(query).startswith("SELECT ")
            return self

        def fetchone(self) -> tuple[str, str, bool]:
            return (str(settings.data_dir), "*", True)

        def close(self) -> None:
            self.closed = True

    server = UnexpectedServer()

    def connect(**kwargs: object) -> UnexpectedServer:
        assert kwargs["host"] == str(settings.socket_dir)
        assert kwargs["passfile"] == str(settings.owned_root / ".genesis-empty-pgpass")
        assert "service" not in kwargs
        assert kwargs["password"] == ""
        assert kwargs["connect_timeout"] == 3
        return server

    monkeypatch.setattr(postgres.psycopg, "connect", connect)
    with pytest.raises(PostgresScopeError):
        settings.connect()
    assert server.closed


def test_inherited_service_rejected_without_connecting(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = owned_config(tmp_path)
    monkeypatch.setenv("PGSERVICE", "untrusted")
    with pytest.raises(PostgresScopeError, match="inherited PostgreSQL service"):
        settings.connect()


@pytest.mark.parametrize(
    "name,value", [("PGHOSTADDR", "127.0.0.1"), ("PGSERVICEFILE", "/untrusted/service")]
)
def test_ambient_redirectors_rejected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    value: str,
) -> None:
    settings = owned_config(tmp_path)
    monkeypatch.setenv(name, value)
    with pytest.raises(PostgresScopeError):
        settings.connect()


def test_artifacts_named_outside_operator_scope_rejected(tmp_path: Path) -> None:
    settings = owned_config(tmp_path / "external")
    with pytest.raises(PostgresScopeError):
        settings.connect()


@pytest.mark.parametrize("contents,mode", [("not-empty", 0o600), ("", 0o644)])
def test_unsafe_password_denial_file_rejected(
    tmp_path: Path,
    contents: str,
    mode: int,
) -> None:
    settings = owned_config(tmp_path)
    denial_file = settings.owned_root / ".genesis-empty-pgpass"
    denial_file.write_text(contents)
    denial_file.chmod(mode)
    with pytest.raises(PostgresScopeError):
        settings.connect()


@pytest.mark.parametrize("link_kind", ["symlink", "hardlink"])
def test_linked_password_denial_file_rejected(tmp_path: Path, link_kind: str) -> None:
    import os

    settings = owned_config(tmp_path)
    denial_file = settings.owned_root / ".genesis-empty-pgpass"
    target = settings.owned_root / "empty-target"
    denial_file.rename(target)
    if link_kind == "symlink":
        denial_file.symlink_to(target)
    else:
        os.link(target, denial_file)
    with pytest.raises(PostgresScopeError):
        settings.connect()


def test_inherited_real_password_file_rejected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = owned_config(tmp_path)
    monkeypatch.setenv("PGPASSFILE", "/untrusted/pgpass")
    with pytest.raises(PostgresScopeError):
        settings.connect()


@pytest.mark.parametrize(
    "fault",
    [
        "valid", "public", "public-marker", "wrong-marker", "parent-link",
        "oversized-marker", "fifo-marker",
    ],
)
def test_socket_alias_route_validation(tmp_path: Path, fault: str) -> None:
    import json
    import tempfile
    from dataclasses import replace

    settings = owned_config(tmp_path)
    with tempfile.TemporaryDirectory(prefix="genesis-pg-", dir="/private/tmp") as directory:
        alias = Path(directory)
        alias.chmod(0o700)
        link = alias / "socket"
        link.symlink_to(settings.socket_dir, target_is_directory=True)
        marker = alias / "owner.json"
        marker.write_text(
            json.dumps({"lab_id": settings.lab_id, "target": str(settings.socket_dir)})
        )
        marker.chmod(0o600)
        route = link
        if fault == "public":
            alias.chmod(0o777)
        elif fault == "wrong-marker":
            marker.write_text(json.dumps({"lab_id": "forged", "target": str(settings.socket_dir)}))
        elif fault == "public-marker":
            marker.chmod(0o644)
        elif fault == "oversized-marker":
            marker.write_bytes(b" " * 4097)
        elif fault == "fifo-marker":
            import os

            marker.unlink()
            os.mkfifo(marker, 0o600)
        elif fault == "parent-link":
            parent_link = settings.owned_root / "route"
            parent_link.symlink_to(alias, target_is_directory=True)
            route = parent_link / "socket"
        if fault == "fifo-marker":
            import threading

            outcome: list[BaseException | None] = []

            def validate() -> None:
                try:
                    replace(settings, socket_dir=route)._validate()
                except BaseException as error:
                    outcome.append(error)
                else:
                    outcome.append(None)

            reader = threading.Thread(target=validate, daemon=True)
            reader.start()
            reader.join(timeout=1)
            assert not reader.is_alive(), "FIFO alias marker blocked scope validation"
            assert len(outcome) == 1 and isinstance(outcome[0], PostgresScopeError)
        elif fault == "valid":
            replace(settings, socket_dir=route)._validate()
        else:
            with pytest.raises(PostgresScopeError):
                replace(settings, socket_dir=route)._validate()
