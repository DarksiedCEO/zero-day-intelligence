"""Actual owned PostgreSQL schedules; instrumentation delegates to every real operation."""
from pathlib import Path
import dataclasses,datetime,hashlib,json,subprocess,sys,threading,time,traceback
from types import SimpleNamespace
from uuid import uuid4

R=Path.cwd();O=Path(__file__).resolve().parent
PIN='7c999f712181b81af5b6304de85f317e48cd3068';TREE='6d62927c2602ee3e8b20cd32ce3a984a893ba643'
sys.path.insert(0,str(R/'tools'))
from postgres_lab import owned_postgres_session
from zero_day.contracts import Mission
from zero_day.controller import laboratory_principals
from zero_day.durable_source_gate import DurableSourceGate
from zero_day.evidence import EvidenceAuthority
from zero_day.forecast_book import CaseProbability,ResolutionAuthority,ScoringAuthority,SubmissionAuthority,forecast_digest
from zero_day.isolated_synthesis import IsolatedSynthesizer
from zero_day.isolation import SandboxRunner
from zero_day.postgres import PostgresLedger
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.source_controller import SourceController,SourcePreparationRequest
from zero_day.source_gate import ObservationRef,SourceManifest
from zero_day.source_import import SourceImporter
import zero_day

NOW=datetime.datetime(2026,11,29,12,0,0,123456,tzinfo=datetime.UTC)
RAW=b'{"format_version":1,"synthetic":true,"statement":"public","value":0.8,"baseline_probability":0.5}'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):return subprocess.check_output(['/usr/bin/git',*a],cwd=R,text=True).strip()
def emit(n,v):(O/n).write_text(json.dumps(v,indent=2,default=str)+'\n')
def identity():
 assert git('rev-parse','HEAD')==PIN and git('rev-parse','HEAD^{tree}')==TREE and git('status','--porcelain')==''
 package=Path(zero_day.__file__).resolve().parent
 assert package.is_relative_to(R/'.venv')
 files={str(p.relative_to(R)):sha(p) for p in sorted((R/'src/zero_day').glob('*.py'))}
 assert len(files)==27
 for name,h in files.items():assert sha(package/Path(name).name)==h==hashlib.sha256(subprocess.check_output(['/usr/bin/git','show',PIN+':'+name],cwd=R)).hexdigest()
 return {'commit':PIN,'tree':TREE,'tracked_clean':True,'source_files':files,'installed_package':str(package),'interpreter':sys.executable,'interpreter_sha256':sha(Path(sys.executable).resolve()),'harness_sha256':sha(R/'tools/postgres_lab.py'),'postgres_binaries':{n:sha(R/'artifacts/postgres-lab/install/bin'/n) for n in ['postgres','initdb','pg_ctl','psql']}}

def lab(config,label):
 schema='genesis_'+uuid4().hex;ea=EvidenceAuthority();sa=SubmissionAuthority()
 e=PostgresEvidenceLedger(config,schema=schema,authority=ea)
 b=PostgresForecastBook(config,schema=schema,submission_authority=sa,resolution_authority=ResolutionAuthority(),scoring_authority=ScoringAuthority())
 g=DurableSourceGate(e,b,evidence_authority=ea,submission_authority=sa,clock=lambda:NOW)
 bound=SourceImporter(e,clock=lambda:NOW).import_bound_bytes('source','t','obs',RAW,hashlib.sha256(RAW).hexdigest(),authority=ea)
 mf=SourceManifest(refs=(ObservationRef.from_binding(g.scope,bound),))
 mission=Mission(tenant_id='t',mission_id='mission',cutoff=NOW+datetime.timedelta(seconds=20),max_steps=3,max_generations=1,max_candidates=3,max_counterqueries=0)
 request=SourcePreparationRequest(format_version=3,mission=mission,manifest=mf,baseline_name='public-half',baseline=(CaseProbability(case_id='case',probability=.5),))
 ledger=PostgresLedger(config,schema=schema);sandbox=SandboxRunner();workers=[];startups=[]
 actualrun=sandbox.run;actualstartup=sandbox.self_test
 def startup(*a,**kw):
  report=actualstartup(*a,**kw);startups.append(dataclasses.asdict(report));return report
 def run(argv,**kw):
  result=actualrun(argv,**kw)
  if len(argv)==4 and argv[1]=='-I' and Path(argv[2]).name=='worker.py':
   workers.append({'argv':argv,'read_roots':kw.get('read_roots'),'input':json.loads(Path(argv[3]).read_text()),'result':dataclasses.asdict(result)})
  return result
 sandbox.self_test=startup;sandbox.run=run
 c=SourceController(ledger,g,sandbox)
 return SimpleNamespace(config=config,label=label,schema=schema,ea=ea,sa=sa,e=e,b=b,g=g,ledger=ledger,sandbox=sandbox,controller=c,request=request,grants=laboratory_principals(mission,now=NOW),workers=workers,startups=startups)

def launch(name,fn,results):
 def task():
  try:
   v=fn();results[name]={'status':'RETURNED','value':v.model_dump(mode='json') if hasattr(v,'model_dump') else str(v)}
  except BaseException as exc:results[name]={'status':'RAISED','type':type(exc).__name__,'message':str(exc),'traceback':traceback.format_exc()}
 th=threading.Thread(name=name,target=task);th.start();return th

def await_event(event,label):
 if not event.wait(4):raise AssertionError('event timeout: '+label)

def blocking(config,waiter,holder):
 deadline=time.monotonic()+.7;samples=[]
 while time.monotonic()<deadline:
  with config.connect() as db:
   row=db.execute('SELECT pid,wait_event_type,wait_event,pg_blocking_pids(pid),query FROM pg_stat_activity WHERE pid=%s',(waiter,)).fetchone()
  if row:
   samples.append(list(row))
   if row[1]=='Lock' and holder in row[3]:return {'waiter':waiter,'holder':holder,'samples':samples,'actual_blocking_observed':True}
  time.sleep(.01)
 raise AssertionError('actual SQL blocking not observed '+repr(samples))

def inspect(l):
 def read(fn):
  try:
   v=fn();return {'status':'RETURNED','value':v.model_dump(mode='json') if hasattr(v,'model_dump') else str(v)}
  except Exception as e:return {'status':'RAISED','type':type(e).__name__,'message':str(e)}
 return {'schema':l.schema,'worker_dispatches':len(l.workers),'startups':l.startups,'workers':l.workers,'history':[x.model_dump(mode='json') if hasattr(x,'model_dump') else dataclasses.asdict(x) for x in l.ledger.history('t','mission')],'pending':l.ledger.has_pending('t','mission'),'evidence_state':l.e.get('source','t').state.value,'historical':read(lambda:l.controller.historical(l.request,principals=l.grants)),'current_prepare':read(lambda:l.controller.prepare(l.request,principals=l.grants)),'book':read(lambda:l.b.frozen('t','mission',authority=l.sa))}

def schedule(config,order):
 l=lab(config,order);results={};events={n:threading.Event() for n in ['worker_done','worker_continue','held','unlock','attempted']};pids={};threads=[]
 original=IsolatedSynthesizer._synthesize;lock=l.e._lock_tenant;eligible=l.g._eligible_locked
 def synthesis(service,*a,**kw):
  value=original(service,*a,**kw)
  if order=='retraction-first':events['worker_done'].set();await_event(events['worker_continue'],'worker_continue')
  return value
 def tenant_lock(db,tenant):
  who=threading.current_thread().name
  if order=='retraction-first' and who=='prepare' and events['worker_done'].is_set():pids['waiter']=db.info.backend_pid;events['attempted'].set()
  if order=='freeze-first' and who=='retract':pids['waiter']=db.info.backend_pid;events['attempted'].set()
  result=lock(db,tenant)
  if order=='retraction-first' and who=='retract' and not events['held'].is_set():pids['holder']=db.info.backend_pid;events['held'].set();await_event(events['unlock'],'unlock')
  return result
 def eligible_locked(db,*a):
  value=eligible(db,*a)
  if order=='freeze-first':pids['holder']=db.info.backend_pid;events['held'].set();await_event(events['unlock'],'unlock')
  return value
 IsolatedSynthesizer._synthesize=synthesis;l.e._lock_tenant=tenant_lock;l.g._eligible_locked=eligible_locked
 observation=None
 try:
  threads.append(launch('prepare',lambda:l.controller.prepare(l.request,principals=l.grants),results))
  if order=='retraction-first':await_event(events['worker_done'],'worker_done')
  else:await_event(events['held'],'freeze tenant lock')
  threads.append(launch('retract',lambda:l.e.retract('source','t',authority=l.ea),results))
  if order=='retraction-first':await_event(events['held'],'retract tenant lock');events['worker_continue'].set()
  await_event(events['attempted'],'waiting backend')
  observation=blocking(config,pids['waiter'],pids['holder'])
 finally:
  events['unlock'].set();events['worker_continue'].set()
  for th in threads:th.join(8)
  IsolatedSynthesizer._synthesize=original;l.e._lock_tenant=lock;l.g._eligible_locked=eligible
 assert not any(t.is_alive() for t in threads),'thread still live'
 state=inspect(l)
 result={'order':order,'results':results,'blocking':observation,'state':state}
 emit(order+'.json',result)
 assert len(l.workers)==len(l.startups)==1
 assert results['retract']['status']=='RETURNED'
 assert state['evidence_state']=='RETRACTED'
 if order=='retraction-first':
  assert results['prepare']['type']=='EvidenceDenied'
  assert state['historical']['type']=='PhaseDenied' and state['book']['type']=='ForecastBookMissing'
  assert state['current_prepare']['type']=='PhaseDenied'
  assert l.ledger.history('t','mission')[-1].stage.value=='FAILED' and not l.ledger.has_pending('t','mission')
 else:
  assert results['prepare']['status']=='RETURNED' and state['historical']['status']=='RETURNED'
  assert results['prepare']['value']==state['historical']['value']
  assert state['current_prepare']['type']=='EvidenceDenied' and state['book']['status']=='RETURNED'
 return result

def competing(config):
 l=lab(config,'competing-prepare');results={};done=threading.Event();release=threading.Event();threads=[]
 original=IsolatedSynthesizer._synthesize
 def synth(service,*a,**kw):
  value=original(service,*a,**kw);done.set();await_event(release,'release first worker');return value
 IsolatedSynthesizer._synthesize=synth
 try:
  threads.append(launch('first',lambda:l.controller.prepare(l.request,principals=l.grants),results));await_event(done,'first real worker')
  with config.connect() as db:
   locks=db.execute("SELECT l.pid,l.mode,l.granted,l.classid,l.objid,l.objsubid,a.state,a.query FROM pg_locks l JOIN pg_stat_activity a ON a.pid=l.pid WHERE l.locktype='advisory'").fetchall()
  assert locks and all(r[2] for r in locks)
  second=SourceController(PostgresLedger(config,schema=l.schema),l.g,SandboxRunner())
  threads.append(launch('second',lambda:second.prepare(l.request,principals=l.grants),results));threads[-1].join(4)
  assert not threads[-1].is_alive() and results['second']['type']=='MissionBusy'
 finally:
  release.set()
  for th in threads:th.join(8)
  IsolatedSynthesizer._synthesize=original
 assert not any(t.is_alive() for t in threads)
 state=inspect(l)
 result={'results':results,'actual_granted_advisory_locks_during_overlap':locks,'state':state}
 emit('competing-prepare.json',result)
 assert results['first']['status']=='RETURNED'
 assert state['current_prepare']['value']==results['first']['value']==state['historical']['value']
 assert len(l.workers)==len(l.startups)==1 and len(l.ledger.history('t','mission'))==3 and not l.ledger.has_pending('t','mission')
 return result

before=identity();emit('identity-before.json',before);emit('invocation.json',{'argv':sys.argv,'cwd':str(R),'started_at':datetime.datetime.now(datetime.UTC).isoformat(),'scope':'Same-host advisory actual concurrency probe, not certification; no providers/protected answers.'})
summary={'state':'FAILED','probes':[]};started=time.monotonic()
try:
 with owned_postgres_session(R/'artifacts/postgres-lab/install/bin',artifact_root=R/'artifacts/source-controller-concurrency-review/server') as session:
  config=session.config;summary['server_run']=str(config.owned_root)
  for order in ['retraction-first','freeze-first']:
   schedule(config,order);summary['probes'].append(order)
  competing(config);summary['probes'].append('competing-prepare')
 after=identity();assert after==before;emit('identity-after.json',after)
 lifecycle=json.loads((config.owned_root/'lifecycle.json').read_text());assert lifecycle['stopped'] and not lifecycle['faults'] and all(p['reaped'] and p['returncode']==0 and not p['shutdown']['forced'] for p in lifecycle['processes'])
 summary['lifecycle']=lifecycle;summary['lifecycle_sha256']=sha(config.owned_root/'lifecycle.json');summary['state']='COMPLETED'
except BaseException as exc:
 summary['error']={'type':type(exc).__name__,'message':str(exc),'traceback':traceback.format_exc()}
finally:
 summary['elapsed_seconds']=time.monotonic()-started;summary['ended_at']=datetime.datetime.now(datetime.UTC).isoformat();emit('summary.json',summary)
print(json.dumps({'state':summary['state'],'probes':summary['probes'],'error':summary.get('error')}))
raise SystemExit(0 if summary['state']=='COMPLETED' else 1)
