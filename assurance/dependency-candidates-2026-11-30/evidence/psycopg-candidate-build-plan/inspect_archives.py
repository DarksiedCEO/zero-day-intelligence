"""Bounded archive inspection; no extraction, imports, package hooks or executable code."""
from pathlib import Path,PurePosixPath
import json,tarfile,zipfile,stat,hashlib
root=Path(__file__).resolve().parent;rows=[];(root/'inspected-text').mkdir(exist_ok=True)
def route(n):
 p=PurePosixPath(n)
 if not n or '\\' in n or '\x00' in n or p.is_absolute() or '..' in p.parts or ':' in n:raise ValueError('unsafe archive route')
 return p
for f in sorted((root/'downloads').iterdir()):
 entries=[];total=0;seen=set()
 if f.name.endswith('.tar.gz'):
  with tarfile.open(f,'r:gz') as a:
   for m in a:
    route(m.name)
    if m.name in seen or len(seen)>=10000 or not(m.isfile() or m.isdir()):raise ValueError('duplicate/excess/nonregular archive entry')
    seen.add(m.name);total+=m.size
    if m.size>32*1024*1024 or total>128*1024*1024:raise ValueError('expanded limit')
    entries.append({'path':m.name,'bytes':m.size,'kind':'file' if m.isfile() else 'directory'})
    if m.isfile() and PurePosixPath(m.name).name in ['pyproject.toml','LICENSE.txt','cython_backend.py','setup.py']:
     if m.size>1024*1024:raise ValueError('selected text limit')
     stream=a.extractfile(m);assert stream is not None
     b=stream.read(1024*1024+1);assert len(b)==m.size
     (root/'inspected-text'/(f.name+'--'+m.name.replace('/','__'))).write_bytes(b)
 else:
  with zipfile.ZipFile(f) as a:
   for m in a.infolist():
    route(m.filename);mode=m.external_attr>>16
    if m.filename in seen or len(seen)>=10000 or stat.S_ISLNK(mode) or m.flag_bits&1:raise ValueError('duplicate/excess/link/encrypted ZIP')
    seen.add(m.filename);total+=m.file_size
    if m.file_size>32*1024*1024 or total>128*1024*1024:raise ValueError('expanded limit')
    entries.append({'path':m.filename,'bytes':m.file_size})
    if m.filename.endswith(('/METADATA','/LICENSE','/LICENSE.txt','/LICENSE.rst')):
     if m.file_size>1024*1024:raise ValueError('selected text limit')
     b=a.read(m);(root/'inspected-text'/(f.name+'--'+m.filename.replace('/','__'))).write_bytes(b)
 rows.append({'archive':f.name,'sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'entry_count':len(entries),'expanded_bytes':total,'entries':entries})
(root/'archive-inspection.json').write_text(json.dumps(rows,indent=2)+'\n');print([(r['archive'],r['entry_count'],r['expanded_bytes']) for r in rows])
