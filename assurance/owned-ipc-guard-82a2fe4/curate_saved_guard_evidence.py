"""Filesystem-only saved evidence curation; never invoke any IPC/native helper."""
from pathlib import Path
import datetime,hashlib,json,os,shutil,stat,subprocess
import xml.etree.ElementTree as ET
ROOT=Path.cwd();DEST=ROOT/'assurance/owned-ipc-guard-82a2fe4'
LEAK=ROOT/'artifacts/ipc-leak-investigation'; STAGE=ROOT/'artifacts/ipc-guard-stage1'
GUARD='2b1b6bcbbaf841268a870ba929675f8650b37a3cd6a80849c27084d237730ccf'
PIN='82a2fe4bf8c279c13c2269d91da2b93be0f4e61e';TREE='2a55ba49aa148eaf5360fc6a3265ebbf3649f934'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def parse(raw):
 def pairs(items):
  result={}
  for key,value in items:
   if key in result:raise ValueError('duplicate key')
   result[key]=value
  return result
 def constant(value):raise ValueError('nonfinite JSON')
 return json.loads(raw,object_pairs_hook=pairs,parse_constant=constant)
def read(p):return parse(p.read_bytes())
def copy(source,relative):
 info=source.lstat();assert stat.S_ISREG(info.st_mode) and not source.is_symlink()
 target=DEST/relative;target.parent.mkdir(parents=True,exist_ok=True)
 if target.exists():
  assert sha(target)==sha(source)
 else:
  shutil.copyfile(source,target)
 assert sha(source)==sha(target)
 return str(target.relative_to(DEST))
source=subprocess.check_output(['/usr/bin/git','show',f'{PIN}:tools/owned_sysv_shm.c'],cwd=ROOT)
assert hashlib.sha256(source).hexdigest()==GUARD==sha(ROOT/'tools/owned_sysv_shm.c')
assert subprocess.check_output(['/usr/bin/git','rev-parse',f'{PIN}^{{tree}}'],cwd=ROOT,text=True).strip()==TREE
(DEST/'sources').mkdir(exist_ok=True)
(DEST/'sources/owned_sysv_shm.c').write_bytes(source)
for name in ('tests/test_owned_sysv_shm.py','docs/OWNED_IPC_CLEANUP.md'):
 copy(ROOT/name,Path('sources')/Path(name).name)
summary=read(STAGE/'summary.json');native=read(STAGE/'native-control/report.json')
manifest=read(LEAK/'guard-build/manifest.json');native_build=read(STAGE/'native-control/build-manifest.json')
proof=read(LEAK/'candidate-proof.json');live=read(LEAK/'live-checks.json')
rejected=read(LEAK/'automatic-review-rejection.json')
assert summary['guard_source_sha256']==native['guard_source_sha256']==manifest['source_sha256']==native_build['guard_source_sha256']==GUARD
assert sha(ROOT/'tests/test_owned_sysv_shm.py')==summary['tests_sha256']
assert sha(ROOT/'docs/OWNED_IPC_CLEANUP.md')==summary['documentation_sha256']
assert manifest['git_commit']==PIN and manifest['git_tree']==TREE
assert sha(Path(manifest['binary']))==manifest['binary_sha256']
assert sha(STAGE/'native-control/guard')==native_build['guard_binary_sha256']
assert sha(STAGE/'native-control/fixture')==native_build['fixture_binary_sha256']
assert sha(STAGE/'native-control/fixture.c')==native_build['fixture_source_sha256']
assert rejected['status']=='REJECTED_BEFORE_PROCESS_CREATION' and rejected['historical_segments_removed']==0
assert 'pending' in rejected['approval'].lower()
assert native['state']=='COMPLETED' and native['creator_reaped'] is True
assert native['one_owned_segment_removed'] is True and native['preexisting_segments_removed']==0
assert len(native['observations'])==9
identity=read(STAGE/'native-control/fixture-identity.json');reaped=read(STAGE/'native-control/creator-reaped.json')
assert identity==native['identity']==reaped['specific_owned_segment']
assert reaped['retained_popen_pid']==identity['pid'] and reaped['reaped'] is True and reaped['returncode']==0
assert identity['key']>0 and identity['state']=='CREATED_ATTACHED' and identity['nattch']==1
expected={'attached-check':(65,'DENIED'),'attached-remove':(65,'DENIED'),
 'wrong-id':(65,'DENIED'),'wrong-key':(65,'DENIED'),'wrong-pid':(65,'DENIED'),
 'wrong-start':(65,'DENIED'),'detached-check':(0,'CHECKED'),
 'exact-remove':(0,'REMOVED'),'confirmed-absent':(66,'ABSENT')}
commands=read(STAGE/'native-control/commands.json');command_by_name={c['name']:c for c in commands}
for observation in native['observations']:
 name=observation['name'];code,state=expected[name]
 assert observation['exit_code']==code and observation['output']['state']==state
 assert command_by_name[name]['exit_code']==code
 stdout=STAGE/'native-control'/f'{name}.stdout.log';stderr=STAGE/'native-control'/f'{name}.stderr.log'
 assert sha(stdout)==command_by_name[name]['stdout_sha256'] and sha(stderr)==command_by_name[name]['stderr_sha256']
 assert read(stdout)==observation['output'] and stderr.read_bytes()==b''
 assert int(command_by_name[name]['argv'][2]) in {identity['id'],identity['id']+1}
 assert observation['output']['state']!='REMOVED' or observation['output']['id']==identity['id']
assert sum(o['output']['state']=='REMOVED' for o in native['observations'])==1
candidates=proof['owned_exact_forced_orphan_candidates'];assert len(candidates)==16
candidate_ids={c['segment']['id'] for c in candidates};assert len(candidate_ids)==16 and identity['id'] not in candidate_ids
assert live['operation']=='check' and len(live['records'])==16
assert live['candidate_proof_sha256']==sha(LEAK/'candidate-proof.json')
assert live['helper_manifest_sha256']==sha(LEAK/'guard-build/manifest.json')
by_id={c['segment']['id']:c for c in candidates}
def validate_check(record):
 c=by_id[record['id']];output=parse(record['stdout']);args=record['argv'];expected_values=[c['segment']['id'],c['segment']['key'],c['postmaster_pid'],c['postmaster_start_epoch']]
 assert args[1]=='--check' and list(map(int,args[2:]))==expected_values
 assert record['exit_code']==0 and record['stderr']=='' and output['state']=='CHECKED' and output['operation']=='check'
 assert [output[k] for k in ('id','key','pid','start')]==expected_values
 snap=output['snapshot'];assert snap['uid']==snap['cuid']==os.geteuid() and snap['creator_pid']==c['postmaster_pid'] and snap['ctime']==c['postmaster_start_epoch'] and snap['size']==56 and snap['nattch']==0
for record in live['records']:validate_check(record)
events=[parse(line) for line in (LEAK/'live-checks-enforced.jsonl').read_text().splitlines()]
assert len(events)==34 and events[0]['event']=='start' and events[-1]['event']=='finished'
assert events[0]['operation']=='check' and events[0]['script_sha256']==sha(LEAK/'cleanup_candidates.py')
assert events[0]['candidate_proof_sha256']==sha(LEAK/'candidate-proof.json')
assert events[0]['helper_manifest_sha256']==sha(LEAK/'guard-build/manifest.json')
assert sum(e['event']=='intent' for e in events)==sum(e['event']=='outcome' for e in events)==16
for e in events:
 if e['event']=='intent':assert e['argv'][1]=='--check'
 elif e['event']=='outcome':validate_check(e)
for e in events[-1]['records']:validate_check(e)
# Retain only text evidence, not compiled binaries/objects/SDK/database trees.
for directory,label in [(LEAK,'raw/investigation'),(STAGE,'raw/stage1'),(ROOT/'artifacts/owned-sysv-guard-review','raw/review')]:
 for source in sorted(directory.rglob('*')):
  if not source.is_file() or source.is_symlink() or '__pycache__' in source.parts:continue
  if source.suffix not in {'.json','.jsonl','.xml','.log','.md','.txt','.py','.c'}:continue
  copy(source,Path(label)/source.relative_to(directory))
copy(ROOT/'artifacts/ipc-cleanup-review.md',Path('raw/review/design-review.md'))
proof_files={}
for c in candidates:
 for relative,digest in c['proof_sha256'].items():
  path=ROOT/relative;info=path.lstat()
  assert path.is_relative_to(ROOT/'artifacts') and path.resolve()==path and info.st_nlink==1
  assert stat.S_ISREG(info.st_mode) and not info.st_mode&0o022 and sha(path)==digest
  dest=Path('ownership-proof-files')/digest/path.name
  if str(dest) not in proof_files.values():copy(path,dest)
  proof_files[relative]=str(dest)
assert len(proof_files)==48
(DEST/'ownership-proof-file-map.json').write_text(json.dumps(proof_files,indent=2)+'\n')
xml=ET.parse(STAGE/'sdk-explicit-final.xml').getroot();cases=list(xml.iter('testcase'))
counts={'cases':len(cases),'failures':sum(c.find('failure') is not None for c in cases),'errors':sum(c.find('error') is not None for c in cases),'skips':sum(c.find('skipped') is not None for c in cases)}
assert counts=={'cases':31,'failures':0,'errors':0,'skips':0}
default=ET.parse(STAGE/'sdk-default-check.xml').getroot();default_cases=list(default.iter('testcase'))
assert len(default_cases)==1 and default_cases[0].find('failure') is not None
assert 'arm64e.x1' in (STAGE/'sdk-default-check.log').read_text()
unit_builds=read(STAGE/'test-build-manifests.json');assert len(unit_builds)==31
assert all(m['source_sha256']==GUARD and m['exit_code']==0 and m['sdk_selection']=='explicit_GENESIS_TEST_SDK' for m in unit_builds)
record={'component_commit':PIN,'component_tree':TREE,'component_path':'tools/owned_sysv_shm.c','component_sha256':GUARD,'curator':'/root/week_one_mutations','recorded_at':datetime.datetime.now(datetime.UTC).isoformat(),'guard_unit_proof':{'explicit_sdk':'MacOSX15.4','counts':counts,'test_source_sha256':summary['tests_sha256'],'default_sdk':'MacOSX27.0','default_sdk_status':'FAILED_LINKER_COMPATIBILITY_NO_FALLBACK_OR_SKIP'},'native_synthetic_control':{'segments_created':1,'segments_removed':1,'segment_id':identity['id'],'retained_creator_pid':identity['pid'],'creator_reaped':True,'guard_observations':9,'preexisting_removed':0,'helper_binary_sha256':native_build['guard_binary_sha256']},'historical_candidates':{'count':16,'proof_files':48,'saved_initial_check_results':16,'saved_enforced_check_results':16,'operations':'CHECK_ONLY','helper_binary_sha256':manifest['binary_sha256'],'historical_segments_removed':0,'removal_status':'BLOCKED_AUTOMATIC_APPROVAL_REJECTION','approval':'PENDING_USER_EXCEPTION'},'native_build_note':'Two local guard builds have the same pinned C source; their distinct executable hashes are retained. No executable or whole SDK is bundled.','no_actions_in_curation':'Only filesystem/git-object reads, copies and metadata construction. No native guard, IPC, process probe, database, compile or cleanup script execution.','limitations':['Unsigned same-host builder evidence and advisory review, not independent E4/E5 assurance or certification.','Pinned component is the C guard at82a2fe4; final tests/docs have separately preserved exact source hashes.','Old16 orphan check receipts are saved observations, not continuing deletion authority.','Automatic review rejected historical removal before process creation; copied cleanup scripts are evidence only and must not be run while approval is pending.','One isolated synthetic removal is distinct from the16historical candidates; no historical or unrelated segment was removed.','Current SDK default compilation failed; explicit15.4 success does not relabel the default as green.','Kernel compare/remove race remains outside guarantee; no lifecycle-removal integration was performed.']}
(DEST/'verification.json').write_text(json.dumps(record,indent=2)+'\n')
(DEST/'README.md').write_text('''# Owned IPC guard evidence — component82a2fe4

**Historical cleanup is BLOCKED. Zero of the16 historical candidates were removed.
Automatic review rejected the removal before process creation; user exception
approval remains pending. Do not execute copied cleanup scripts or use an
indirect harness/restart/ipcrm path to bypass this hold.**

The C component is pinned at82a2fe4bf8c279c13c2269d91da2b93be0f4e61e,
tree2a55ba49aa148eaf5360fc6a3265ebbf3649f934, SHA-256
2b1b6bcbbaf841268a870ba929675f8650b37a3cd6a80849c27084d237730ccf.
Final test and documentation source bytes are separately preserved with hashes.

The explicit SDK15.4 compiled fake-kernel test profile has31 cases and zero
failures/errors/skips. The default SDK27.0 smoke failed because the installed
linker rejects arm64e.x1 metadata; that failure is retained, not hidden or skipped.
Mocked IPC_RMID calls do not constitute kernel cleanup evidence.

A separately authorized native fixture created exactly ONE new synthetic segment
ID6291485, retained creatorPID98031. Nine guard observations include attached
check/removal denials, wrong identity denials, detached check, exact removal after
creator reap and confirmed absence. This removed one test-created object and
ZERO preexisting/historical objects. Fixture/product C sources, actual argv,
returns, raw output and compiler/SDK/helper hashes are retained.

The16 historical ownership chains contain48 marker/lifecycle/PIDfile proof files.
Two saved check-only passes contain16 results each; all were CHECKED, never
REMOVED. The later fsynced JSONL has34 start/intent/outcome/final events. The native
guard and action orchestrator have same-family advisory reviews, which do not
grant user permission. Their source is preserved strictly as evidence.

No executable, object file, whole SDK, database content or virtualenv is bundled.
Text PIDfiles are ownership metadata, not database copies. This curation performs
no IPC/native operation. The inventory is unsigned consistency evidence only;
there is no independent E4/E5 assurance, lifecycle integration or certification.
''')
# Strictly parse every selected JSON and JSONL; inspect nested helper outputs above.
json_count=0
for p in DEST.rglob('*'):
 if not p.is_file():continue
 if p.suffix=='.json':parse(p.read_bytes());json_count+=1
 elif p.suffix=='.jsonl':
  for line in p.read_bytes().splitlines():parse(line)
files=sorted(p for p in DEST.rglob('*') if p.is_file() and p.name!='inventory.json')
inventory={str(p.relative_to(DEST)):sha(p) for p in files}
(DEST/'inventory.json').write_text(json.dumps(inventory,indent=2)+'\n')
print(json.dumps({'destination':str(DEST),'inventoried_files':len(inventory),'total_files':len(inventory)+1,'json_files_parsed':json_count,'inventory_sha256':sha(DEST/'inventory.json'),'total_bytes':sum(p.stat().st_size for p in DEST.rglob('*') if p.is_file()),'historical_removed':0,'synthetic_removed':1,'approval':'PENDING'}))
