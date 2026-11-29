"""Fresh local metadata and static checks only; historical tests are not rerun."""
from pathlib import Path
import datetime, hashlib, json, subprocess

ROOT = Path.cwd()
OUT = ROOT / 'artifacts/pinned-verification'
SUBJECT = '158b474bbaa93fb9b2cb8a80184e91dc8a4888aa'
TREE = '37dac56e227935f6b5cfdedef0fa5e2186764726'

def git(*args):
    return subprocess.check_output(['/usr/bin/git', *args], cwd=ROOT).decode().strip()

assert git('rev-parse','HEAD') == SUBJECT and git('rev-parse','HEAD^{tree}') == TREE
assert git('status','--porcelain') == ''
records = []

def run(name, argv):
    started = datetime.datetime.now(datetime.UTC).isoformat()
    with (OUT/(name+'.stdout.log')).open('xb') as stdout, (OUT/(name+'.stderr.log')).open('xb') as stderr:
        result = subprocess.run(argv, cwd=ROOT, stdout=stdout, stderr=stderr, timeout=120)
    records.append({'name':name,'argv':argv,'cwd':str(ROOT),'started_at':started,
                    'child_exited_at':datetime.datetime.now(datetime.UTC).isoformat(),
                    'exit_code':result.returncode,'observation':'Direct local child returncode in this metadata pass'})
    (OUT/'metadata-commands.json').write_text(json.dumps(records,indent=2)+'\n')
    assert result.returncode == 0, name

installed = '''from pathlib import Path
import hashlib, importlib.metadata, json, sys
import zero_day
root=Path.cwd(); source=root/'src/zero_day'; package=Path(zero_day.__file__).parent
assert package.is_relative_to(root/'.venv') or package.is_relative_to(root/'.venv314')
files={p.name:{'source_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'installed_sha256':hashlib.sha256((package/p.name).read_bytes()).hexdigest()} for p in sorted(source.glob('*.py'))}
assert len(files)==22 and all(v['source_sha256']==v['installed_sha256'] for v in files.values())
dist=importlib.metadata.distribution('zero-day-intelligence'); wheel_files={}
for item in sorted(dist.files,key=str):
 if '__pycache__' in item.parts or item.suffix=='.pyc': continue
 path=Path(dist.locate_file(item))
 assert path.is_file()
 wheel_files[str(item)]=hashlib.sha256(path.read_bytes()).hexdigest()
record={'python':sys.version,'executable':sys.executable,'resolved_executable':str(Path(sys.executable).resolve()),'executable_sha256':hashlib.sha256(Path(sys.executable).resolve().read_bytes()).hexdigest(),'installed_package':str(package),'runtime_source_files':files,'runtime_source_count':len(files),'installed_distribution_declared_files_sha256':wheel_files,'installed_distribution_inventory_sha256':hashlib.sha256(json.dumps(wheel_files,sort_keys=True,separators=(',',':')).encode()).hexdigest(),'wheel_archive_note':'Hashes describe the installed regular-wheel content/RECORD, not a preserved original wheel archive or signed provenance.'}
print(json.dumps(record,indent=2))
'''
for label,env in [('312','.venv'),('314','.venv314')]:
    python=str(ROOT/env/'bin/python')
    run('environment'+label,[python,'-I','tools/environment_manifest.py','--output',str(OUT/('environment'+label+'.json'))])
    run('installed'+label,[python,'-I','-c',installed])
    run('ruff'+label,[python,'-m','ruff','check','src','tests','tools','integration'])
    run('mypy'+label,[python,'-m','mypy','src'])
assert git('status','--porcelain') == ''
identity={'commit':SUBJECT,'tree':TREE,'clean_before':True,'clean_after':True,
          'metadata_producer':'/root/week_one_mutations','scope':'Builder-side same-host metadata/static checks; no historical suite or CLI rerun'}
(OUT/'metadata-identity.json').write_text(json.dumps(identity,indent=2)+'\n')
print(json.dumps({'commands':len(records),'source':identity}))
