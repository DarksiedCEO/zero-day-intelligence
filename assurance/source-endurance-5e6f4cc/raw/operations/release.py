"""Check the immutable terminal artifacts and direct child wait before releasing the native lane."""
import json,sys,hashlib
from datetime import datetime,UTC
from pathlib import Path
here=Path(__file__).resolve().parent
root=Path.cwd()
sys.path[0:0]=[str(root/'tools'),str(root/'src')]
from run_phased_laboratory import lifecycle_receipt
def jr(path):return json.loads(path.read_bytes())
def hash_file(path):
 with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
process=jr(here/'endurance-child-wait.json'); observed=jr(here/'endurance-original-exit.json')
assert observed['exit_code']==process['returncode']==0 and observed['session_id']==46225
started=jr(here/'launch.json');assert started['pid']==process['pid']
sdir=Path(started['argv'][started['argv'].index('--output')+1]);s=jr(sdir/'summary.json')
assert sdir==root/'artifacts/source-endurance' and s['state']=='COMPLETED' and s['server_stopped'] and s['source_unchanged']
n=s['cycles'];assert n==s['exact_replay_checks'] and n>=2
plan=jr(here/'preflight-launch.json');assert s['source']==plan['source'] and s['installed']==plan['installed']
assert hash_file(sdir/'summary.json')==jr(sdir/'heartbeat.json')['summary_sha256']
run=Path(s['server_run']);assert run.parent==sdir/'server' and lifecycle_receipt(run)==s['lifecycle_sha256']
proc=jr(run/'lifecycle.json')['processes'][0]
raw=sdir/'cycles.jsonl';assert raw.stat().st_size <=64*1024**2
with raw.open('rb') as f:
 h=hashlib.sha256();total=count=0
 for line in f:
  assert line.endswith(b'\n');h.update(line);count+=1;total+=len(line)
assert s['cycle_stream']=={'records':count,'bytes':total,'sha256':h.hexdigest()} and n==count
assert hash_file(here/'endurance.stdout.log')==process['stdout_sha256'] and hash_file(here/'endurance.stderr.log')==process['stderr_sha256']
v={'verified_at':datetime.now(UTC).isoformat(),'original_session':observed,'direct_child':process,'source_pin':s['source']['commit'],
   'source_tree':s['source']['tree'],'cycle_stream':s['cycle_stream'],'reason':s['reason'],'postgres':proc,
   'lifecycle_sha256':s['lifecycle_sha256'],'normal_shared_lane_released':True}
with (here/'endurance-lane-released.json').open('x') as f:json.dump(v,f,indent=2);f.write('\n')
print(json.dumps({k:v[k] for k in ('cycle_stream','reason','lifecycle_sha256','verified_at')}))
