"""Read only owned artifact records and a saved IPC inventory; never remove IPC."""
from pathlib import Path
import hashlib,json,subprocess,datetime,stat,shutil
ROOT=Path.cwd(); OUT=ROOT/'artifacts/ipc-leak-investigation'
raw=(OUT/'ipcs.stdout.log').read_text(); segments={}
for line in raw.splitlines():
 p=line.split()
 if p and p[0]=='m':
  segments[int(p[1])]={'id':int(p[1]),'key':int(p[2],16),'key_hex':p[2],'mode':p[3],'owner':p[4],'group':p[5],'creator':p[6],'creator_group':p[7],'nattch':int(p[8]),'size':int(p[9]),'cpid':int(p[10]),'lpid':int(p[11]),'raw':line}
paths=subprocess.check_output([shutil.which('rg'),'--files','--hidden','--no-ignore','artifacts','-g','postmaster.pid'],cwd=ROOT,text=True).splitlines()
candidates=[]; rejected=[]
for relative in paths:
 pidfile=ROOT/relative
 try:
  lines=pidfile.read_text().splitlines()
  if len(lines)<7:continue
  pid=int(lines[0]); data=pidfile.parent;run=data.parent
  key,shmid=map(int,lines[6].split())
  segment=segments.get(shmid)
  if segment is None:continue
  marker_path=run/'.genesis-postgres-lab.json'; lifecycle_path=run/'lifecycle.json'
  marker=json.loads(marker_path.read_bytes()); lifecycle=json.loads(lifecycle_path.read_bytes())
  matching=[p for p in lifecycle['processes'] if p.get('pid')==pid]
  assert len(matching)==1
  process=matching[0]
  assert data.resolve()==data and data.is_relative_to(ROOT/'artifacts')
  assert lines[1]==str(data)==marker['data_dir']
  assert marker['kind']=='zero-day-postgres-lab' and marker['lab_id']==lifecycle['lab_id']
  assert process['argv'][1:]==['-D',str(data)] and Path(process['argv'][0]).name=='postgres'
  assert process['parent_owned'] is True and process['started'] is True and process['reaped'] is True
  assert type(process['returncode']) is int and process['returncode']==-9
  assert process['shutdown']['forced'] is True
  assert segment['id']==shmid and segment['key']==key and segment['cpid']==pid
  assert segment['nattch']==0 and segment['size']==56
  assert segment['owner']=='andrelove' and segment['creator']=='andrelove'
  assert lifecycle['stopped'] is True
  proofs={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [pidfile,marker_path,lifecycle_path]}
  candidates.append({'segment':segment,'postmaster_pid':pid,'postmaster_start_epoch':int(lines[2]),'postmaster_pid_line7':lines[6],'owned_run':str(run),'data_dir':str(data),'lab_id':marker['lab_id'],'retained_process_record':process,'lifecycle_faults':lifecycle.get('faults'),'proof_sha256':proofs,'cleanup_status':'CANDIDATE_ONLY_NO_REMOVAL_AUTHORITY_EXERCISED','requirements_before_any_removal':['Fresh IPC_STAT by exact shmid rechecks key/cpid/uid/cuid/size/nattch0 and segment creation generation.','Reconfirm same owned marker/data/PIDfile identities; never trust mutable file alone.','No unrelated/live segment can be targeted; refuse any identity drift or nonzero attachment.']})
 except Exception as e:
  rejected.append({'path':relative,'class':type(e).__name__,'reason':str(e)[:200]})
report={'observed_at':datetime.datetime.now(datetime.UTC).isoformat(),'ipc_inventory_sha256':hashlib.sha256((OUT/'ipcs.stdout.log').read_bytes()).hexdigest(),'segments_observed':len(segments),'owned_exact_forced_orphan_candidates':candidates,'rejected_matching_pidfiles':rejected,'actions':'Read-only inspection only. No IPC removal, process signals, native server start or kernel change.'}
(OUT/'candidate-proof.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'segments':len(segments),'candidates':len(candidates),'ids':[(c['postmaster_pid'],c['segment']['id'],c['segment']['key_hex']) for c in candidates],'rejected':rejected},indent=2))
