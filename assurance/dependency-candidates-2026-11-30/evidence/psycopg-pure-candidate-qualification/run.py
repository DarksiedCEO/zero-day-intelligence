"""Run fixed candidate import probes through the unchanged policy2 owner."""
from pathlib import Path
import sys,json,hashlib,datetime,time,os
ROOT=Path(__file__).resolve().parent;REPO=ROOT.parent.parent
sys.path.insert(0,str(REPO/'src'))
from zero_day.isolation import SandboxRunner
runner=SandboxRunner();assert runner.policy_version==2
inputs=ROOT/'inputs';baseline={str(f.relative_to(inputs)):hashlib.sha256(f.read_bytes()).hexdigest() for f in inputs.rglob('*') if f.is_file()}
for f in inputs.rglob('*'):
 if f.is_file():f.chmod(0o444)
for f in sorted(inputs.rglob('*'),reverse=True):
 if f.is_dir():f.chmod(0o555)
inputs.chmod(0o555)
results=[]
for abi,exe,base in [('312',REPO/'.venv/bin/python',Path('/Users/andrelove/.local/share/uv/python/cpython-3.12.14-macos-aarch64-none')),('314',REPO/'.venv314/bin/python',Path('/opt/homebrew/Cellar/python@3.14/3.14.4/Frameworks/Python.framework/Versions/3.14'))]:
 for mode in ['positive','missing_library','wrong_hash','wrong_path','invalid_mode','forbidden_dlopen']:
  scratch=ROOT/f'scratch-{abi}-{mode}';scratch.mkdir();argv=[str(exe.resolve()),'-I','-S','-B',str(inputs/'probe.py'),mode];start=time.monotonic();row={'abi':abi,'mode':mode,'argv':argv,'read_roots':[str(inputs),str(base)],'write_root':str(scratch),'timeout_seconds':10,'max_output_bytes':65536,'started_at':datetime.datetime.now(datetime.UTC).isoformat()}
  try:
   r=runner.run(argv,read_roots=[inputs,base],write_root=scratch,timeout_seconds=10,max_output_bytes=65536);row.update(returncode=r.returncode,stdout_decoded=r.stdout,stderr_decoded=r.stderr)
  except Exception as e:row.update(owner_exception={'type':type(e).__name__,'message':str(e)})
  row.update(ended_at=datetime.datetime.now(datetime.UTC).isoformat(),elapsed_seconds=time.monotonic()-start);results.append(row);(ROOT/'results.json').write_text(json.dumps(results,indent=2)+'\n');print(abi,mode,row.get('returncode'),row.get('owner_exception'),flush=True)
assert baseline=={str(f.relative_to(inputs)):hashlib.sha256(f.read_bytes()).hexdigest() for f in inputs.rglob('*') if f.is_file()}
(ROOT/'input-unchanged.json').write_text(json.dumps({'unchanged':True,'before_after_sha256':baseline,'policy_version':runner.policy_version,'owner_source_sha256':hashlib.sha256((REPO/'src/zero_day/isolation.py').read_bytes()).hexdigest(),'note':'SandboxResult exposes decoded text, not original pipe-byte artifacts.'},indent=2)+'\n')
