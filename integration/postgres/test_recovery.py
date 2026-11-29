"""Kill only owned client helpers; verify real PostgreSQL transaction recovery."""

import json
import os
import selectors
import signal
import subprocess
import sys
import uuid
from pathlib import Path

from zero_day.ledger import Stage
from zero_day.postgres import PostgresLedger


def crash_client(config, schema, code, expected_marker):
    source = Path(__file__).resolve().parents[2] / "src"
    envelope = {
        "socket_dir": str(config.socket_dir),
        "data_dir": str(config.data_dir),
        "owned_root": str(config.owned_root),
        "database": config.database,
        "user": config.user,
        "port": config.port,
        "lab_id": config.lab_id,
    }
    bootstrap = (
        f"""
import sys,json,time
from pathlib import Path
sys.path.insert(0,{str(source)!r})
from zero_day.postgres import PostgresConfig,PostgresLedger
from zero_day.ledger import Stage
data=json.loads(sys.argv[1])
for field in ['socket_dir','data_dir','owned_root']: data[field]=Path(data[field])
ledger=PostgresLedger(PostgresConfig(**data),schema=sys.argv[2])
"""
        + code
    )
    child = subprocess.Popen(  # noqa: S603 - fixed trusted crash test, no shell
        [sys.executable, "-I", "-c", bootstrap, json.dumps(envelope), schema],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
    )
    try:
        assert child.stdout is not None
        with selectors.DefaultSelector() as selector:
            selector.register(child.stdout, selectors.EVENT_READ)
            assert selector.select(timeout=5), "owned PostgreSQL helper did not start"
        assert child.stdout.readline().strip() == expected_marker
        os.kill(child.pid, signal.SIGKILL)
        assert child.wait(timeout=5) == -signal.SIGKILL
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)
        if child.stdout:
            child.stdout.close()
        if child.stderr:
            child.stderr.close()


def test_committed_reservation_survives_client_sigkill(pg_config):
    schema = "genesis_" + uuid.uuid4().hex
    crash_client(
        pg_config,
        schema,
        """
with ledger.exclusive('tenant','mission'):
    ledger.register('tenant','mission','a'*64,max_steps=3)
    ledger.append('tenant','mission','start',Stage.STARTED,{})
    ledger.append('tenant','mission','scout',Stage.SCOUTED,{})
    ledger.reserve_execution('tenant','mission','synthesized',Stage.SYNTHESIZED)
    print('RESERVATION_COMMITTED',flush=True)
    time.sleep(60)
""",
        "RESERVATION_COMMITTED",
    )
    ledger = PostgresLedger(pg_config, schema=schema)
    with ledger.exclusive("tenant", "mission"):
        assert ledger.has_pending("tenant", "mission")
        failed = ledger.finalize_pending_failure("tenant", "mission", "abandoned_execution")
        assert failed and failed.stage == Stage.FAILED
        assert len(ledger.history("tenant", "mission")) == 3


def test_uncommitted_update_rolls_back_after_client_sigkill(pg_config):
    schema = "genesis_" + uuid.uuid4().hex
    ledger = PostgresLedger(pg_config, schema=schema)
    ledger.register("tenant", "mission", "a" * 64, max_steps=3)
    first = ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    crash_client(
        pg_config,
        schema,
        """
with ledger._db() as database:
    database.execute(
        'UPDATE missions SET last_seq=99 WHERE tenant=? AND mission=?',('tenant','mission'))
    print('UNCOMMITTED_UPDATE',flush=True)
    time.sleep(60)
""",
        "UNCOMMITTED_UPDATE",
    )
    assert ledger.history("tenant", "mission") == [first]
