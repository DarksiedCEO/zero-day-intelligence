"""Requested profile: an unavailable private server is a setup error, never a skip."""

import importlib.util
import json
import os
import shlex
from pathlib import Path

import pytest


def pytest_addoption(parser):
    parser.addoption(
        "--genesis-pg-config", default=None,
        help="Explicit current-run owned server config for mutation snapshots only",
    )


def requested_config(config):
    if "GENESIS_PG_CONFIG" in os.environ:
        raise ValueError(
            "ambient GENESIS_PG_CONFIG is forbidden; explicit current-run admission required"
        )
    effective = config.getoption("--genesis-pg-config")
    option = "--genesis-pg-config"
    inherited = [*config.getini("addopts"), *shlex.split(os.environ.get("PYTEST_ADDOPTS", ""))]
    if any(value == option or value.startswith(option + "=") for value in inherited):
        raise ValueError("PostgreSQL config selection in pytest addopts is forbidden")
    arguments = iter(config.invocation_params.args)
    supplied = []
    for argument in arguments:
        if argument == "--":
            break
        if argument == option:
            value = next(arguments, None)
            if not value or value.startswith("-"):
                raise ValueError("explicit PostgreSQL config argument requires a value")
            supplied.append(value)
        elif argument.startswith(option + "="):
            supplied.append(argument[len(option) + 1:])
    if len(supplied) > 1 or (supplied and not supplied[0]):
        raise ValueError("duplicate or empty PostgreSQL config arguments forbidden")
    if effective != (supplied[0] if supplied else None):
        raise ValueError("PostgreSQL config requires identical explicit invocation argv")
    return effective


@pytest.fixture(scope="session")
def pg_owner(request):
    requested = requested_config(request.config)
    if requested is not None:
        from zero_day.postgres import PostgresConfig

        path = Path(requested).resolve(strict=True)
        if not path.is_relative_to((Path.cwd() / "artifacts").resolve()):
            raise ValueError("injected PostgreSQL config must be under worktree artifacts")
        value = json.loads(path.read_text())
        fields = {"socket_dir", "data_dir", "owned_root", "database", "user", "port", "lab_id"}
        if not isinstance(value, dict) or set(value) != fields:
            raise ValueError("closed PostgreSQL config fields required")
        for key in ("socket_dir", "data_dir", "owned_root"):
            if not isinstance(value[key], str):
                raise ValueError("PostgreSQL config paths must be strings")
            value[key] = Path(value[key])
        config = PostgresConfig(**value)
        with config.connect() as db:
            assert db.execute("SELECT 1").fetchone() == (1,)
        yield (config, None)
        return
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location(
        "postgres_lab_harness", root / "tools/postgres_lab.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    pg_bin = Path(
        os.environ.get("GENESIS_PG_BIN", str(root / "artifacts/postgres-lab/install/bin"))
    )
    with module.owned_postgres_session(
        pg_bin, artifact_root=root / "artifacts/postgres-integration"
    ) as session:
        yield (session.config, session)


@pytest.fixture(scope="session")
def pg_config(pg_owner):
    return pg_owner[0]


@pytest.fixture(scope="session")
def pg_restart(pg_owner):
    def restart():
        if pg_owner[1] is None:
            raise RuntimeError("injected configuration has no owned restart authority")
        pg_owner[1].restart()
    return restart
