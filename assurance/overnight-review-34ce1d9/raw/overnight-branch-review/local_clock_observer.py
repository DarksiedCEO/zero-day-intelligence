"""Exercise the public accounting API using a deterministic clock with a counter observer."""
from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
import sys
import tempfile
import threading
import traceback

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "src")]
from mission_budget_lab import BudgetLedger, Grant, Request, Role, Scope

now = datetime(2026, 1, 1, tzinfo=UTC)
scope = Scope(mode="OFFLINE_SIMULATION", ledger_id="lab", tenant_id="synthetic",
              mission_id="observer", definition_sha256="a" * 64)
grants = {role: Grant(scope=scope, role=role, expires_at=now + timedelta(hours=1))
          for role in Role}
observations = []

def clock():
    observations.append(book.synthetic_dispatches)
    return now

run = Path(tempfile.mkdtemp(prefix="clock-", dir=HERE)) / "observer.sqlite"
book = BudgetLedger(run, scope, tuple(grants.values()), clock=clock)
book.initialize(grants[Role.CONFIGURE])
book.configure(grants[Role.CONFIGURE], "micro", 10)
request = Request(operation_key="one", request_sha256="b"*64,
                  maximum_micro_usd=5, tariff_id="synthetic-v1", adapter_id="counter-v1")
book.reserve(grants[Role.WORK], request)
thread = threading.Thread(target=book.claim, args=(grants[Role.WORK], request), daemon=True)
thread.start()
thread.join(1)
stack = traceback.extract_stack(sys._current_frames()[thread.ident]) if thread.is_alive() else []
print(json.dumps({"python": sys.version.split()[0], "observer_calls_completed": len(observations),
                  "claim_returned_within_one_second": not thread.is_alive(),
                  "suspended_call_chain": [[Path(item.filename).name, item.name, item.lineno]
                                           for item in stack]}, sort_keys=True))
