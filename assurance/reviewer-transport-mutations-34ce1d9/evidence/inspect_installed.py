"""Read-only diagnostic after the campaign refused stale installed modules."""
from pathlib import Path
import json,subprocess
P=Path(__file__).resolve().parent;R=P.parents[1]
code="""import importlib.metadata as m,pathlib,json,hashlib,sys
r=pathlib.Path(sys.argv[1]);d=m.distribution('zero-day-intelligence');rows=[]
for f in (r/'src/zero_day').rglob('*.py'):
 n=str(f.relative_to(r/'src'));p=d.locate_file(n);expected=hashlib.sha256(f.read_bytes()).hexdigest()
 rows.append({'module':n,'source_sha256':expected,'installed_path':str(p),'installed_sha256':hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None,'matches':p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==expected})
print(json.dumps({'executable':sys.executable,'direct_url_json':d.read_text('direct_url.json'),'modules':rows}))
"""
rows=[]
for lane in ['.venv','.venv314']:
 argv=[str(R/lane/'bin/python'),'-I','-B','-c',code,str(R)];r=subprocess.run(argv,capture_output=True,text=True,timeout=20);rows.append({'lane':lane,'argv':argv,'returncode':r.returncode,'stdout':r.stdout,'stderr':r.stderr})
(P/'root-installed-diagnostic.json').write_text(json.dumps(rows,indent=2)+'\n');print([(r['lane'],sum(not x['matches'] for x in json.loads(r['stdout'])['modules'])) for r in rows])
