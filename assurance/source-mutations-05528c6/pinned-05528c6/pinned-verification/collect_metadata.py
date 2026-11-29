from pathlib import Path
import datetime,hashlib,importlib.metadata,json,subprocess,sys
import zero_day
R=Path.cwd();O=R/'artifacts/pinned-verification';P='05528c6829d87ed9ba845697f3ecfe08ab6c78c7';T='7fcb8f8125242783c36cf66ac8aaf2ab4833ffd5'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):return subprocess.check_output(['/usr/bin/git',*a],cwd=R)
assert git('rev-parse','HEAD').decode().strip()==P and git('rev-parse','HEAD^{tree}').decode().strip()==T and not git('status','--porcelain').strip()
package=Path(zero_day.__file__).resolve().parent;assert package.is_relative_to(R/'.venv')
files={str(p.relative_to(R)):{'source_sha256':sha(p),'installed_sha256':sha(package/p.name)} for p in sorted((R/'src/zero_day').glob('*.py'))};assert len(files)==27
comparison={}
for name,v in files.items():
 assert v['source_sha256']==v['installed_sha256']==hashlib.sha256(git('show',P+':'+name)).hexdigest()
 old=hashlib.sha256(git('show','78004b791d0eb2da847b0a71e8e209cbea81d36b:'+name)).hexdigest();assert old==v['source_sha256'];comparison[name]=old
for name in ['pyproject.toml','uv.lock']:
 assert sha(R/name)==hashlib.sha256(git('show','78004b791d0eb2da847b0a71e8e209cbea81d36b:'+name)).hexdigest();comparison[name]=sha(R/name)
dist=importlib.metadata.distribution('zero-day-intelligence');installed={str(p):sha(Path(dist.locate_file(p))) for p in sorted(dist.files,key=str) if '__pycache__' not in p.parts and p.suffix!='.pyc'}
value={'pin':P,'tree':T,'clean_before_after':True,'python':sys.version,'executable':sys.executable,'executable_sha256':sha(Path(sys.executable).resolve()),'package':str(package),'runtime_count':27,'runtime_files':files,'installed_distribution_declared_hashes':installed,'runtime_config_same_as_78004':comparison,'scoped_differences_from_78004':git('diff','--name-only','78004b791d0eb2da847b0a71e8e209cbea81d36b',P,'--','src','tools','tests','integration','pyproject.toml','uv.lock').decode().splitlines(),'recorded_at':datetime.datetime.now(datetime.UTC).isoformat(),'limits':['Installed regular-wheel content, not preserved .whl archive or signed provenance.','No tests, mutation or native execution during curation.']}
assert not git('status','--porcelain').strip();(O/'curation-environment-installed.json').write_text(json.dumps(value,indent=2)+'\n');print('Fresh installed27 and78004 runtime/config equality confirmed.')
