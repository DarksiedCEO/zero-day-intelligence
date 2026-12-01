"""Fetch official metadata and hash-verified archives only; never execute/extract packages."""
from pathlib import Path
import urllib.request,json,hashlib,datetime
root=Path(__file__).resolve().parent
(root/'raw').mkdir(exist_ok=True);(root/'downloads').mkdir(exist_ok=True)
rows=[]
for name,version in [('psycopg','3.3.9'),('psycopg-c','3.3.9'),('setuptools','84.1.0'),('wheel','0.48.0'),('packaging','26.4')]:
 url=f'https://pypi.org/pypi/{name}/{version}/json'
 with urllib.request.urlopen(url,timeout=25) as r:body=r.read(8*1024*1024+1)
 assert len(body)<=8*1024*1024
 (root/'raw'/f'{name}-{version}.json').write_bytes(body);data=json.loads(body)
 selected=[x for x in data['urls'] if (x['packagetype']=='sdist' if name=='psycopg-c' else x['filename'].endswith('py3-none-any.whl'))]
 assert len(selected)==1
 item=selected[0];row={'name':name,'version':version,'metadata_url':url,'metadata_sha256':hashlib.sha256(body).hexdigest(),'observed_at':datetime.datetime.now(datetime.UTC).isoformat(),'requires_python':data['info']['requires_python'],'requires_dist':data['info'].get('requires_dist'),'license_expression':data['info'].get('license_expression'),'filename':item['filename'],'url':item['url'],'sha256':item['digests']['sha256']}
 with urllib.request.urlopen(item['url'],timeout=25) as r:archive=r.read(16*1024*1024+1)
 assert len(archive)<=16*1024*1024 and hashlib.sha256(archive).hexdigest()==row['sha256']
 (root/'downloads'/item['filename']).write_bytes(archive);row['verified_bytes']=len(archive);rows.append(row)
 (root/'fixed-inputs.json').write_text(json.dumps(rows,indent=2)+'\n')
print([(r['name'],r['version'],r['sha256']) for r in rows])
