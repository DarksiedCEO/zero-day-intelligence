"""Observe executed SQLite statements without changing Ledger's write or rollback methods."""
import json
import sqlite3
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path.cwd() / 'src'))
from zero_day.ledger import BudgetExhausted, Ledger, Stage

with TemporaryDirectory() as location:
    ledger = Ledger(Path(location) / 'own.sqlite')
    ledger.register('tenant', 'mission', 'a' * 64, max_steps=1)
    first = ledger.append('tenant', 'mission', 'start', Stage.STARTED, {})
    statements = []
    real_connect = sqlite3.connect

    def trace_connect(*args, **kwargs):
        connection = real_connect(*args, **kwargs)
        connection.set_trace_callback(statements.append)
        return connection

    with patch('sqlite3.connect', trace_connect):
        try:
            ledger.append('tenant', 'mission', 'scout', Stage.SCOUTED, {})
        except BudgetExhausted:
            pass
        else:
            raise AssertionError('exhausted append succeeded')
    assert ledger.history('tenant', 'mission') == [first]
    tokens = [s.strip().split()[0].upper() for s in statements]
    assert 'SELECT' in tokens and tokens[-1] == 'ROLLBACK'
    assert set(tokens).isdisjoint({'INSERT', 'UPDATE', 'DELETE', 'REPLACE'})
    print(json.dumps({'exception': 'BudgetExhausted', 'unchanged_events': 1, 'statements': tokens}))
