from pathlib import Path
import datetime,hashlib,json,shutil,subprocess,xml.etree.ElementTree as ET
R=Path.cwd();M=R.parents[1];O=M/'assurance/source-sensitive-controls-7345d78';O.mkdir(exist_ok=False)
OLD='fd43b3c';NEW='7345d786032781744ce204cdc01890c6fbcb551f'
def git(*a):return subprocess.check_output(['/usr/bin/git',*a],cwd=R)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def emit(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2)+'\n')
assert git('rev-parse','HEAD').decode().strip()==NEW and not git('status','--porcelain').strip()
metadata={'pin_transition':{'original_commit':git('rev-parse',OLD).decode().strip(),'original_tree':git('rev-parse',OLD+'^{tree}').decode().strip(),'current_commit':NEW,'current_tree':git('rev-parse','HEAD^{tree}').decode().strip(),'diff_paths':git('diff','--name-only',OLD,NEW).decode().splitlines()},'fresh_metadata_at':datetime.datetime.now(datetime.UTC).isoformat(),'source_clean_before':True}
assert metadata['pin_transition']['diff_paths']==['docs/SOURCE_BOUND_LOOP_TEST.md','integration/postgres/test_source_bound_discovery.py']
installed='''import sys,json,hashlib;from pathlib import Path;import zero_day,importlib.metadata
r=Path.cwd();p=Path(zero_day.__file__).parent
assert p.is_relative_to(r/'.venv') or p.is_relative_to(r/'.venv314')
f={x.name:{'source':hashlib.sha256(x.read_bytes()).hexdigest(),'installed':hashlib.sha256((p/x.name).read_bytes()).hexdigest()} for x in sorted((r/'src/zero_day').glob('*.py'))}
assert len(f)==26 and all(v['source']==v['installed'] for v in f.values())
d=importlib.metadata.distribution('zero-day-intelligence');files={str(x):hashlib.sha256(Path(d.locate_file(x)).read_bytes()).hexdigest() for x in d.files if '__pycache__' not in x.parts and x.suffix!='.pyc'}
print(json.dumps({'python':sys.version,'executable':sys.executable,'executable_sha256':hashlib.sha256(Path(sys.executable).resolve().read_bytes()).hexdigest(),'package':str(p),'runtime_files':f,'installed_distribution_declared_hashes':files,'limit':'Installed wheel content, not preserved wheel archive.'},indent=2))'''
for lane,env in [('312','.venv'),('314','.venv314')]:
 argv=[str(R/env/'bin/python'),'-I','-c',installed];result=subprocess.run(argv,cwd=R,capture_output=True,text=True,timeout=30);assert result.returncode==0,result.stderr
 (R/f'artifacts/verification-7345d78/installed{lane}.json').write_text(result.stdout)
 v=json.loads(result.stdout)
 for name,x in v['runtime_files'].items():assert hashlib.sha256(git('show',f'{OLD}:src/zero_day/{name}')).hexdigest()==x['source']
metadata['runtime26_identical_across_pins_and_installed']=True
suites=[]
for folder,name,total,fail,session,exitcode in [('pinned-verification','native312',2,1,23480,1),('verification-7345d78','native312',2,0,43877,0),('verification-7345d78','native314',2,0,22587,0)]:
 p=R/'artifacts'/folder/(name+'.xml');root=ET.fromstring(p.read_bytes());cases=list(root.iter('testcase'));counts={'total':len(cases),'failures':sum(x.find('failure') is not None for x in cases),'errors':sum(x.find('error') is not None for x in cases),'skips':sum(x.find('skipped') is not None for x in cases)}
 assert counts=={'total':total,'failures':fail,'errors':0,'skips':0}
 suites.append({'path':str(p.relative_to(R)),'sha256':sha(p),'counts':counts,'session':session,'exit':exitcode,'attribution':'Root parent observed historical completion; curator verified saved artifacts, did not observe wait.','argv':'Historical top-level argv not attested in this curation transcript.','cases':[{'name':x.attrib['name'],'failed':x.find('failure') is not None} for x in cases]})
metadata['suites']=suites
lifecycles=[]
for p in sorted((R/'artifacts/postgres-integration').glob('*/lifecycle.json')):
 v=json.loads(p.read_text());assert v['stopped'] and not v['faults']
 for x in v['processes']:assert x['parent_owned'] and x['reaped'] and x['returncode']==0 and not x['shutdown']['forced']
 lifecycles.append({'path':str(p.relative_to(R)),'sha256':sha(p),'processes':len(v['processes']),'normal_unforced_reaped':True})
assert len(lifecycles)==3
metadata['lifecycles']=lifecycles
manifest=json.loads((R/'artifacts/postgres-lab/manifest.json').read_text());metadata['postgres_manifest']=manifest
metadata['postgres_binary_hashes']={n:sha(R/'artifacts/postgres-lab/install/bin'/n) for n in ['postgres','initdb','pg_ctl','psql']}
assert not git('status','--porcelain').strip();metadata['source_clean_after']=True
emit(R/'artifacts/verification-7345d78/curation-validation.json',metadata)
for folder in ['pinned-verification','verification-7345d78','postgres-integration']:
 for p in (R/'artifacts'/folder).rglob('*'):
  rel=p.relative_to(R/'artifacts')
  if not p.is_file() or p.is_symlink() or any(x in {'data','socket','__pycache__','.pytest_cache'} for x in rel.parts) or p.name=='.genesis-empty-pgpass' or p.suffix in {'.pyc','.pyo'}:continue
  d=O/'raw'/rel;d.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,d)
review=M/'artifacts/source-evaluation-fb81bbc-review'
for name in ['review.md','probe.py','runs.txt']:
 d=O/'review'/name;d.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(review/name,d)
for ref,label in [(OLD,'initial'),(NEW,'corrected')]:
 for name in ['integration/postgres/test_source_bound_discovery.py','docs/SOURCE_BOUND_LOOP_TEST.md']:
  p=O/'source-snapshots'/label/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(git('show',f'{ref}:{name}'))
(O/'source-change.patch').write_bytes(git('diff',OLD,NEW,'--','integration/postgres/test_source_bound_discovery.py','docs/SOURCE_BOUND_LOOP_TEST.md'))
emit(O/'postgres-relocation-manifest.json',manifest)
(O/'README.md').write_text('''# Source-sensitive native controls

Initial fd43b3c/tree1ff91bcbcfd0564fa536a418495084477ab1c0b1: two targeted native controls, positive FAILED exact float comparison, negative passed, exit1. Actual positive failure vector starts0.8000000000000002; retained full traceback. Corrected7345d786032781744ce204cdc01890c6fbcb551f/tree661392bb380bda055d5d46f7cd06e7130b98e214: both controls passed on Python3.12 and3.14, exit0 each. No full-suite claim. Test/doc changes only;26 runtime bytes match both pins and both installed packages.

Fix uses pytest.approx(rel=0, abs=1e-15), preserving ordered probability vector and cardinality checks; no change to production worker. Public fixtures expect positive(0.8,1-0.8,0.5), negative(0.5,). Actual real worker request/return and macOS Seatbelt self-test deny controls are asserted by preserved test source. Successful raw worker vectors/Seatbelt reports were not separately exported; passing assertions are the evidence, not invented standalone traces. Initial failed positive vector is retained in raw traceback.

Reviewer fb81 counterexample shows identical source-independent(0.8,0.5) predictions could reproduce the earlier outcome dispositions when labels also changed. New source-sensitive vector assertion addresses this test gap; no production defect or predictive skill claim. Review was offline with native collection only, not independent execution of these controls.

Three owned server lifecycle receipts show normal unforced reaping. PostgreSQL binary hashes/relocation manifest retained; binaries, DB directories, secrets, virtual environments and bytecode excluded. Same-host copied binaries are not an independent build. Historical sessions/exits attributed to root; no invented wait receipts or exact historical argv. Fresh curation hashes only; no tests, database or IPC execution during curation. Current full functional fb81 matrix is curated elsewhere and excluded.

Builder evidence only; fixture clock/public synthetic data, manually orchestrated composition, not complete PhasedController end-to-end atomicity, live forecasts, independent E4/E5 or certification. Production NOT_CERTIFIED; qualification HELD. Historical16 IPC cleanup remains blocked, zero removed, user approval pending.
''')
def pairs(items):
 d={}
 for k,v in items:assert k not in d;d[k]=v
 return d
for p in O.rglob('*.json'):json.loads(p.read_bytes(),object_pairs_hook=pairs,parse_constant=lambda x:(_ for _ in ()).throw(ValueError(x)))
i={str(p.relative_to(O)):{'sha256':sha(p),'bytes':p.stat().st_size} for p in sorted(O.rglob('*')) if p.is_file()}
emit(O/'inventory.json',{'count':len(i),'files':i,'scope':'All regular bundle files except this inventory.'})
print(json.dumps({'files':len(i),'inventory_sha256':sha(O/'inventory.json')}))
