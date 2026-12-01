"""Builder's response to the original two SQLite fault observations."""
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sqlite3
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

here = Path(__file__).resolve().parent
root = here.parents[2]
sys.path[:0] = [str(root / "tools"), str(root / "src")]
helpers = runpy.run_path(str(root / "tests/test_mission_budget_lab.py"))
m = helpers["api"]()
results = []
for fault in ("healthy", "no_commit", "silent_rollback"):
    with TemporaryDirectory(dir=here) as directory:
        ledger, grants = helpers["configured"](Path(directory))
        request = helpers["req"]()
        ledger.reserve(grants[m.Role.WORK], request)
        original = sqlite3.connect
        class Silent(sqlite3.Connection):
            def commit(self):
                if fault == "silent_rollback":
                    self.rollback()
        with ExitStack() as stack:
            if fault != "healthy":
                stack.enter_context(patch.object(sqlite3, "connect",
                    lambda *args, **kw: original(*args, **kw, factory=Silent)))
            try:
                first = ledger.claim(grants[m.Role.WORK], request)
                outcome = ["acknowledged", first.fresh]
            except m.BudgetUncertain:
                outcome = ["BudgetUncertain", None]
        second, sg = helpers["owner"](Path(directory) / "budget.sqlite")
        status = second.attempt(sg[m.Role.READ], "one").state
        ack = second.claim(sg[m.Role.WORK], request)
        results.append({"fault":fault, "first":outcome, "first_count":ledger.synthetic_dispatches,
                        "state_after_first":status, "second_fresh":ack.fresh,
                        "second_count":second.synthetic_dispatches})
        assert ledger.synthetic_dispatches + second.synthetic_dispatches == 1
        assert ack.fresh == (fault != "healthy")
        if fault != "healthy":
            assert status == "RESERVED" and outcome == ["BudgetUncertain", None]
print(json.dumps({"runtime":sys.version,"subject_sha256":sha256((root/"tools/mission_budget_lab.py").read_bytes()).hexdigest(),"observations":results},indent=2))
