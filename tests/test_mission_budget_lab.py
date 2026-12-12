"""Exercise only the unintegrated synthetic accounting owner over fresh SQLite files."""

import gc
import importlib
import os
import sqlite3
import stat
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier

import pytest

sys.path.insert(0, str(Path.cwd() / "tools"))
NOW = datetime(2026, 1, 1, tzinfo=UTC)


def api():
    try:
        return importlib.import_module("mission_budget_lab")
    except ModuleNotFoundError as exc:
        if exc.name != "mission_budget_lab":
            raise
        pytest.fail("offline BudgetLedger component is missing")


def owner(path, *, tenant="public", mission="m1", definition="a" * 64,
          ledger="lab", clock=lambda: NOW, initialize=False):
    m = api()
    scope = m.Scope(mode="OFFLINE_SIMULATION", ledger_id=ledger, tenant_id=tenant,
                    mission_id=mission, definition_sha256=definition)
    grants = {role: m.Grant(scope=scope, role=role, expires_at=NOW + timedelta(hours=1))
              for role in m.Role}
    book = m.BudgetLedger(path, scope, tuple(grants.values()), clock=clock)
    if initialize:
        book.initialize(grants[m.Role.CONFIGURE])
    return book, grants


def configured(tmp_path, amount=500_000):
    b, g = owner(tmp_path / "budget.sqlite", initialize=True)
    b.configure(g[api().Role.CONFIGURE], "micro", amount)
    return b, g


def test_database_file_requires_private_mode_before_connect(tmp_path, monkeypatch):
    m = api()
    b, g = configured(tmp_path)
    path = tmp_path / "budget.sqlite"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    path.chmod(0o644)
    with monkeypatch.context() as mp:
        mp.setattr(sqlite3, "connect", lambda *args, **kwargs: pytest.fail(
            "public database reached SQLite"
        ))
        with pytest.raises(m.BudgetDenied, match="private regular laboratory database required"):
            b.balance(g[m.Role.READ])
    path.chmod(0o600)
    assert funds(b, g[m.Role.READ]) == (0, 0, 500_000)


def test_initialize_normalizes_restrictive_umask(tmp_path):
    original = os.umask(0o777)
    try:
        b, g = owner(tmp_path / "budget.sqlite", initialize=True)
    finally:
        os.umask(original)
    assert stat.S_IMODE((tmp_path / "budget.sqlite").stat().st_mode) == 0o600
    b.configure(g[api().Role.CONFIGURE], "micro", 1)
    assert funds(b, g[api().Role.READ]) == (0, 0, 1)


def req(key="one", amount=400_000, payload="b" * 64):
    return api().Request(operation_key=key, request_sha256=payload, maximum_micro_usd=amount,
                         tariff_id="synthetic-v1", adapter_id="counter-v1")


def cost(amount=120_000, key="bill-1", evidence="c" * 64):
    return api().Cost(actual_micro_usd=amount, record_id=key, evidence_sha256=evidence)


def funds(b, grant):
    balance = b.balance(grant)
    return balance.spent, balance.held, balance.available


def test_clock_can_observe_public_counter_without_deadlocking_claim(tmp_path):
    program = '''
import sys
from pathlib import Path
from datetime import UTC, datetime, timedelta
sys.path[:0] = [sys.argv[1] + "/src", sys.argv[1] + "/tools"]
from mission_budget_lab import BudgetLedger, Grant, Request, Role, Scope
now = datetime(2026, 1, 1, tzinfo=UTC)
scope = Scope(mode="OFFLINE_SIMULATION", ledger_id="lab", tenant_id="public",
              mission_id="clock", definition_sha256="a" * 64)
grants = {r: Grant(scope=scope, role=r, expires_at=now + timedelta(hours=1)) for r in Role}
def clock():
    book.synthetic_dispatches
    return now
book = BudgetLedger(Path(sys.argv[2]), scope, tuple(grants.values()), clock=clock)
book.initialize(grants[Role.CONFIGURE])
book.configure(grants[Role.CONFIGURE], "micro", 10)
request = Request(operation_key="one", request_sha256="b" * 64,
                  maximum_micro_usd=5, tariff_id="synthetic-v1", adapter_id="counter-v1")
book.reserve(grants[Role.WORK], request)
print(book.claim(grants[Role.WORK], request).fresh, book.synthetic_dispatches)
'''
    try:
        result = subprocess.run(  # noqa: S603 -- fixed trusted synthetic observer, no user code
            [sys.executable, "-I", "-c", program, str(Path(__file__).resolve().parents[1]),
             str(tmp_path / "observer.sqlite")],
            capture_output=True, timeout=3, check=False,
        )
    except subprocess.TimeoutExpired:
        pytest.fail("clock observing the public counter deadlocked a claim")
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    assert result.stdout == b"True 1\n"


def test_default_deny_and_immutable_cap(tmp_path):
    m = api()
    b, g = owner(tmp_path / "budget.sqlite", initialize=True)
    with pytest.raises(m.BudgetDenied):
        b.reserve(g[m.Role.WORK], req())
    cap = b.configure(g[m.Role.CONFIGURE], "micro", 0)
    assert b.configure(g[m.Role.CONFIGURE], "micro", 0) == cap
    with pytest.raises(m.BudgetConflict):
        b.configure(g[m.Role.CONFIGURE], "micro", 1)
    with pytest.raises(m.BudgetDenied):
        b.reserve(g[m.Role.WORK], req(amount=1))
    assert funds(b, g[m.Role.READ]) == (0, 0, 0)


@pytest.mark.parametrize(("tier", "maximum"), [
    ("micro", 500_000), ("standard", 5_000_000),
    ("advanced", 25_000_000), ("deep", 100_000_000),
])
def test_tier_requires_explicit_cap_at_or_below_ceiling(tmp_path, tier, maximum):
    m = api()
    b, g = owner(tmp_path / "budget.sqlite", initialize=True)
    with pytest.raises(ValueError):
        b.configure(g[m.Role.CONFIGURE], tier, maximum + 1)
    b.configure(g[m.Role.CONFIGURE], tier, maximum)
    b.reserve(g[m.Role.WORK], req(amount=maximum))
    assert funds(b, g[m.Role.READ]) == (0, maximum, 0)


@pytest.mark.parametrize("bad", [True, False, 1.0, "1", -1, 2**63, None])
def test_money_never_coerces_or_wraps(tmp_path, bad):
    m = api()
    b, g = owner(tmp_path / "budget.sqlite", initialize=True)
    with pytest.raises(ValueError):
        b.configure(g[m.Role.CONFIGURE], "micro", bad)
    with pytest.raises(ValueError):
        req(amount=bad)
    with pytest.raises(ValueError):
        cost(amount=bad)


def test_missing_zero_reserve_and_unchecked_request(tmp_path):
    m = api()
    b, g = configured(tmp_path)
    with pytest.raises(ValueError):
        req(amount=0)
    with pytest.raises(ValueError):
        b.reserve(g[m.Role.WORK], req().model_copy(update={"maximum_micro_usd": True}))
    assert b.attempt(g[m.Role.READ], "one") is None
    with pytest.raises(m.BudgetConflict):
        b.claim(g[m.Role.WORK], req())


def test_authority_identity_scope_and_expiry_are_checked_before_io(tmp_path, monkeypatch):
    m = api()
    b, g = owner(tmp_path / "budget.sqlite")
    expired, eg = owner(tmp_path / "no.sqlite", clock=lambda: NOW + timedelta(hours=1))
    foreign = owner(tmp_path / "different.sqlite", tenant="other")[1][m.Role.WORK]
    monkeypatch.setattr(sqlite3, "connect", lambda *a, **kw: pytest.fail("early SQLite I/O"))
    for wrong in (None, object(), g[m.Role.READ], foreign, g[m.Role.WORK].model_copy()):
        with pytest.raises(m.BudgetDenied):
            b.reserve(wrong, req())
    with pytest.raises(m.BudgetDenied):
        expired.reserve(eg[m.Role.WORK], req())
    assert not list(tmp_path.iterdir())


def test_equivalent_copied_work_grant_is_denied_before_owner_storage(tmp_path, monkeypatch):
    m = api()
    b, grants = owner(tmp_path / "absent.sqlite")

    def entered_storage():
        pytest.fail("copied grant reached the owner's storage entry")

    monkeypatch.setattr(b, "_connect", entered_storage)
    with pytest.raises(m.BudgetDenied):
        b.reserve(grants[m.Role.WORK].model_copy(), req())
    assert b.synthetic_dispatches == 0
    assert not list(tmp_path.iterdir())


def test_changed_store_generation_cannot_acknowledge_an_original_claim(tmp_path, monkeypatch):
    m = api()
    b, grants = configured(tmp_path)
    request = req()
    b.reserve(grants[m.Role.WORK], request)
    original = sqlite3.connect

    class ChangedGeneration(sqlite3.Connection):
        def commit(self):
            super().commit()
            self.execute("UPDATE budget_store SET generation=?", ("e" * 64,))

    def changed_connect(*args, **kwargs):
        return original(*args, **kwargs, factory=ChangedGeneration)

    monkeypatch.setattr(sqlite3, "connect", changed_connect)
    with pytest.raises(m.BudgetUncertain):
        b.claim(grants[m.Role.WORK], request)
    assert b.synthetic_dispatches == 0
    monkeypatch.setattr(sqlite3, "connect", original)
    assert b.attempt(grants[m.Role.READ], request.operation_key).state == "CLAIMED_HELD"


def test_reserve_replay_full_operation_identity_and_balance(tmp_path):
    m = api()
    b, g = configured(tmp_path)
    a = req("first", 300_000)
    receipt = b.reserve(g[m.Role.WORK], a)
    assert receipt.state == "RESERVED"
    assert b.reserve(g[m.Role.WORK], a) == receipt
    for changed in (req("first", 299_999), req("first", 300_000, "d" * 64)):
        with pytest.raises(m.BudgetConflict):
            b.reserve(g[m.Role.WORK], changed)
    b.reserve(g[m.Role.WORK], req("second", 200_000))
    with pytest.raises(m.BudgetDenied):
        b.reserve(g[m.Role.WORK], req("third", 1))
    assert funds(b, g[m.Role.READ]) == (0, 500_000, 0)
    assert b.synthetic_dispatches == 0


def test_claim_settle_and_reopen_preserve_original_record_and_time(tmp_path):
    m = api()
    b, g = configured(tmp_path)
    r = req(amount=500_000)
    b.reserve(g[m.Role.WORK], r)
    first = b.claim(g[m.Role.WORK], r)
    assert first.fresh and first.attempt.state == "CLAIMED_HELD"
    again = b.claim(g[m.Role.WORK], r)
    assert not again.fresh and again.attempt == first.attempt and b.synthetic_dispatches == 1
    with pytest.raises(m.BudgetConflict):
        b.release(g[m.Role.WORK], r)
    with pytest.raises(ValueError):
        b.settle(g[m.Role.RECONCILE], r, cost(500_001))
    assert funds(b, g[m.Role.READ]) == (0, 500_000, 0)
    settled = b.settle(g[m.Role.RECONCILE], r, cost())
    assert settled.state == "SETTLED" and settled.cost == cost()
    later, lg = owner(tmp_path / "budget.sqlite", clock=lambda: NOW + timedelta(minutes=2))
    assert later.settle(lg[m.Role.RECONCILE], r, cost()) == settled
    assert later.attempt(lg[m.Role.READ], "one") == settled
    assert not later.claim(lg[m.Role.WORK], r).fresh
    for changed in (cost(119_999), cost(key="bill-2"), cost(evidence="e" * 64)):
        with pytest.raises(m.BudgetConflict):
            later.settle(lg[m.Role.RECONCILE], r, changed)
    assert funds(later, lg[m.Role.READ]) == (120_000, 0, 380_000)
    assert later.synthetic_dispatches == 0


def test_release_permanent_and_tenant_billing_deduplication(tmp_path):
    m = api()
    b, g = configured(tmp_path)
    released = req("released", 10)
    b.reserve(g[m.Role.WORK], released)
    closed = b.release(g[m.Role.WORK], released)
    assert closed.state == "RELEASED_UNSENT"
    assert b.release(g[m.Role.WORK], released) == closed
    assert b.reserve(g[m.Role.WORK], released) == closed
    with pytest.raises(m.BudgetConflict):
        b.claim(g[m.Role.WORK], released)
    for key in ("first", "next"):
        b.reserve(g[m.Role.WORK], req(key, 1))
        b.claim(g[m.Role.WORK], req(key, 1))
    b.settle(g[m.Role.RECONCILE], req("first", 1), cost(0))
    with pytest.raises(m.BudgetConflict):
        b.settle(g[m.Role.RECONCILE], req("next", 1), cost(1))
    assert funds(b, g[m.Role.READ]) == (0, 1, 499_999)
    b.settle(g[m.Role.RECONCILE], req("next", 1), cost(1, "second-bill"))
    assert funds(b, g[m.Role.READ]) == (1, 0, 499_999)


def test_scope_definition_and_store_id_do_not_alias(tmp_path):
    m = api()
    path = tmp_path / "budget.sqlite"
    b, g = configured(tmp_path)
    b.reserve(g[m.Role.WORK], req())
    foreign, fg = owner(path, tenant="other")
    foreign.configure(fg[m.Role.CONFIGURE], "micro", 1)
    assert foreign.attempt(fg[m.Role.READ], "one") is None
    assert funds(foreign, fg[m.Role.READ]) == (0, 0, 1)
    wrong, wg = owner(path, definition="e" * 64)
    with pytest.raises(m.BudgetConflict):
        wrong.balance(wg[m.Role.READ])
    stranger, sg = owner(path, ledger="elsewhere")
    with pytest.raises(m.BudgetCorrupt):
        stranger.balance(sg[m.Role.READ])
    with pytest.raises(FileExistsError):
        b.initialize(g[m.Role.CONFIGURE])


def race(functions):
    barrier = Barrier(len(functions))
    def call(fn):
        barrier.wait(timeout=5)
        try:
            return fn()
        except (api().BudgetConflict, api().BudgetDenied) as exc:
            return exc
    with ThreadPoolExecutor(max_workers=len(functions)) as pool:
        return list(pool.map(call, functions))


def test_competing_owners_serialize_capacity_and_once_only_claim(tmp_path):
    m = api()
    a, ga = configured(tmp_path)
    b, gb = owner(tmp_path / "budget.sqlite")
    r, s = req("one"), req("two")
    results = race((lambda: a.reserve(ga[m.Role.WORK], r), lambda: b.reserve(gb[m.Role.WORK], s)))
    assert sum(isinstance(v, m.BudgetDenied) for v in results) == 1
    winner = r if a.attempt(ga[m.Role.READ], "one") else s
    claims = race((lambda: a.claim(ga[m.Role.WORK], winner),
                   lambda: b.claim(gb[m.Role.WORK], winner)))
    assert sorted(c.fresh for c in claims) == [False, True]
    assert a.synthetic_dispatches + b.synthetic_dispatches == 1
    assert funds(a, ga[m.Role.READ]) == (0, 400_000, 100_000)


def test_suppressed_event_without_persisted_row_rolls_back(tmp_path, monkeypatch):
    m = api()
    b, g = configured(tmp_path)
    original = sqlite3.connect
    def suppressed(*args, **kw):
        db = original(*args, **kw)
        db.execute("CREATE TEMP TRIGGER silent BEFORE INSERT ON main.budget_event "
                   "BEGIN SELECT RAISE(IGNORE); END")
        return db
    with monkeypatch.context() as mp:
        mp.setattr(sqlite3, "connect", suppressed)
        with pytest.raises(m.BudgetCorrupt):
            b.reserve(g[m.Role.WORK], req())
    assert b.attempt(g[m.Role.READ], "one") is None
    assert funds(b, g[m.Role.READ]) == (0, 0, 500_000)


@pytest.mark.parametrize("operation", ["reserve", "claim", "settle"])
@pytest.mark.parametrize("committed", [False, True])
def test_uncertain_commit_recovers_status_without_sending(
    tmp_path, monkeypatch, operation, committed
):
    m = api()
    b, g = configured(tmp_path)
    r = req()
    if operation in ("claim", "settle"):
        b.reserve(g[m.Role.WORK], r)
    if operation == "settle":
        b.claim(g[m.Role.WORK], r)
    before = b.synthetic_dispatches
    original = sqlite3.connect
    class Interrupted(sqlite3.Connection):
        def commit(self):
            if committed:
                super().commit()
            raise sqlite3.OperationalError("synthetic acknowledgement loss")
    with monkeypatch.context() as mp:
        mp.setattr(sqlite3, "connect", lambda *a, **kw: original(*a, **kw, factory=Interrupted))
        grant = g[m.Role.RECONCILE if operation == "settle" else m.Role.WORK]
        with pytest.raises(m.BudgetUncertain):
            getattr(b, operation)(grant, r, *((cost(),) if operation == "settle" else ()))
    assert b.synthetic_dispatches == before
    other, og = owner(tmp_path / "budget.sqlite")
    observed = other.attempt(og[m.Role.READ], r.operation_key)
    expected = {"reserve": (None, "RESERVED"), "claim": ("RESERVED", "CLAIMED_HELD"),
                "settle": ("CLAIMED_HELD", "SETTLED")}[operation][committed]
    assert (observed.state if observed else None) == expected
    if operation == "claim" and committed:
        assert not other.claim(og[m.Role.WORK], r).fresh and other.synthetic_dispatches == 0


def test_reopen_rejects_unexpected_schema_and_corrupt_stored_record(tmp_path):
    m = api()
    b, g = configured(tmp_path)
    path = tmp_path / "budget.sqlite"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE INDEX unexpected ON budget_event(seq)")
    with pytest.raises(m.BudgetCorrupt):
        b.reserve(g[m.Role.WORK], req())
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DROP INDEX unexpected")
        db.execute("UPDATE budget_event SET payload=?", (b"{}",))
    with pytest.raises(m.BudgetCorrupt):
        b.balance(g[m.Role.READ])


def test_grant_rechecked_after_database_acquisition_and_connections_close(tmp_path, monkeypatch):
    m = api()
    b, g = configured(tmp_path)
    ticks = [NOW]
    controlled, cg = owner(tmp_path / "budget.sqlite", clock=lambda: ticks[-1])
    original = sqlite3.connect
    opened = []
    class Tracked(sqlite3.Connection):
        def execute(self, sql, *args, **kwargs):
            result = super().execute(sql, *args, **kwargs)
            if sql == "BEGIN IMMEDIATE":
                ticks.append(NOW + timedelta(hours=1))
            return result
    def connect(*a, **kw):
        connection = original(*a, **kw, factory=Tracked)
        opened.append(connection)
        return connection
    with monkeypatch.context() as mp:
        mp.setattr(sqlite3, "connect", connect)
        with pytest.raises(m.BudgetDenied):
            controlled.reserve(cg[m.Role.WORK], req())
    assert opened
    for connection in opened:
        with pytest.raises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")
    gc.collect()
    assert funds(b, g[m.Role.READ]) == (0, 0, 500_000)


def test_configuration_retry_returns_original_decision_after_new_work(tmp_path):
    m = api()
    b, g = owner(tmp_path / "budget.sqlite", initialize=True)
    initial = b.configure(g[m.Role.CONFIGURE], "micro", 400_000)
    b.reserve(g[m.Role.WORK], req())
    later, lg = owner(tmp_path / "budget.sqlite", clock=lambda: NOW + timedelta(minutes=1))
    repeated = later.configure(lg[m.Role.CONFIGURE], "micro", 400_000)
    assert initial == repeated and repeated.configured_at == NOW
    assert funds(later, lg[m.Role.READ]) == (0, 400_000, 0)


def test_storage_rejects_unknown_non_offline_mode_and_invalid_grant_scope(tmp_path):
    m = api()
    b, g = configured(tmp_path)
    with pytest.raises(ValueError):
        m.Scope.model_validate(dict(g[m.Role.READ].scope.model_dump(), mode="LIVE"))
    wrong = owner(tmp_path / "budget.sqlite", mission="other")[1][m.Role.READ]
    with pytest.raises(m.BudgetDenied):
        m.BudgetLedger(tmp_path / "budget.sqlite", g[m.Role.READ].scope, (wrong,))
    with pytest.raises(m.BudgetDenied):
        b.settle(g[m.Role.WORK], req(), cost())
    assert funds(b, g[m.Role.READ]) == (0, 0, 500_000)


def test_lifetime_attempt_limit_blocks_new_id_but_allows_settlement(tmp_path, monkeypatch):
    m = api()
    monkeypatch.setattr(m, "MAX_ATTEMPTS", 2)
    b, g = configured(tmp_path)
    for key in ("first", "second"):
        r = req(key, 1)
        b.reserve(g[m.Role.WORK], r)
        b.claim(g[m.Role.WORK], r)
        b.settle(g[m.Role.RECONCILE], r, cost(0, key))
    assert b.reserve(g[m.Role.WORK], req("second", 1)).state == "SETTLED"
    with pytest.raises(m.BudgetDenied):
        b.reserve(g[m.Role.WORK], req("third", 1))
    assert funds(b, g[m.Role.READ]) == (0, 0, 500_000)


def test_concurrent_release_and_claim_conserve_hold(tmp_path):
    m = api()
    b, g = configured(tmp_path)
    other, og = owner(tmp_path / "budget.sqlite")
    r = req()
    b.reserve(g[m.Role.WORK], r)
    outcomes = race((lambda: b.release(g[m.Role.WORK], r),
                     lambda: other.claim(og[m.Role.WORK], r)))
    assert sum(isinstance(o, m.BudgetConflict) for o in outcomes) == 1
    phase = b.attempt(g[m.Role.READ], "one").state
    if phase == "CLAIMED_HELD":
        assert other.synthetic_dispatches == 1
        assert funds(b, g[m.Role.READ]) == (0, 400_000, 100_000)
    else:
        assert phase == "RELEASED_UNSENT" and other.synthetic_dispatches == 0
        assert funds(b, g[m.Role.READ]) == (0, 0, 500_000)


def test_cost_record_uniqueness_spans_same_tenant_missions(tmp_path):
    m = api()
    path = tmp_path / "budget.sqlite"
    b, g = configured(tmp_path)
    b.reserve(g[m.Role.WORK], req())
    b.claim(g[m.Role.WORK], req())
    b.settle(g[m.Role.RECONCILE], req(), cost())
    for tenant, expected_success in (("public", False), ("other", True)):
        other, og = owner(path, tenant=tenant, mission="second")
        other.configure(og[m.Role.CONFIGURE], "micro", 500_000)
        other.reserve(og[m.Role.WORK], req())
        other.claim(og[m.Role.WORK], req())
        if expected_success:
            assert other.settle(og[m.Role.RECONCILE], req(), cost()).state == "SETTLED"
        else:
            with pytest.raises(m.BudgetConflict):
                other.settle(og[m.Role.RECONCILE], req(), cost())
            assert funds(other, og[m.Role.READ]) == (0, 400_000, 100_000)


def test_postwrite_prior_decision_mutation_rolls_back(tmp_path, monkeypatch):
    m = api()
    b, g = configured(tmp_path)
    original = sqlite3.connect
    def changed(*args, **kw):
        db = original(*args, **kw)
        db.execute("CREATE TEMP TRIGGER damaged AFTER INSERT ON main.budget_event "
                   "BEGIN UPDATE budget_event SET payload=x'7b7d' WHERE seq=1; END")
        return db
    with monkeypatch.context() as mp:
        mp.setattr(sqlite3, "connect", changed)
        with pytest.raises(m.BudgetCorrupt):
            b.reserve(g[m.Role.WORK], req())
    assert funds(b, g[m.Role.READ]) == (0, 0, 500_000)


def test_persisted_maximum_attempts_still_allow_an_existing_claim_and_settlement(tmp_path):
    import json

    m = api()
    b, g = configured(tmp_path)
    first = req("initial", 1)
    b.reserve(g[m.Role.WORK], first)
    with closing(sqlite3.connect(tmp_path / "budget.sqlite")) as db, db:
        body = json.loads(db.execute("SELECT payload FROM budget_event WHERE seq=2").fetchone()[0])
        for i in range(1, 1_024):
            body["write_id"] = f"{i:064x}"
            body["command"]["request"]["operation_key"] = f"fixture-{i}"
            wire = json.dumps(body, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
            db.execute("INSERT INTO budget_event VALUES ('public','m1',?,?,NULL)",
                       (i + 2, wire.encode()))
    with pytest.raises(m.BudgetDenied):
        b.reserve(g[m.Role.WORK], req("extra", 1))
    assert funds(b, g[m.Role.READ]) == (0, 1_024, 498_976)
    assert b.claim(g[m.Role.WORK], first).fresh
    assert b.settle(g[m.Role.RECONCILE], first, cost(1)).state == "SETTLED"
    assert funds(b, g[m.Role.READ]) == (1, 1_023, 498_976)


def test_committed_duplicate_reservations_race_leaves_single_hold(tmp_path):
    m = api()
    b, g = configured(tmp_path)
    other, og = owner(tmp_path / "budget.sqlite")
    r = req()
    receipts = race((lambda: b.reserve(g[m.Role.WORK], r),
                     lambda: other.reserve(og[m.Role.WORK], r)))
    assert receipts[0] == receipts[1] and receipts[0].state == "RESERVED"
    assert funds(b, g[m.Role.READ]) == (0, 400_000, 100_000)


def test_lock_timeout_does_not_change_state_or_dispatch(tmp_path):
    m = api()
    b, g = configured(tmp_path)
    with closing(sqlite3.connect(tmp_path / "budget.sqlite")) as db:
        db.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            b.reserve(g[m.Role.WORK], req())
    assert b.synthetic_dispatches == 0
    assert funds(b, g[m.Role.READ]) == (0, 0, 500_000)


def test_decreasing_clock_denies_new_write_without_forfeiting_hold(tmp_path):
    m = api()
    b, g = configured(tmp_path)
    r = req()
    b.reserve(g[m.Role.WORK], r)
    earlier, eg = owner(tmp_path / "budget.sqlite", clock=lambda: NOW - timedelta(seconds=1))
    with pytest.raises(m.BudgetDenied):
        earlier.claim(eg[m.Role.WORK], r)
    assert funds(b, g[m.Role.READ]) == (0, 400_000, 100_000)
    assert earlier.synthetic_dispatches == 0


def test_unchecked_string_amount_has_controlled_value_denial(tmp_path):
    m = api()
    b, g = configured(tmp_path)
    bad = req().model_copy(update={"maximum_micro_usd": "400000"})
    with pytest.raises(ValueError):
        b.reserve(g[m.Role.WORK], bad)
    assert b.attempt(g[m.Role.READ], "one") is None


@pytest.mark.parametrize("operation", ["initialize", "configure", "reserve", "release",
                                       "claim", "settle"])
@pytest.mark.parametrize("rollback", [False, True], ids=["no-op", "rollback"])
def test_false_normal_commit_never_acknowledges_a_fresh_decision(
    tmp_path, monkeypatch, operation, rollback
):
    m = api()
    path = tmp_path / "budget.sqlite"
    b, g = owner(path, initialize=operation != "initialize")
    r = req()
    if operation not in ("initialize", "configure"):
        b.configure(g[m.Role.CONFIGURE], "micro", 500_000)
    if operation in ("claim", "release", "settle"):
        b.reserve(g[m.Role.WORK], r)
    if operation == "settle":
        b.claim(g[m.Role.WORK], r)

    original = sqlite3.connect
    class Silent(sqlite3.Connection):
        def commit(self):
            if rollback:
                self.rollback()
    before = b.synthetic_dispatches
    with monkeypatch.context() as mp:
        mp.setattr(sqlite3, "connect", lambda *a, **kw: original(*a, **kw, factory=Silent))
        calls = {"initialize": (g[m.Role.CONFIGURE],),
                 "configure": (g[m.Role.CONFIGURE], "micro", 500_000),
                 "reserve": (g[m.Role.WORK], r), "release": (g[m.Role.WORK], r),
                 "claim": (g[m.Role.WORK], r), "settle": (g[m.Role.RECONCILE], r, cost())}
        with pytest.raises(m.BudgetUncertain):
            getattr(b, operation)(*calls[operation])
    assert b.synthetic_dispatches == before
    second, sg = owner(path)
    if operation == "initialize":
        with pytest.raises(m.BudgetCorrupt):
            second.balance(sg[m.Role.READ])
    elif operation == "configure":
        with pytest.raises(m.BudgetDenied):
            second.balance(sg[m.Role.READ])
    elif operation == "reserve":
        assert second.attempt(sg[m.Role.READ], r.operation_key) is None
    else:
        expected = "CLAIMED_HELD" if operation == "settle" else "RESERVED"
        assert second.attempt(sg[m.Role.READ], r.operation_key).state == expected
        if operation == "claim":
            assert second.claim(sg[m.Role.WORK], r).fresh
            assert b.synthetic_dispatches + second.synthetic_dispatches == 1


def test_same_clock_competing_commit_cannot_confirm_another_owners_claim(tmp_path, monkeypatch):
    m = api()
    b, g = configured(tmp_path)
    r = req()
    b.reserve(g[m.Role.WORK], r)
    other, og = owner(tmp_path / "budget.sqlite")
    original = sqlite3.connect
    class CompetingClaim(sqlite3.Connection):
        def commit(self):
            self.rollback()
            assert other.claim(og[m.Role.WORK], r).fresh
    next_writer = [CompetingClaim]
    def connect(*args, **kw):
        if next_writer:
            kw["factory"] = next_writer.pop()
        return original(*args, **kw)
    with monkeypatch.context() as mp:
        mp.setattr(sqlite3, "connect", connect)
        with pytest.raises(m.BudgetUncertain):
            b.claim(g[m.Role.WORK], r)
    assert b.synthetic_dispatches == 0 and other.synthetic_dispatches == 1
    assert other.attempt(og[m.Role.READ], r.operation_key).state == "CLAIMED_HELD"


@pytest.mark.parametrize("terminal", [False, True])
def test_confirmation_accepts_newer_decisions_without_dispatching_a_closed_claim(
    tmp_path, monkeypatch, terminal
):
    m = api()
    b, g = configured(tmp_path)
    r = req(amount=10)
    b.reserve(g[m.Role.WORK], r)
    other, og = owner(tmp_path / "budget.sqlite")
    original = sqlite3.connect
    class LaterAppend(sqlite3.Connection):
        def commit(self):
            super().commit()
            if terminal:
                other.settle(og[m.Role.RECONCILE], r, cost(0))
            else:
                other.reserve(og[m.Role.WORK], req("other", 5))
    next_writer = [LaterAppend]
    def connect(*args, **kw):
        if next_writer:
            kw["factory"] = next_writer.pop()
        return original(*args, **kw)
    with monkeypatch.context() as mp:
        mp.setattr(sqlite3, "connect", connect)
        observed = b.claim(g[m.Role.WORK], r)
    assert observed.fresh is (not terminal)
    assert observed.attempt.state == ("SETTLED" if terminal else "CLAIMED_HELD")
    assert b.synthetic_dispatches == int(not terminal)


def test_lost_postcommit_readback_remains_held_without_dispatch(tmp_path, monkeypatch):
    m = api()
    b, g = configured(tmp_path)
    r = req()
    b.reserve(g[m.Role.WORK], r)
    original = sqlite3.connect
    calls = []
    def connect(*args, **kw):
        calls.append(1)
        if len(calls) == 2:
            raise sqlite3.OperationalError("confirmation temporarily unavailable")
        return original(*args, **kw)
    with monkeypatch.context() as mp:
        mp.setattr(sqlite3, "connect", connect)
        with pytest.raises(m.BudgetUncertain):
            b.claim(g[m.Role.WORK], r)
    assert b.synthetic_dispatches == 0
    assert b.attempt(g[m.Role.READ], r.operation_key).state == "CLAIMED_HELD"
    assert not b.claim(g[m.Role.WORK], r).fresh


def test_preconfirmation_store_format_is_refused_on_reopen(tmp_path):
    m = api()
    path = tmp_path / "budget.sqlite"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE budget_store (version INTEGER PRIMARY KEY CHECK(version=1), "
                   "ledger_id TEXT NOT NULL)")
        db.execute("INSERT INTO budget_store VALUES (1,'lab')")
    path.chmod(0o600)
    b, g = owner(path)
    with pytest.raises(m.BudgetCorrupt):
        b.configure(g[m.Role.CONFIGURE], "micro", 1)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT * FROM budget_store").fetchall() == [(1, "lab")]


def test_claim_commit_confirmed_after_grant_expiry_cannot_simulate(tmp_path, monkeypatch):
    m = api()
    path = tmp_path / "budget.sqlite"
    b, g = configured(tmp_path)
    r = req()
    b.reserve(g[m.Role.WORK], r)
    ticks = [NOW]
    controlled, cg = owner(path, clock=lambda: ticks[-1])
    original = sqlite3.connect
    class Expiring(sqlite3.Connection):
        def commit(self):
            super().commit()
            ticks.append(NOW + timedelta(hours=1))
    with monkeypatch.context() as mp:
        mp.setattr(sqlite3, "connect", lambda *a, **kw: original(*a, **kw, factory=Expiring))
        with pytest.raises(m.BudgetDenied):
            controlled.claim(cg[m.Role.WORK], r)
    assert controlled.synthetic_dispatches == 0
    assert b.attempt(g[m.Role.READ], r.operation_key).state == "CLAIMED_HELD"
    assert not b.claim(g[m.Role.WORK], r).fresh
