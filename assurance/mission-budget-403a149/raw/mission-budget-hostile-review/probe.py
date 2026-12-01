"""Controlled SQLite commit-ack fault; synthetic counter only, no external dispatch."""
from pathlib import Path
import sys,sqlite3,json,tempfile,hashlib,datetime
from datetime import UTC,timedelta
R=Path(__file__).resolve().parents[2];sys.path[:0]=[str(R/'tools'),str(R/'src')]
import mission_budget_lab as m
P=Path(__file__).resolve().parent;NOW=datetime.datetime(2026,1,1,tzinfo=UTC)
def owner(path):
 scope=m.Scope(mode='OFFLINE_SIMULATION',ledger_id='lab',tenant_id='tenant',mission_id='m1',definition_sha256='a'*64)
 grants={role:m.Grant(scope=scope,role=role,expires_at=NOW+timedelta(hours=1)) for role in m.Role}
 return m.BudgetLedger(path,scope,tuple(grants.values()),clock=lambda:NOW),grants
rows=[];original=sqlite3.connect
for fault in ['none','normal_return_no_commit','normal_return_rollback']:
 with tempfile.TemporaryDirectory(prefix='budget-',dir=P) as temp:
  path=Path(temp)/'budget.sqlite';a,ga=owner(path);a.initialize(ga[m.Role.CONFIGURE]);a.configure(ga[m.Role.CONFIGURE],'micro',500000)
  request=m.Request(operation_key='one',request_sha256='b'*64,maximum_micro_usd=400000,tariff_id='synthetic-v1',adapter_id='counter-v1');a.reserve(ga[m.Role.WORK],request)
  class SuppressedCommit(sqlite3.Connection):
   def commit(self):
    if fault=='normal_return_rollback':self.rollback()
    return None
  if fault!='none':sqlite3.connect=lambda *args,**kw:original(*args,**kw,factory=SuppressedCommit)
  try:first=a.claim(ga[m.Role.WORK],request)
  finally:sqlite3.connect=original
  b,gb=owner(path);reopened=b.attempt(gb[m.Role.READ],'one');second=b.claim(gb[m.Role.WORK],request)
  row={'fault':fault,'first_fresh':first.fresh,'first_returned_state':first.attempt.state,'persisted_after_first':reopened.state,'second_fresh':second.fresh,'first_dispatch_count':a.synthetic_dispatches,'second_dispatch_count':b.synthetic_dispatches,'total_synthetic_dispatch_count':a.synthetic_dispatches+b.synthetic_dispatches}
  if fault=='none':assert row['total_synthetic_dispatch_count']==1 and not second.fresh
  else:assert row['total_synthetic_dispatch_count']==2 and reopened.state=='RESERVED' and second.fresh
  rows.append(row)
(P/'results.json').write_text(json.dumps({'observed_at':datetime.datetime.now(UTC).isoformat(),'cases':rows,'source_sha256':hashlib.sha256((R/'tools/mission_budget_lab.py').read_bytes()).hexdigest()},indent=2)+'\n');print(json.dumps(rows,indent=2))
