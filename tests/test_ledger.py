import json
import os
import selectors
import signal
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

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


def test_sigkill_preserves_reservation_and_releases_mission_lock(tmp_path):
    path = tmp_path / "crash.sqlite"
    source = Path(__file__).resolve().parents[1] / "src"
    code = f"""
import sys,time
from pathlib import Path
sys.path.insert(0, {str(source)!r})
from zero_day.ledger import Ledger,Stage
ledger=Ledger(Path(sys.argv[1]))
with ledger.exclusive('tenant','mission'):
    ledger.register('tenant','mission','a'*64,max_steps=3)
    ledger.append('tenant','mission','start',Stage.STARTED,{{}})
    ledger.append('tenant','mission','scout',Stage.SCOUTED,{{}})
    ledger.reserve_execution('tenant','mission','synthesized',Stage.SYNTHESIZED)
    print('RESERVED',flush=True)
    time.sleep(60)
"""
    child = subprocess.Popen(  # noqa: S603 - trusted local crash-test code, no shell
        [sys.executable, "-I", "-c", code, str(path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert child.stdout is not None
        with selectors.DefaultSelector() as selector:
            selector.register(child.stdout, selectors.EVENT_READ)
            assert selector.select(timeout=5), "trusted reservation helper did not start"
        assert child.stdout.readline().strip() == "RESERVED"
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
    recovered = Ledger(path)
    with recovered.exclusive("tenant", "mission"):
        assert recovered.has_pending("tenant", "mission")
        event = recovered.finalize_pending_failure("tenant", "mission", "abandoned_execution")
        assert event is not None and event.stage == Stage.FAILED
        assert len(recovered.history("tenant", "mission")) == 3
        assert not recovered.has_pending("tenant", "mission")


def test_preexecution_reservation_survives_reopen_and_cannot_be_retried(tmp_path):
    path = tmp_path / "run.sqlite"
    ledger = Ledger(path)
    register(ledger, limit=3)
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    ledger.append("tenant", "mission", "scout", Stage.SCOUTED, {})
    ledger.reserve_execution("tenant", "mission", "synthesize", Stage.SYNTHESIZED)
    reopened = Ledger(path)
    assert reopened.has_pending("tenant", "mission")
    for _ in range(10):
        with pytest.raises(LedgerConflict):
            reopened.reserve_execution("tenant", "mission", "synthesize", Stage.SYNTHESIZED)
    assert len(reopened.history("tenant", "mission")) == 2


def test_reserved_success_consumes_one_slot_without_double_charging(tmp_path):
    ledger = Ledger(tmp_path / "run.sqlite")
    register(ledger, limit=2)
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    ledger.reserve_execution("tenant", "mission", "scout", Stage.SCOUTED)
    event = ledger.append("tenant", "mission", "scout", Stage.SCOUTED, {"count": 1})
    assert not ledger.has_pending("tenant", "mission")
    assert len(ledger.history("tenant", "mission")) == 2
    assert ledger.append("tenant", "mission", "scout", Stage.SCOUTED, {"count": 1}) == event
    with pytest.raises(BudgetExhausted):
        ledger.reserve_execution("tenant", "mission", "synthesize", Stage.SYNTHESIZED)


def test_reserved_failure_terminates_within_budget_and_never_reexecutes(tmp_path):
    path = tmp_path / "run.sqlite"
    ledger = Ledger(path)
    register(ledger, limit=2)
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    ledger.reserve_execution("tenant", "mission", "scout", Stage.SCOUTED)
    failure = Ledger(path).finalize_pending_failure("tenant", "mission", "abandoned_execution")
    assert failure.stage is Stage.FAILED
    assert failure.event_id == "scout"
    assert json.loads(failure.payload_json)["reason"] == "abandoned_execution"
    assert len(ledger.history("tenant", "mission")) == 2
    assert not ledger.has_pending("tenant", "mission")
    assert ledger.finalize_pending_failure("tenant", "mission", "abandoned_execution") is None
    with pytest.raises((BudgetExhausted, LedgerConflict)):
        ledger.reserve_execution("tenant", "mission", "scout", Stage.SCOUTED)


def test_concurrent_reservations_allow_only_one_pending_execution(tmp_path):
    path = tmp_path / "run.sqlite"
    ledger = Ledger(path)
    register(ledger, limit=2)
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})

    def reserve(index):
        try:
            Ledger(path).reserve_execution("tenant", "mission", f"scout{index}", Stage.SCOUTED)
            return True
        except LedgerConflict:
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert list(pool.map(reserve, range(8))).count(True) == 1
    assert ledger.has_pending("tenant", "mission")
    ledger.finalize_pending_failure("tenant", "mission", "failed")
    assert len(ledger.history("tenant", "mission")) == 2


def test_pending_reservation_cannot_be_skipped_or_changed(tmp_path):
    ledger = Ledger(tmp_path / "run.sqlite")
    register(ledger)
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    ledger.reserve_execution("tenant", "mission", "scout", Stage.SCOUTED)
    with pytest.raises(LedgerConflict):
        ledger.append("tenant", "mission", "different", Stage.FAILED, {})
    with pytest.raises(LedgerConflict):
        ledger.append("tenant", "mission", "scout", Stage.SYNTHESIZED, {})
    with pytest.raises(LedgerConflict):
        ledger.ensure_capacity("tenant", "mission", "scout")
    assert ledger.has_pending("tenant", "mission")
    ledger.append("tenant", "mission", "scout", Stage.UNKNOWN, {"reason": "lost"})
    assert not ledger.has_pending("tenant", "mission")


def test_reserved_operation_must_be_valid_next_stage_and_not_completed(tmp_path):
    ledger = Ledger(tmp_path / "run.sqlite")
    register(ledger)
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    with pytest.raises(LedgerConflict):
        ledger.reserve_execution("tenant", "mission", "start", Stage.STARTED)
    with pytest.raises(LedgerConflict):
        ledger.reserve_execution("tenant", "mission", "skip", Stage.SYNTHESIZED)
    with pytest.raises(ValueError):
        ledger.reserve_execution("tenant", "mission", "scout", "SCOUTED")
    assert not ledger.has_pending("tenant", "mission")


def test_pending_budget_corruption_is_detected_on_reopen(tmp_path):
    path = tmp_path / "run.sqlite"
    ledger = Ledger(path)
    register(ledger, limit=2)
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    ledger.reserve_execution("tenant", "mission", "scout", Stage.SCOUTED)
    with sqlite3.connect(path) as db:
        db.execute("UPDATE missions SET max_steps=1")
    with pytest.raises(LedgerCorruption):
        Ledger(path).history("tenant", "mission")
