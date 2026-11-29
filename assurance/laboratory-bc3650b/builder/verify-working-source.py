from pathlib import Path
import hashlib,json,subprocess,sys,time
from datetime import datetime,UTC
root=Path.cwd();out=root/'artifacts/week-one-phased'
folders=('src','tests','integration','tools')
files=sorted(p for folder in folders for p in (root/folder).rglob('*.py'))
files += [root/'pyproject.toml',root/'uv.lock']
def manifest():
 return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
start=manifest()
record={'started_at':datetime.now(UTC).isoformat(),'source_hashes':start,'git_head':subprocess.check_output(['/usr/bin/git','rev-parse','HEAD'],text=True).strip(),'subject_state':'WORKING_SOURCE_MANIFEST_NOT_COMMITTED_TREE','python':sys.version,'executable':sys.executable,'commands':[]}
commands=[('all312',[str(root/'.venv/bin/python'),'-m','pytest','tests','integration/postgres','-q','--tb=short','--junitxml='+str(out/'all312.xml')]),('ruff',[str(root/'.venv/bin/ruff'),'check','src','tests','tools','integration']),('mypy',[str(root/'.venv/bin/mypy'),'src'])]
for name,argv in commands:
 started=time.monotonic()
 with (out/(name+'.stdout.log')).open('wb') as stdout,(out/(name+'.stderr.log')).open('wb') as stderr:
  process=subprocess.run(argv,cwd=root,stdout=stdout,stderr=stderr,timeout=300)
 item={'name':name,'argv':argv,'cwd':str(root),'exit_code':process.returncode,'elapsed_seconds':time.monotonic()-started}
 record['commands'].append(item)
 print(json.dumps(item),flush=True)
record['source_unchanged']=manifest()==start
record['ended_at']=datetime.now(UTC).isoformat()
(out/'working-source-verification.json').write_text(json.dumps(record,indent=2)+'\n')
raise SystemExit(0 if record['source_unchanged'] and all(c['exit_code']==0 for c in record['commands']) else 1)
