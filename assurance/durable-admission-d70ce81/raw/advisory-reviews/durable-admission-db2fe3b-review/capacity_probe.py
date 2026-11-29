from types import SimpleNamespace
from unittest.mock import patch
from psycopg import sql
import zero_day.durable_source_gate as d
gate = object.__new__(d.DurableSourceGate)
gate._table = sql.Identifier("genesis_review", "source_admissions_v1")
class PayloadRead(Exception): pass
class MetadataOnly:
    calls = 0
    def execute(self, statement, args):
        self.calls += 1
        if self.calls > 1: raise PayloadRead
        return SimpleNamespace(fetchall=lambda: [("existing", 1, 88, 64)])
db = MetadataOnly()
with patch.object(d, "MAX_ADMISSIONS", 1):
    try: gate._rows(db, "tenant")
    except PayloadRead: print(f"At full one-row tenant capacity: query {db.calls} requested the receipt payload.")
