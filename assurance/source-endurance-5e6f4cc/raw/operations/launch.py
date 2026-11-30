"""One authorized launch after original exits and persisted normal reaping checks."""
import hashlib,json,os,subprocess,sys,time
from datetime import UTC,datetime
from pathlib import Path
HOME_DIR=Path(__file__).resolve().parent
ROOT=Path.cwd()
def read(path):return json.loads(path.read_bytes())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def save(name,v):
 with (HOME_DIR/name).open('x') as f:
  json.dump(v,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
def now():return datetime.now(UTC)
assert sys.flags.optimize==0
for label,session in [('warmup',65517),('old',71599)]:
 exitrec=read(HOME_DIR/f'{label}-parent-exit.json')
 assert exitrec['session_id']==session and type(exitrec['exit_code']) is int and exitrec['exit_code']==0
 proof=read(HOME_DIR/f'{label}-verified.json'); prior=Path(proof['folder'])
 invariant=read(prior/'summary.json')
 assert proof['summary_sha256']==sha(prior/'summary.json') and invariant['state']=='COMPLETED'
 assert proof['lifecycle_sha256']==sha(Path(invariant['server_run'])/'lifecycle.json') and invariant['server_stopped']
 assert proof['stream']['sha256']==sha(prior/'cycles.jsonl') and invariant['source_unchanged']
 assert proof['server_process']['returncode']==0 and proof['server_process']['reaped'] is True
 assert proof['server_process']['shutdown']['forced'] is False
sys.path.insert(0,str(HOME_DIR))
from verify import preflight
preflight('preflight-launch')
p=read(HOME_DIR/'preflight-launch.json')
assert ROOT==Path(p['repo']) and not Path(p['target']).exists()
deadline=datetime(2026,11,30,1,45,tzinfo=UTC)
assert (deadline-now()).total_seconds()>=72
argv=['/usr/bin/caffeinate','-i','-t','13380',str(ROOT/'.venv/bin/python'),'-I','tools/soak_source_laboratory.py',
 '--output',p['target'],'--pg-bin',p['binary'],'--duration-seconds','13200','--window-seconds','30','--max-cycles','440','--deadline-utc','2026-11-30T01:45:00Z']
started=now(); mt=time.monotonic()
with (HOME_DIR/'endurance.stdout.log').open('xb') as out,(HOME_DIR/'endurance.stderr.log').open('xb') as err:
 child=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=out,stderr=err,cwd=ROOT)
 save('launch.json',dict(argv=argv,cwd=str(ROOT),pid=child.pid,started_at=started.isoformat(),started_monotonic=mt,
     parent_original_exit_sessions=[71599,65517],absolute_work_stop=deadline.isoformat(),preflight_sha256=sha(HOME_DIR/'preflight-launch.json')))
 print(json.dumps({'launched':child.pid,'started_at':started.isoformat()}),flush=True)
 while True:
  try:
   status=child.wait(timeout=55)
   break
  except subprocess.TimeoutExpired:
   try:
    subprocess.run([str(ROOT/'.venv/bin/python'),'-I','-B',str(HOME_DIR/'monitor.py'),'endurance'],cwd=ROOT,
                   stdout=subprocess.DEVNULL,timeout=12,check=False)
   except (OSError,subprocess.TimeoutExpired) as exc:
    print(json.dumps({'monitor_observation_error':type(exc).__name__}),flush=True)
 ended=now();elapsed=time.monotonic()-mt
save('endurance-child-wait.json',dict(pid=child.pid,started_at=started.isoformat(),wait_finished_at=ended.isoformat(),
    elapsed_through_child_wait_seconds=elapsed,returncode=status,stdout_sha256=sha(HOME_DIR/'endurance.stdout.log'),
    stderr_sha256=sha(HOME_DIR/'endurance.stderr.log'),process='caffeinate supervising fixed source driver',
    scope='Observed direct utility child wait. Compare to the driver summary, raw stream and PostgreSQL lifecycle separately.'))
print(json.dumps({'exit_code':status,'elapsed_through_child_wait_seconds':elapsed}),flush=True)
sys.exit(status)
