import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from zero_day.ledger import BudgetExhausted, Ledger, LedgerConflict, LedgerCorruption, Stage


def register(ledger, limit=16):
    ledger.register("tenant", "mission", "a" * 64, max_steps=limit)


def test_chain_and_idempotent_stage(tmp_path):
    ledger = Ledger(tmp_path / "run.sqlite")
    register(ledger)
    first = ledger.append("tenant", "mission", "start", Stage.STARTED, {"synthetic": True})
    assert ledger.append("tenant", "mission", "start", Stage.STARTED, {"synthetic": True}) == first
    ledger.append("tenant", "mission", "scout", Stage.SCOUTED, {"observations": 2})
    events = ledger.history("tenant", "mission")
    assert len(events) == 2
    assert events[1].previous_sha256 == events[0].sha256
    assert ledger.backend == "sqlite-laboratory"


def test_transition_and_definition_conflicts(tmp_path):
    ledger = Ledger(tmp_path / "run.sqlite")
    register(ledger)
    with pytest.raises(LedgerConflict):
        ledger.register("tenant", "mission", "b" * 64, max_steps=16)
    with pytest.raises(LedgerConflict):
        ledger.append("tenant", "mission", "scout", Stage.SCOUTED, {})
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    with pytest.raises(LedgerConflict):
        ledger.append("tenant", "mission", "start", Stage.STARTED, {"changed": True})
    with pytest.raises(LedgerConflict):
        ledger.history("other-tenant", "mission")


def test_budget_atomic_under_concurrency(tmp_path):
    path = tmp_path / "run.sqlite"
    ledger = Ledger(path)
    register(ledger, limit=1)

    def append():
        return Ledger(path).append("tenant", "mission", "start", Stage.STARTED, {})

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: append(), range(8)))
    assert len({event.sha256 for event in results}) == 1
    assert len(ledger.history("tenant", "mission")) == 1
    with pytest.raises(BudgetExhausted):
        ledger.append("tenant", "mission", "scout", Stage.SCOUTED, {})


def test_corrupt_payload_or_truncated_chain_fails_on_reopen(tmp_path):
    path = tmp_path / "run.sqlite"
    ledger = Ledger(path)
    register(ledger)
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    with sqlite3.connect(path) as db:
        # Keep valid canonical JSON so only the digest guard can detect this forgery.
        forged = json.dumps({"forged": True}, sort_keys=True, separators=(",", ":"))
        db.execute("UPDATE events SET payload=?", (forged,))
    with pytest.raises(LedgerCorruption):
        Ledger(path).history("tenant", "mission")


def test_nonfinite_and_unknown_mission_rejected(tmp_path):
    ledger = Ledger(tmp_path / "run.sqlite")
    register(ledger)
    with pytest.raises(ValueError):
        ledger.append("tenant", "mission", "start", Stage.STARTED, {"value": float("nan")})
    with pytest.raises(LedgerConflict):
        ledger.append("tenant", "missing", "start", Stage.STARTED, {})


def test_mission_execution_lock_is_nonblocking_and_releases(tmp_path):
    from zero_day.ledger import MissionBusy

    ledger = Ledger(tmp_path / "run.sqlite")
    with ledger.exclusive("tenant", "mission"):
        with pytest.raises(MissionBusy):
            with Ledger(ledger.path).exclusive("tenant", "mission"):
                pytest.fail("second runner acquired an active mission")
    with ledger.exclusive("tenant", "mission"):
        pass


def test_capacity_is_checked_before_execution(tmp_path):
    ledger = Ledger(tmp_path / "run.sqlite")
    register(ledger, limit=1)
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    with pytest.raises(BudgetExhausted):
        ledger.ensure_capacity("tenant", "mission", "scout")
    ledger.ensure_capacity("tenant", "mission", "start")
