"""Focused working-tree snapshot calibration; no campaign/native/provider execution."""
from pathlib import Path
import dataclasses,hashlib,importlib.util,json,subprocess,sys
R=Path.cwd();O=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('focused_checker',R/'tools/mutation_check.py');c=importlib.util.module_from_spec(spec);sys.modules[spec.name]=c;spec.loader.exec_module(c)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):return subprocess.check_output(['/usr/bin/git',*a],cwd=R,text=True).strip()
assert len(c.MUTATIONS)==32
prior=hashlib.sha256(json.dumps([dataclasses.asdict(x) for x in c.MUTATIONS[:28]],sort_keys=True,separators=(',',':')).encode()).hexdigest();assert prior=='10bdb4519d5d5e48b6f6b346948edff648adb7b32eb7d3b9e0f12cde4cb23238'
base=O/'frozen-inputs';c.copy_snapshot(R,base)
frozen={str(p.relative_to(base)):sha(p) for p in sorted(base.rglob('*')) if p.is_file() and p.suffix!='.pyc'}
head=git('rev-parse','HEAD');tree=git('rev-parse','HEAD^{tree}');records=[]
for lane in ['.venv','.venv314']:
 for mutation in c.MUTATIONS[28:]:
  location=O/lane.lstrip('.')/mutation.name;snapshot=location/'subject';c.copy_snapshot(base,snapshot)
  target=snapshot/'src/zero_day'/mutation.path;before=sha(target)
  baseline=c.run_tests(R/lane/'bin/python',snapshot,mutation.test,location/'baseline',30)
  assert baseline['returncode']==0 and baseline['classification']=='SURVIVED',baseline
  c.apply_patch(target,mutation.old,mutation.new);compile(target.read_text(),str(target),'exec');after=sha(target)
  mutant=c.run_tests(R/lane/'bin/python',snapshot,mutation.test,location/'mutant',30)
  classes=json.loads((location/'mutant/junit.classes.json').read_text())
  assert mutant['returncode']==1 and mutant['classification']=='KILLED' and classes and set(classes)<={'builtins.AssertionError','pytest.fail'},mutant
  records.append({'lane':lane,'mutation':dataclasses.asdict(mutation),'patch_sha256':hashlib.sha256(json.dumps(dataclasses.asdict(mutation),sort_keys=True).encode()).hexdigest(),'source_before_sha256':before,'source_after_sha256':after,'detector_sha256':sha(snapshot/'tests'/mutation.test.split('::')[0]),'baseline':baseline,'mutant':mutant,'actual_mutant_failure_classes':classes})
module_records={}
for name in sorted({m.path for m in c.MUTATIONS[28:]}):
 key='src/zero_day/'+name
 try:gitsha=hashlib.sha256(subprocess.check_output(['/usr/bin/git','show',head+':'+key],cwd=R)).hexdigest()
 except subprocess.CalledProcessError:gitsha=None
 module_records[key]={'frozen_sha256':frozen[key],'head_blob_sha256':gitsha,'frozen_equals_observed_head_blob':gitsha==frozen[key],'live_source_after_sha256':sha(R/key),'live_source_unchanged_during_probe':sha(R/key)==frozen[key]}
assert frozen=={str(p.relative_to(base)):sha(p) for p in sorted(base.rglob('*')) if p.is_file() and p.suffix!='.pyc'}
value={'scope':'FOCUSED_WORKING_TREE_SNAPSHOT_CALIBRATION_NOT_PINNED_CAMPAIGN','head_observed':head,'tree_observed':tree,'tracked_status_observed':git('status','--porcelain','--','src','tools','tests'),'catalog_total':32,'prior28_sha256':prior,'frozen_input_hashes':frozen,'target_modules':module_records,'results':records,'limits':['Full pinned campaign remains parent work. Uncommitted completion files in frozen snapshot are not promoted to HEAD evidence.','No original ledger-budget run/classification changed; this focused proof executes only four appended mutations.','No native database, IPC, installed-package hotpatch, protected answers or providers.']}
(O/'verification.json').write_text(json.dumps(value,indent=2)+'\n');print(json.dumps({'mutations':4,'lanes':2,'baseline_runs':8,'mutant_runs':8,'catalog_total':32,'prior28_unchanged':True}))
