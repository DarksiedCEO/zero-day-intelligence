"""Exercise only the unintegrated synthetic accounting owner over fresh SQLite files."""

import gc
import importlib
import sqlite3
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


def req(key="one", amount=400_000, payload="b" * 64):
    return api().Request(operation_key=key, request_sha256=payload, maximum_micro_usd=amount,
                         tariff_id="synthetic-v1", adapter_id="counter-v1")


def cost(amount=120_000, key="bill-1", evidence="c" * 64):
    return api().Cost(actual_micro_usd=amount, record_id=key, evidence_sha256=evidence)


def funds(b, grant):
    balance = b.balance(grant)
    return balance.spent, balance.held, balance.available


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
def test_uncertain_commit_recovers_status_without_sending(tmp_path, monkeypatch, operation, committed):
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
