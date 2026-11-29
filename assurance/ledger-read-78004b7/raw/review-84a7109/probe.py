"""Pure adversarial SQLite controls over the exact pinned ledger blob."""
from pathlib import Path
import hashlib,importlib.util,json,sqlite3,sys,tempfile
from types import SimpleNamespace

O=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('reviewed_ledger',O/'blobs/src/zero_day/ledger.py');m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
results=[]
def record(name,fn):
 try:detail=fn();results.append({'name':name,'result':'CONTROL_PASSED','detail':detail})
 except BaseException as exc:results.append({'name':name,'result':'CONTROL_FAILED','type':type(exc).__name__,'message':str(exc)})
def fixture(directory,encoding):
 path=Path(directory)/'ledger.sqlite'
 with sqlite3.connect(path) as db:
  db.execute("PRAGMA encoding='"+encoding+"'");db.execute('CREATE TABLE keeper(n INTEGER)')
 ledger=m.Ledger(path);ledger.register('t','m','a'*64,max_steps=3);return ledger

def exact_limit(encoding,older):
 with tempfile.TemporaryDirectory(dir=O) as directory:
  ledger=fixture(directory,encoding);original=sqlite3.sqlite_version_info
  try:
   if older:sqlite3.sqlite_version_info=(3,42,0)
   event=ledger.append('t','m','first',m.Stage.STARTED,{'v':'x'*(m.MAX_PAYLOAD_BYTES-len('{"v":""}'))})
   assert len(event.payload_json.encode())==m.MAX_PAYLOAD_BYTES
   assert m.Ledger(ledger.path).history('t','m')==[event]
  finally:sqlite3.sqlite_version_info=original
 return {'encoding':encoding,'fallback_branch':older,'exact_bytes':m.MAX_PAYLOAD_BYTES}

FAULTS={
 'payload_oversize':('UPDATE events SET payload=?',('x'*(m.MAX_PAYLOAD_BYTES+1),)),
 'payload_blob':('UPDATE events SET payload=zeroblob(1048577)',()),
 'header_blob':('UPDATE missions SET max_steps=zeroblob(1048577)',()),
 'header_hugehash':('UPDATE missions SET last_hash=?',('a'*1048577,)),
 'event_scalar_blob':('UPDATE events SET seq=zeroblob(1048577)',()),
 'event_hugeid':('UPDATE events SET event_id=?',('a'*1048577,)),
 'pending_hugeid':('UPDATE pending SET event_id=?',('a'*1048577,)),
}
def bounded_fault(encoding,fault):
 with tempfile.TemporaryDirectory(dir=O) as directory:
  ledger=fixture(directory,encoding);ledger.append('t','m','first',m.Stage.STARTED,{})
  ledger.reserve_execution('t','m','second',m.Stage.SCOUTED)
  with ledger._db() as db:
   query,params=FAULTS[fault];db.execute(query,params);queries=[]
   def execute(q,params=()):
    assert 'THEN payload END' not in q,'body queried before metadata denial'
    queries.append(q)
    return db.execute(q,params)
   try:ledger._history(SimpleNamespace(execute=execute),'t','m')
   except m.LedgerCorruption:pass
   else:raise AssertionError('corrupt metadata accepted')
 return {'encoding':encoding,'fault':fault,'body_requested':False,'metadata_queries':len(queries)}

def same_size_change():
 with tempfile.TemporaryDirectory(dir=O) as directory:
  ledger=fixture(directory,'UTF-8');ledger.append('t','m','first',m.Stage.STARTED,{})
  with ledger._db() as db:
   def execute(q,p=()):
    if 'THEN payload END' in q:db.execute("UPDATE events SET payload='[]'")
    return db.execute(q,p)
   try:ledger._history(SimpleNamespace(execute=execute),'t','m')
   except m.LedgerCorruption as e:assert str(e)=='invalid event history'
   else:raise AssertionError('same-size mutation accepted')
 return {'actual_same_transaction_sql_change':True,'result':'LedgerCorruption'}

def duplicate_header():
 with tempfile.TemporaryDirectory(dir=O) as directory:
  ledger=fixture(directory,'UTF-8')
  with ledger._db() as db:
   db.execute('ALTER TABLE missions RENAME TO old_missions')
   db.execute('CREATE TABLE missions AS SELECT * FROM old_missions')
   db.execute('INSERT INTO missions SELECT * FROM old_missions')
   seen=[]
   def execute(q,p=()):
    assert ' FROM events ' not in q and 'THEN payload END' not in q
    rows=db.execute(q,p).fetchall();seen.append(len(rows));return SimpleNamespace(fetchall=lambda:rows)
   try:ledger._history(SimpleNamespace(execute=execute),'t','m')
   except m.LedgerCorruption:pass
   else:raise AssertionError('duplicate header accepted')
   assert seen==[2]
 return {'read_limit':2,'result':'LedgerCorruption'}

for encoding in ['UTF-8','UTF-16le','UTF-16be']:
 for older in [False,True]:record('exact-limit-'+encoding+('-fallback' if older else '-current'),lambda e=encoding,o=older:exact_limit(e,o))
 for fault in FAULTS:record('metadata-'+encoding+'-'+fault,lambda e=encoding,f=fault:bounded_fault(e,f))
record('body-same-size-substitution',same_size_change)
record('duplicate-header-pre-body',duplicate_header)
value={'sqlite_engine':sqlite3.sqlite_version,'python':sys.version,'reviewed_blob_sha256':hashlib.sha256((O/'blobs/src/zero_day/ledger.py').read_bytes()).hexdigest(),'results':results,'native_postgresql_executed':False,'limits':['SQLite SQL engine and explicit same-connection mutation; no native PostgreSQL execution or actual concurrent TOCTOU writer.','Older branch simulated by version tuple, actual linked SQLite engine unchanged.']}
(O/'probe-results.json').write_text(json.dumps(value,indent=2)+'\n')
print(json.dumps({'controls':len(results),'failed':[x for x in results if x['result']!='CONTROL_PASSED']}))
raise SystemExit(any(x['result']!='CONTROL_PASSED' for x in results))
