"""Use untouched test bytes, retained audit IDs and forced GC under -Werror."""
import gc
import hashlib
import json
from collections import Counter
from contextlib import closing
from pathlib import Path
import re
import runpy
import sqlite3
import sys
from tempfile import TemporaryDirectory

out = Path(__file__).resolve().parent
root = out.parents[2]
sys.path.insert(0, str(root / "src"))
import pytest

ledger = runpy.run_path(str(out / "snapshot/tests/test_ledger.py"))
ack = runpy.run_path(str(out / "snapshot/tests/test_persistence_ack.py"))
origin = {}
opened = Counter()
rows = []
case = None

def allocation(event, args):
    if event == "sqlite3.connect/handle":
        caller = sys._getframe(1)
        path = Path(caller.f_code.co_filename)
        site = f"{path.name}:{caller.f_lineno}"
        origin[id(args[0])] = site
        opened[site] += 1

def warning(report):
    if type(report.exc_value) != ResourceWarning or "unclosed database" not in str(report.exc_value):
        sys.__unraisablehook__(report)
        rows.append({"unexpected_unraisable": str(report.exc_value)})
        return
    address = int(re.search(r"0x[0-9a-f]+", str(report.exc_value))[0], 16)
    rows.append({"case":case, "allocation":origin.get(address), "warning":str(report.exc_value)})

def run(func, *args, patch=False):
    global case
    case = func.__name__
    with TemporaryDirectory(dir=out) as directory, pytest.MonkeyPatch.context() as mp:
        func(Path(directory), *args, *((mp,) if patch else ()))
    gc.collect()

gc.collect()
sys.addaudithook(allocation)
sys.unraisablehook = warning
gc.disable()   # choose the observation point explicitly, independent of other test allocations
def open_control():
    with sqlite3.connect(":memory:") as db:
        db.execute("SELECT 1")
    assert db.execute("SELECT 1").fetchone() == (1,)
def closed_control():
    with closing(sqlite3.connect(":memory:")) as db, db:
        db.execute("SELECT 1")
    with pytest.raises(sqlite3.ProgrammingError):
        db.execute("SELECT 1")
for func in (open_control, closed_control):
    case = func.__name__
    func()
    gc.collect()

run(ledger["test_chain_and_idempotent_stage"])
run(ledger["test_corrupt_payload_or_truncated_chain_fails_on_reopen"])
run(ledger["test_pending_budget_corruption_is_detected_on_reopen"])
for value in ledger["test_sqlite_damaged_payload_reports_ledger_corruption"].pytestmark[0].args[1]:
    run(ledger["test_sqlite_damaged_payload_reports_ledger_corruption"], value)
for encoding in ("UTF-8", "UTF-16le", "UTF-16be"):
    run(ledger["test_existing_sqlite_encoding_round_trips_exact_limit"], encoding)
for column in ("event_id","payload"):
    run(ledger["test_invalid_sqlite_text_is_reported_as_corruption"], column)
run(ledger["test_older_sqlite_length_projection_preserves_byte_cap"], patch=True)
for name in ("test_sqlite_suppressed_registration_is_not_acknowledged",
             "test_sqlite_suppressed_reservation_is_not_acknowledged",
             "test_sqlite_suppressed_pending_consumption_cannot_finalize",
             "test_sqlite_after_insert_deletion_cannot_return_event",
             "test_sqlite_append_cannot_acknowledge_trigger_widened_budget"):
    run(ack[name])
for table, op in [("events","INSERT"),("missions","UPDATE")]:
    run(ack["test_sqlite_suppressed_append_rolls_back_without_event_ack"], table, op)
run(ack["test_suppressed_reservation_never_dispatches_cognitive_worker"], patch=True)
gc.enable()
gc.collect()
sys.unraisablehook = sys.__unraisablehook__
counts = Counter(r.get("allocation") for r in rows)
summary = {"runtime":sys.version, "allocated":opened,"warning_count_by_allocation":counts,"raw":rows,
           "snapshots":{p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in (out / "snapshot/tests").glob("*.py")}}
print(json.dumps(summary, indent=2))
assert sum(n for site,n in counts.items() if site.startswith("test_")) == 0
assert sum(n for site,n in counts.items() if site.startswith("probe.py:")) == 1
assert sum(n for site,n in counts.items() if site.startswith("ledger.py:")) == 0
assert sum(counts.values()) == 1

reference = json.loads((out.parent / "trace314.json").read_text())
expected = {}
for site, n in reference["allocated"].items():
    file, line = site.split(":")
    # A new import adds one line in test_ledger; the other source locations are stable.
    new_line = int(line) + (file == "test_ledger.py")
    expected[f"{file}:{new_line}"] = n
assert opened == expected
assert len(rows) == 1 and rows[0]["case"] == "open_control"
assert opened["ledger.py:258"] == 116
assert sum(n for site, n in opened.items() if site.startswith("test_")) == 29
for p in (out / "snapshot/tests").glob("*.py"):
    assert p.read_bytes() == (root / "tests" / p.name).read_bytes()
assert hashlib.sha256((root / "src/zero_day/ledger.py").read_bytes()).hexdigest() == "0a7393c3b8f02805fef4a8f1a0df56817f09910b805605882b22d259083ad16c"
