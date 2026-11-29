"""Read saved scoped proof only; no test, mutation, database or native action."""
from pathlib import Path
import hashlib,json,shutil,subprocess,xml.etree.ElementTree as E
M=Path.cwd();R=M/'artifacts/detectors-8bf58d8-execution';O=M/'assurance/nonkill-detectors-8bf58d8'
P='8bf58d824b93e2dbef4185f9b6aedceaf178eb0f';T='e890c2187f644647be345c388a80ea7732abd047'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):
 def pairs(items):
  d={}
  for k,v in items:assert k not in d;d[k]=v
  return d
 return json.loads(p.read_bytes(),object_pairs_hook=pairs,parse_constant=lambda x:(_ for _ in ()).throw(ValueError(x)))
def emit(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2)+'\n')
def git(*a):return subprocess.check_output(['/usr/bin/git',*a],cwd=R)
def bound(files):
 for n,h in files.items():assert sha(R/n)==h==hashlib.sha256(git('show',P+':'+n)).hexdigest()
def counts(p):
 root=E.fromstring(p.read_bytes());cases=list(root.iter('testcase'));return {'tests':len(cases),'failures':sum(c.find('failure')is not None for c in cases),'errors':sum(c.find('error')is not None for c in cases),'skips':sum(c.find('skipped')is not None for c in cases)}
def tree(src,dst):
 for p in sorted(src.rglob('*')):
  rel=p.relative_to(src)
  if not p.is_file() or p.is_symlink() or any(n in {'data','socket','install','.venv','.venv314','__pycache__','.pytest_cache'} for n in rel.parts) or p.suffix in {'.pyc','.pyo'}:continue
  target=dst/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target)
assert git('rev-parse','HEAD').decode().strip()==P and git('rev-parse','HEAD^{tree}').decode().strip()==T and not git('status','--porcelain').strip()
report=read(R/'artifacts/core-mutations-8bf58d8/report.json');assert report['git_base_identity']=={'commit':P,'tree':T} and report['source_binding']=='PINNED_CLEAN' and report['source_unchanged'] is True and report['killed']==report['total']==32 and report['original_mutations']=={'killed':13,'total':13};bound(report['source_hashes'])
measurements=[]
for item in report['results']:
 m=item['mutation'];source=(R/'src/zero_day'/m['path']).read_text();assert source.count(m['old'])==1
 assert sha(R/'src/zero_day'/m['path'])==item['source_before_sha256']
 assert hashlib.sha256(source.replace(m['old'],m['new'],1).encode()).hexdigest()==item['source_after_sha256']
 assert hashlib.sha256(json.dumps(m,sort_keys=True).encode()).hexdigest()==item['patch_sha256']
 assert sha((R/'tests'/m['test'].split('::')[0]).resolve())==item['test_sha256']
 for phase in ['baseline','mutant']:
  data=item[phase];loc=R/'artifacts/core-mutations-8bf58d8'/m['name']/phase
  for field,file in {'stdout_sha256':'stdout.log','stderr_sha256':'stderr.log','junit_sha256':'junit.xml','exception_classes_sha256':'junit.classes.json','exception_plugin_sha256':'mutation_exception_plugin.py'}.items():assert sha(loc/file)==data[field]
  c=counts(loc/'junit.xml');classes=read(loc/'junit.classes.json')
  if phase=='baseline':assert data['classification']=='SURVIVED' and data['returncode']==0 and c['tests']>0 and not any(c[k] for k in ['failures','errors','skips'])
  else:assert item['state']==data['classification']=='KILLED' and data['returncode']==1 and c['failures']>0 and not c['errors'] and not c['skips'] and len(classes)==c['failures'] and set(classes)<={'pytest.fail','builtins.AssertionError'}
 measurements.append({'name':m['name'],'classification':'KILLED','test_sha256':item['test_sha256'],'source_before_sha256':item['source_before_sha256']})
units={}
for folder in ['unit-venv','unit-venv314']:
 u=read(R/'artifacts'/folder/'summary.json');assert u['state']=='PASS' and u['source_unchanged'] and u['tracked_clean_before'] and u['tracked_clean_after'] and u['source']['commit']==P and u['source']['tree']==T
 assert u['child']['returncode']==0 and u['child']['child_reaped'] and not u['child']['timed_out'] and not u['child']['forced']
 assert u['junit']==counts(R/'artifacts'/folder/'junit.xml')=={'tests':1193,'failures':0,'errors':0,'skips':0}
 for name,h in u['artifact_hashes'].items():assert sha(R/'artifacts'/folder/name)==h
 bound(u['source']['files']);assert len(u['installed']['files'])==28
 units[folder]={'summary_sha256':sha(R/'artifacts'/folder/'summary.json'),'junit':u['junit'],'child_elapsed_through_wait_seconds':u['child']['elapsed_through_wait_seconds']}
for folder in ['core-mutations-8bf58d8','pinned-verification','unit-venv','unit-venv314']:tree(R/'artifacts'/folder,O/'pinned-8bf58d8'/folder)
for src,label in [('original-nonkills-fa3-diagnosis','diagnosis-fa3'),('original-nonkills-test-strengthening','working-tree-sqlite'),('original-nonkills-strengthening-review','fresh-advisory-review')]:tree(M/'artifacts'/src,O/label)
# Retain selected original raw phases without implying new execution or relabeling.
old=M/'artifacts/source-cli-6accfbf-execution/artifacts'
for folder,names in [('core-mutations-fa3ea84',['ledger-budget-ignored']),('postgres-mutations-fa3ea84',['queue-expiry-automatic-redelivery','evidence-append-event-cap-ignored'])]:
 for name in names:tree(old/folder/name,O/'historical-fa3'/folder/name)
# Actual installed-byte read, not test execution; same trusted local interpreters.
probe='''from pathlib import Path
import hashlib,json,sys,zero_day
r=Path.cwd();p=Path(zero_day.__file__).resolve().parent
assert p.is_relative_to(r/'.venv') or p.is_relative_to(r/'.venv314')
f={x.name:{'source':hashlib.sha256(x.read_bytes()).hexdigest(),'installed':hashlib.sha256((p/x.name).read_bytes()).hexdigest()} for x in sorted((r/'src/zero_day').glob('*.py'))}
assert len(f)==28 and all(x['source']==x['installed'] for x in f.values())
print(json.dumps({'python':sys.version,'executable':sys.executable,'executable_sha256':hashlib.sha256(Path(sys.executable).resolve().read_bytes()).hexdigest(),'package':str(p),'files':f},indent=2))
'''
for lane in ['.venv','.venv314']:
 command=[str(R/lane/'bin/python'),'-I','-B','-c',probe];result=subprocess.run(command,cwd=R,capture_output=True,timeout=30);assert result.returncode==0,result.stderr
 (O/('fresh-installed-'+lane.lstrip('.')+'.json')).write_bytes(result.stdout)
assert 'All checks passed!' in (R/'artifacts/pinned-verification/ruff.stdout.log').read_text();assert 'Success: no issues found in 28 source files' in (R/'artifacts/pinned-verification/mypy.stdout.log').read_text()
assert not git('status','--porcelain').strip()
emit(O/'verification.json',{'subject':{'commit':P,'tree':T},'core':{'killed':32,'total':32,'original':{'killed':13,'total':13},'exact_patch_phase_and_git_binding_checked':True,'measurements':measurements},'units':units,'fresh_installed_runtime_hash_count_each':28,'source_clean_after':True,'postgres_detector_status':'UNEXECUTED at this scoped checkpoint; no PostgreSQL campaign included.','historical_fa3':'Unchanged ledger INCONCLUSIVE; queue INCONCLUSIVE; evidence SURVIVED.','working_tree_proof':'Separate earlier two-lane SQLite baseline/mutant proof, not retroactively pinned.','no_suite_or_mutation_reruns_or_native_actions':True})
emit(O/'parent-attributed-receipts.json',{'attribution':'Parent observed actual tool completions; curator verifies saved records and does not claim independently observed waits.','core':{'session':13064,'chunk':'109988','exit':0},'unit312':{'session':67770,'chunk':'121cce','exit':0,'publication_utc':'2026-11-29T22:17:34.862370Z'},'unit314':{'session':53183,'chunk':'27061c','exit':0,'publication_utc':'2026-11-29T22:17:40.451880Z'},'static':{'session':78948,'chunk':'3471ca','exit':0},'failed_admission_attempts':'Original unit-argument-errors.json preserved; unsupported --lane exit2 and relative output exit1 ran no tests.'})
print(json.dumps({'core':'32/32','units':'1193 each','installed_runtime':'28 each','postgres':'UNEXECUTED'}))
