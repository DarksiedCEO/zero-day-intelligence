"""Supplement Python3.12 dependency only; no installation or execution."""
from pathlib import Path
import urllib.request,json,hashlib
p=Path(__file__).resolve().parent;u='https://pypi.org/pypi/typing-extensions/4.16.0/json'
with urllib.request.urlopen(u,timeout=20) as r:b=r.read(1024*1024+1)
assert len(b)<=1024*1024
(p/'raw/typing-extensions-4.16.0.json').write_bytes(b);d=json.loads(b);x=next(x for x in d['urls'] if x['filename'].endswith('py3-none-any.whl'))
with urllib.request.urlopen(x['url'],timeout=20) as r:a=r.read(1024*1024+1)
assert len(a)<=1024*1024 and hashlib.sha256(a).hexdigest()==x['digests']['sha256']
(p/'downloads'/x['filename']).write_bytes(a)
(p/'typing-input.json').write_text(json.dumps({'name':d['info']['name'],'version':d['info']['version'],'license_expression':d['info'].get('license_expression'),'requires_dist':d['info'].get('requires_dist'),'metadata_url':u,'filename':x['filename'],'url':x['url'],'sha256':x['digests']['sha256'],'verified_bytes':len(a)},indent=2)+'\n')
