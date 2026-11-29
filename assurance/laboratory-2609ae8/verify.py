import concurrent.futures, hashlib, json, subprocess, sys, time
from pathlib import Path
from xml.etree import ElementTree as ET
root=Path.cwd(); out=root/'artifacts/final-2609ae8'
def git(*args):
 return subprocess.check_output(['/usr/bin/git',*args],text=True).strip()
identity=git('rev-parse','HEAD','HEAD^{tree}').splitlines()
assert git('status','--porcelain') == ''
commands={
 'python312':[str(root/'.venv/bin/python'),'-m','pytest','tests','integration/postgres','-q',f'--junitxml={out}/python312.xml'],
 'python314':[str(root/'.venv314/bin/python'),'-m','pytest','tests','integration/postgres','-q',f'--junitxml={out}/python314.xml'],
 'core-mutations':[str(root/'.venv/bin/python'),'tools/mutation_check.py','--output',str(out/'core-mutations')],
 'postgres-mutations':[str(root/'.venv/bin/python'),'tools/postgres_mutation_check.py','--output',str(out/'postgres-mutations')],
 'ruff':[str(root/'.venv/bin/ruff'),'check','src','tests','integration','tools'],
 'mypy':[str(root/'.venv/bin/mypy')],
 'postgres-demo':[str(root/'.venv/bin/python'),'tools/postgres_lab.py','--pg-bin','artifacts/postgres-lab/install/bin','--artifacts',str(out/'demo'),'--discover'],
 'environment314':[str(root/'.venv314/bin/python'),'tools/environment_manifest.py','--output',str(out/'environment314.json')],
 'environment':[str(root/'.venv/bin/python'),'tools/environment_manifest.py','--output',str(out/'environment.json')],
}
def run(item):
 name,cmd=item; started=time.time()
 with (out/f'{name}.stdout.log').open('wb') as stdout,(out/f'{name}.stderr.log').open('wb') as stderr:
  p=subprocess.run(cmd,stdout=stdout,stderr=stderr,timeout=240)
 record={'argv':cmd,'exit_code':p.returncode,'elapsed_seconds':time.time()-started}
 if name in ('python312','python314'):
  cases=list(ET.parse(out/f'{name}.xml').iter('testcase'))
  record['tests']={'total':len(cases),**{key:sum(c.find(tag) is not None for c in cases) for key,tag in [('failures','failure'),('errors','error'),('skips','skipped')]}}
 print(name,p.returncode,record.get('tests',''),flush=True)
 return name,record
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
 results=dict(pool.map(run,commands.items()))
installed={}
for env in ('.venv','.venv314'):
 code='import pathlib,zero_day;print(pathlib.Path(zero_day.__file__).parent)'
 package=Path(subprocess.check_output([str(root/env/'bin/python'),'-I','-c',code],text=True).strip())
 installed[env]={str(p.relative_to(root/'src')): hashlib.sha256(p.read_bytes()).hexdigest()==hashlib.sha256((package/p.name).read_bytes()).hexdigest() for p in (root/'src/zero_day').glob('*.py')}
report={'code_commit':identity[0],'code_tree':identity[1],'git_clean_after':git('status','--porcelain')=='','commands':results,'installed_matches':installed}
(out/'verification.json').write_text(json.dumps(report,indent=2)+'\n')
assert all(r['exit_code']==0 for r in results.values())
assert all(all(matches.values()) for matches in installed.values())
assert report['git_clean_after']
