"""Closed universal wheel staging as data only; never import a staged package."""
from pathlib import Path,PurePosixPath
import hashlib,json,zipfile,stat,unicodedata,os
root=Path(__file__).resolve().parent;inputs=root/'inputs';inputs.mkdir();site=inputs/'site';site.mkdir();seen=set();total=0;rows=[]
packages={'psycopg-3.3.9-py3-none-any.whl':'d2d7d04a1ce6dab4f5b27316bea3b52585cafa2f2d631e5b09dd69823f5c26f6','typing_extensions-4.16.0-py3-none-any.whl':'481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8'}
for name,expected in packages.items():
 archive=root.parent/'psycopg-candidate-build-plan/downloads'/name;assert hashlib.sha256(archive.read_bytes()).hexdigest()==expected
 with zipfile.ZipFile(archive) as z:
  for item in z.infolist():
   name=item.filename;p=PurePosixPath(name);mode=item.external_attr>>16;key=unicodedata.normalize('NFC',name.rstrip('/')).casefold()
   assert name and not p.is_absolute() and '..' not in p.parts and '\\' not in name and ':' not in name and '\x00' not in name
   assert key not in seen and len(seen)<1000;seen.add(key)
   assert not item.flag_bits&1 and (stat.S_IFMT(mode) in [0,stat.S_IFREG,stat.S_IFDIR])
   assert not name.endswith('.pth') and '.data' not in p.parts
   total+=item.file_size;assert total<=4*1024*1024 and item.file_size<=1024*1024
   dest=site.joinpath(*p.parts)
   if item.is_dir():dest.mkdir(parents=True,exist_ok=True);continue
   dest.parent.mkdir(parents=True,exist_ok=True);assert not dest.exists();b=z.read(item)
   with dest.open('xb') as stream:assert stream.write(b)==len(b)
   rows.append({'path':str(dest.relative_to(inputs)),'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()})
lib=inputs/'lib';lib.mkdir();origin=root.parent/'postgres-lab/install/lib/libpq.5.dylib';assert origin.is_file() and not origin.is_symlink();b=origin.read_bytes();assert hashlib.sha256(b).hexdigest()=='a10fc91da3319ed3c1411ec78834594bc16074c35389e6011d5190f035e2f19c'
with (lib/'libpq.dylib').open('xb') as stream:assert stream.write(b)==len(b)
rows.append({'path':'lib/libpq.dylib','origin':str(origin.resolve()),'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()})
(root/'staged-inputs.json').write_text(json.dumps({'total_wheel_bytes':total,'files':rows},indent=2)+'\n');print(len(rows),'files staged as data; no import')
