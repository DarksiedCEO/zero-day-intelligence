"""Saved PostgreSQL execution consistency checks and byte-preserving curation; no DB calls."""
from pathlib import Path
import hashlib,importlib.util,json,shutil,subprocess,xml.etree.ElementTree as ET
M=Path.cwd();R=M/'artifacts/detectors-8bf58d8-execution';O=M/'assurance/postgres-detectors-8bf58d8';PLAN=M/'artifacts/pg-detector-314-plan'
P='8bf58d824b93e2dbef4185f9b6aedceaf178eb0f';T='e890c2187f644647be345c388a80ea7732abd047'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def emit(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2)+'\n')
def git(*a):return subprocess.check_output(['/usr/bin/git',*a],cwd=R)
def bound(hashes):
 for n,h in hashes.items():assert sha(R/n)==h==hashlib.sha256(git('show',P+':'+n)).hexdigest()
def counts(p):
 cases=list(ET.fromstring(p.read_bytes()).iter('testcase'));return {'tests':len(cases),'failures':sum(c.find('failure')is not None for c in cases),'errors':sum(c.find('error')is not None for c in cases),'skips':sum(c.find('skipped')is not None for c in cases)}
def tree(src,dst):
 for p in sorted(src.rglob('*')):
  rel=p.relative_to(src)
  if not p.is_file() or p.is_symlink() or p.name=='.genesis-empty-pgpass' or p.suffix in {'.pyc','.pyo'} or any(x in {'data','socket','install','.venv','.venv314','__pycache__','.pytest_cache'} for x in rel.parts):continue
  target=dst/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target)
assert git('rev-parse','HEAD').decode().strip()==P and git('rev-parse','HEAD^{tree}').decode().strip()==T and not git('status','--porcelain').strip()
assert sha(PLAN/'run.py')=='87e76f70a5d2f7116855fe873fb4834af95ff90f25ca472ea05ab4605e1db46b'
spec=importlib.util.spec_from_file_location('reviewed_plan_checks',PLAN/'run.py');checks=importlib.util.module_from_spec(spec);spec.loader.exec_module(checks)
life_results=[]
def lifecycle(path):
 v=read(path);assert v['stopped'] is True and v['server_started'] is True and v['faults']==[] and v['processes']
 for p in v['processes']:
  assert all(p[k]is True for k in ['parent_owned','started','ready','reaped']) and type(p['returncode'])is int and p['returncode']==0 and p['shutdown']=={'method':'Popen.send_signal','signal':2,'attempted':True,'forced':False}
 life_results.append({'path':str(path),'sha256':sha(path),'normal_reaped_processes':len(v['processes'])})
 return v
all_campaigns={}
for folder,total in [('postgres-mutations-8bf58d8',44),('focused-pg-detectors-314-8bf58d8',2)]:
 base=R/'artifacts'/folder;r=read(base/'report.json');identity=r.get('git_identity');assert identity==[P,T] and r['source_binding']=='PINNED_CLEAN' and r['source_unchanged'] is True and r['killed']==r['total']==total
 assert r['state']==('PASSED' if total==44 else 'COMPLETED');bound(r['source_hashes']);measurements=[]
 for item in r['results']:
  m=item['mutation'];before=(R/'src/zero_day'/m['path']).read_text();assert before.count(m['old'])==1 and sha(R/'src/zero_day'/m['path'])==item['source_before_sha256']
  assert hashlib.sha256(before.replace(m['old'],m['new'],1).encode()).hexdigest()==item['source_after_sha256']
  assert hashlib.sha256(json.dumps(m,sort_keys=True).encode()).hexdigest()==item['patch_sha256']
  test=(R/'tests'/m['test'].split('::')[0]).resolve();assert sha(test)==item['test_sha256']==hashlib.sha256(git('show',P+':'+str(test.relative_to(R)))).hexdigest()
  for phase in ['baseline','mutant']:
   data=item[phase];loc=base/m['name']/phase
   for field,name in {'stdout_sha256':'stdout.log','stderr_sha256':'stderr.log','junit_sha256':'junit.xml','exception_classes_sha256':'junit.classes.json','exception_plugin_sha256':'mutation_exception_plugin.py'}.items():assert sha(loc/name)==data[field]
   c=counts(loc/'junit.xml');classes=read(loc/'junit.classes.json')
   assert c['tests']>0 and not c['errors'] and not c['skips']
   if phase=='baseline':assert data['returncode']==0 and data['classification']=='SURVIVED' and c['failures']==0 and classes==[]
   else:assert item['state']==data['classification']=='KILLED' and data['returncode']==1 and c['failures']>0 and len(classes)==c['failures'] and set(classes)<={'builtins.AssertionError','pytest.fail'}
   if m['name'] in checks.NAMES:checks.validate_phase(m,loc/'junit.xml',data,baseline=phase=='baseline')
  measurements.append({'name':m['name'],'classification':'KILLED','test_sha256':item['test_sha256'],'mutant_failure_classes':read(base/m['name']/'mutant/junit.classes.json')})
 v=lifecycle(Path(r['server_run'])/'lifecycle.json');assert v==r['lifecycle']
 if total==2:assert sha(Path(r['server_run'])/'lifecycle.json')==r['lifecycle_sha256'] and r['runner_sha256']==sha(PLAN/'run.py')
 all_campaigns[folder]={'killed':total,'total':total,'state':r['state'],'measurements':measurements}
 tree(base,O/'runs'/folder)
natives={}
for folder in ['native-venv','native-venv314']:
 base=R/'artifacts'/folder;r=read(base/'summary.json');assert r['state']=='PASS' and r['source_unchanged'] and r['source']['commit']==P and r['source']['tree']==T
 assert r['child']['returncode']==0 and r['child']['child_reaped'] and not r['child']['timed_out'] and not r['child']['forced'];assert r['junit']==counts(base/'junit.xml')=={'tests':287,'failures':0,'errors':0,'skips':0}
 bound(r['source']['files'])
 for n,h in r['artifact_hashes'].items():assert sha(base/n)==h
 natives[folder]={'junit':r['junit'],'summary_sha256':sha(base/'summary.json'),'elapsed_through_child_wait_seconds':r['child']['elapsed_through_wait_seconds']};tree(base,O/'runs'/folder)
commands=read(R/'artifacts/queue-baselines/commands.json')
for command in commands:
 lane='venv314' if '.venv314/' in command['command'][0] else 'venv';assert command['exit_code']==0 and counts(R/'artifacts/queue-baselines'/lane/'junit.xml')=={'tests':6,'failures':0,'errors':0,'skips':0}
 for p in command['new_lifecycle_paths']:lifecycle(Path(p))
tree(R/'artifacts/queue-baselines',O/'runs/queue-baselines')
# All selected-native and queue server receipts; retain diagnostics, never DB contents.
for path in sorted((R/'artifacts/postgres-integration').glob('*/lifecycle.json')):
 if not any(v['path']==str(path) for v in life_results):lifecycle(path)
 tree(path.parent,O/'runs/postgres-integration'/path.parent.name)
emit(PLAN/'actual-execution-receipt.json',{'session':51321,'chunk':'6ad787','observed_exit_code':0,'observer':'This child agent directly received write_stdin completion; transcribed structured receipt, not signed attestation.','argv':[str(R/'.venv314/bin/python'),'-I','-B',str(PLAN/'run.py'),'--execute-after-lane-release'],'cwd':str(R),'runner_sha256':sha(PLAN/'run.py'),'source_binding':'PINNED_CLEAN','normal_reap_confirmed':True})
# Retain the pre-execution inventory before updating the plan's current outer inventory.
shutil.copyfile(PLAN/'inventory.json',PLAN/'pre-execution-inventory.json')
planfiles={str(p.relative_to(PLAN)):{'sha256':sha(p),'bytes':p.stat().st_size} for p in sorted(PLAN.rglob('*')) if p.is_file() and p!=PLAN/'inventory.json'}
emit(PLAN/'inventory.json',{'count':len(planfiles),'files':planfiles,'scope':'All regular plan/proof files except this exact root inventory; includes every nested inventory.'})
tree(PLAN,O/'prepared-and-executed-runner')
for name in ['pg-detector-314-plan-review','pg-detector-314-plan-87e76f7-review']:tree(M/'artifacts'/name,O/'reviews'/name)
for name in ['postgres-parent-exit.json','native-parent-exits.json','postgres-mutations.stdout.log','postgres-mutations.stderr.log']:
 p=R/'artifacts/pinned-verification'/name;target=O/'parent-records'/name;target.parent.mkdir(exist_ok=True);shutil.copyfile(p,target)
manifest=R/'artifacts/postgres-lab/manifest.json';shutil.copyfile(manifest,O/'postgres-manifest-as-found.json');raw=read(manifest);actual=str(R/'artifacts/postgres-lab/install/bin/postgres')
for row in life_results:
 for process in read(Path(row['path']))['processes']:assert process['argv'][0]==actual
emit(O/'postgres-relocation.json',{'manifest_sha256':sha(manifest),'as_found_server_binary':raw.get('server_binary'),'actual_lifecycle_executable':actual,'binary_hashes':{n:sha(R/'artifacts/postgres-lab/install/bin'/n) for n in ['postgres','initdb','pg_ctl','psql']},'kind':'Same-host copied binary, not independent build; as-found manifest preserved unchanged.'})
probe='''from pathlib import Path
import json,hashlib,sys,zero_day
r=Path.cwd();p=Path(zero_day.__file__).resolve().parent
assert p.is_relative_to(r/'.venv') or p.is_relative_to(r/'.venv314')
f={x.name:{'source':hashlib.sha256(x.read_bytes()).hexdigest(),'installed':hashlib.sha256((p/x.name).read_bytes()).hexdigest()} for x in sorted((r/'src/zero_day').glob('*.py'))}
assert len(f)==28 and all(v['source']==v['installed'] for v in f.values())
print(json.dumps({'python':sys.version,'interpreter':sys.executable,'interpreter_sha256':hashlib.sha256(Path(sys.executable).resolve().read_bytes()).hexdigest(),'package':str(p),'files':f},indent=2))
'''
for lane in ['.venv','.venv314']:
 result=subprocess.run([str(R/lane/'bin/python'),'-I','-B','-c',probe],cwd=R,capture_output=True,timeout=30);assert result.returncode==0,result.stderr;(O/('installed-'+lane.lstrip('.')+'.json')).write_bytes(result.stdout)
assert not git('status','--porcelain').strip()
emit(O/'checks.json',{'subject':{'commit':P,'tree':T},'campaigns':all_campaigns,'selected_native':natives,'whole_queue_cases_each':6,'lifecycle_checks':life_results,'source_unchanged_clean':True,'installed_runtime_files_each':28,'historical_fa3_classifications_unchanged':True,'earlier_pg_unexecuted_checkpoint_not_rewritten':True,'curation_did_not_rerun_tests_or_database_queries':True})
emit(O/'execution-attribution.json',{'full_pg':{'session':9514,'chunk':'3558a9','exit':0,'observer':'Parent root'},'selected312':{'session':94385,'chunk':'dcc1dd','exit':0,'observer':'Parent root'},'selected314':{'session':18645,'chunk':'e3ff92','exit':0,'observer':'Parent root'},'whole_queue_wrapper':{'session':50764,'chunk':'13bf24','exit':0,'observer':'Parent root'},'focused314':{'session':51321,'chunk':'6ad787','exit':0,'observer':'This child agent'},'limitation':'These structured attributions summarize observed tool completions; they are not independent assurance or signed wait attestation.'})
print(json.dumps({'full_pg':'44/44','focused314':'2/2 intended boundary assertions','native':'287 each','whole_queue':'6 each','lifecycle_receipts':len(life_results),'clean':True}))
