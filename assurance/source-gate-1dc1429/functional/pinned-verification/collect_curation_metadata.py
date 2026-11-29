"""Only environment/hash/static metadata; no tests, mutations or native IPC."""
from pathlib import Path
import datetime,hashlib,json,subprocess
ROOT=Path.cwd();OUT=ROOT/'artifacts/pinned-verification'
COMMIT='1dc14293fd56bba50e5c9842862931c5e95999fc';TREE='9210160e9513bb8c43f05799015661cdc530fc3c'
def git(*args):return subprocess.check_output(['/usr/bin/git',*args],cwd=ROOT,text=True).strip()
assert git('rev-parse','HEAD')==COMMIT and git('rev-parse','HEAD^{tree}')==TREE and git('status','--porcelain')==''
records=[]
def run(name,argv):
 start=datetime.datetime.now(datetime.UTC).isoformat()
 with (OUT/(name+'.stdout.log')).open('xb') as stdout,(OUT/(name+'.stderr.log')).open('xb') as stderr:
  result=subprocess.run(argv,cwd=ROOT,stdout=stdout,stderr=stderr,timeout=120)
 records.append({'name':name,'argv':argv,'cwd':str(ROOT),'started_at':start,'child_exited_at':datetime.datetime.now(datetime.UTC).isoformat(),'exit_code':result.returncode,'scope':'Fresh metadata/static command only'})
 (OUT/'curation-metadata-commands.json').write_text(json.dumps(records,indent=2)+'\n')
 assert result.returncode==0,name
installed='''from pathlib import Path
import hashlib,importlib.metadata,json,sys
import zero_day
root=Path.cwd(); package=Path(zero_day.__file__).parent
assert package.is_relative_to(root/'.venv') or package.is_relative_to(root/'.venv314')
files={p.name:{'source_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'installed_sha256':hashlib.sha256((package/p.name).read_bytes()).hexdigest()} for p in sorted((root/'src/zero_day').glob('*.py'))}
assert len(files)==24 and all(v['source_sha256']==v['installed_sha256'] for v in files.values())
dist=importlib.metadata.distribution('zero-day-intelligence'); declared={str(p):hashlib.sha256(Path(dist.locate_file(p)).read_bytes()).hexdigest() for p in sorted(dist.files,key=str) if '__pycache__' not in p.parts and p.suffix!='.pyc'}
print(json.dumps({'python':sys.version,'executable':sys.executable,'resolved_executable':str(Path(sys.executable).resolve()),'executable_sha256':hashlib.sha256(Path(sys.executable).resolve().read_bytes()).hexdigest(),'installed_package':str(package),'runtime_source_count':len(files),'runtime_source_files':files,'installed_distribution_declared_hashes':declared,'installed_distribution_inventory_sha256':hashlib.sha256(json.dumps(declared,sort_keys=True,separators=(',',':')).encode()).hexdigest(),'limits':['Installed regular-wheel content inventory, not a preserved .whl archive or signed provenance.']},indent=2))
'''
for lane,env in [('312','.venv'),('314','.venv314')]:
 python=str(ROOT/env/'bin/python')
 run('curation-environment'+lane,[python,'-I','tools/environment_manifest.py','--output',str(OUT/('curation-environment'+lane+'.json'))])
 run('curation-installed'+lane,[python,'-I','-c',installed])
 run('curation-mypy'+lane,[python,'-m','mypy','src'])
run('curation-ruff',[str(ROOT/'.venv/bin/python'),'-m','ruff','check','src','tests','tools','integration'])
assert git('status','--porcelain')==''
(OUT/'curation-identity.json').write_text(json.dumps({'commit':COMMIT,'tree':TREE,'source_clean_before':True,'source_clean_after':True,'no_suite_or_mutation_rerun':True,'mypy':'Fresh per-interpreter static checks, see command receipts.','active_extended_soak':'Separate active execution, excluded from completed evidence.'},indent=2)+'\n')
print(json.dumps({'commands':len(records),'commit':COMMIT,'runtime_sources':24,'source_clean':True}))
