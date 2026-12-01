"""Additional pure SQLite controls against the retained reviewed source snapshot."""
from pathlib import Path
import sys,importlib.util,json,tempfile,datetime
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC,timedelta
P=Path(__file__).resolve().parent;R=P.parents[1];sys.path.insert(0,str(R/'src'))
spec=importlib.util.spec_from_file_location('reviewed_budget_snapshot',P/'subject/tools__mission_budget_lab.py');m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
NOW=datetime.datetime(2026,1,1,tzinfo=UTC)
def owner(path,tenant='a',mission='m'):
 scope=m.Scope(mode='OFFLINE_SIMULATION',ledger_id='lab',tenant_id=tenant,mission_id=mission,definition_sha256='a'*64)
 g={r:m.Grant(scope=scope,role=r,expires_at=NOW+timedelta(hours=1)) for r in m.Role}
 return m.BudgetLedger(path,scope,tuple(g.values()),clock=lambda:NOW),g
def req(key):return m.Request(operation_key=key,request_sha256='b'*64,maximum_micro_usd=100000,tariff_id='synthetic-v1',adapter_id='counter-v1')
rows=[]
with tempfile.TemporaryDirectory(dir=P,prefix='additional-') as t:
 path=Path(t)/'store.sqlite';b,g=owner(path);b.initialize(g[m.Role.CONFIGURE]);b.configure(g[m.Role.CONFIGURE],'micro',500000)
 for tenant,mission in [('a','other'),('b','m')]:
  x,xg=owner(path,tenant,mission);x.configure(xg[m.Role.CONFIGURE],'micro',500000);x.reserve(xg[m.Role.WORK],req('shared'));assert x.balance(xg[m.Role.READ]).held==100000
 b.reserve(g[m.Role.WORK],req('shared'));assert b.balance(g[m.Role.READ]).held==100000
 rows.append({'control':'same_operation_key_scope_separation','result':'PASS','scopes':3})
 for name,grant,request in [('copied_grant',g[m.Role.WORK].model_copy(),req('bad')),('unchecked_negative_amount',g[m.Role.WORK],req('bad').model_copy(update={'maximum_micro_usd':-1})),('unchecked_bool_amount',g[m.Role.WORK],req('bad').model_copy(update={'maximum_micro_usd':True}))]:
  try:b.reserve(grant,request)
  except (m.BudgetDenied,ValueError):rows.append({'control':name,'result':'DENIED'})
  else:raise AssertionError(name+' admitted')
 # Independent SQLite connections contend for remaining400000; exactly four distinct reserves win.
 def reserve(i):
  x,xg=owner(path)
  try:x.reserve(xg[m.Role.WORK],req('race'+str(i)));return 'reserved'
  except m.BudgetDenied:return 'denied'
 with ThreadPoolExecutor(max_workers=8) as pool:out=list(pool.map(reserve,range(8)))
 assert out.count('reserved')==4 and b.balance(g[m.Role.READ]).held==500000
 rows.append({'control':'eight_competing_reservations','result':'PASS','reserved':4,'denied':4,'held':500000})
 def claim(i):
  x,xg=owner(path);c=x.claim(xg[m.Role.WORK],req('shared'));return c.fresh,x.synthetic_dispatches
 with ThreadPoolExecutor(max_workers=8) as pool:out=list(pool.map(claim,range(8)))
 assert sum(x[0] for x in out)==1 and sum(x[1] for x in out)==1
 rows.append({'control':'eight_competing_claims_healthy_commit','result':'PASS','fresh':1,'synthetic_dispatches':1})
(P/'additional-results.json').write_text(json.dumps(rows,indent=2)+'\n');print(json.dumps(rows,indent=2))
