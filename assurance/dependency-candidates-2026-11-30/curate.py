"""Copy fixed investigation evidence only, omitting vendor distributions/native files."""
from pathlib import Path
import hashlib,json,shutil
repo=Path(__file__).resolve().parents[2];dest=Path(__file__).resolve().parent
names=['overnight-dependency-preflight-2026-11-30','psycopg-candidate-build-plan','local-build-isolation-feasibility','psycopg-pure-candidate-preflight','psycopg-pure-candidate-qualification'];manifest=[];total=0;sourcechecks=[]
for name in names:
 root=repo/'artifacts'/name;inv=json.loads((root/'inventory.json').read_text());entries=inv['files'];mismatch=[]
 for x in entries:
  f=root/x['path']
  if not f.is_file() or f.stat().st_size!=x['bytes'] or hashlib.sha256(f.read_bytes()).hexdigest()!=x['sha256']:mismatch.append(x['path'])
 sourcechecks.append({'source_directory':str(root),'inventory_sha256':hashlib.sha256((root/'inventory.json').read_bytes()).hexdigest(),'listed_count':len(entries),'entry_content_mismatches':mismatch})
 assert not mismatch
 for f in sorted(root.rglob('*')):
  if not f.is_file():continue
  assert not f.is_symlink()
  rel=f.relative_to(root);reason=None
  if name=='psycopg-candidate-build-plan' and rel.parts[0]=='downloads':reason='Hash-verified vendor distribution archive omitted'
  if name=='psycopg-pure-candidate-qualification' and rel.parts[0]=='inputs' and rel!=Path('inputs/probe.py'):reason='Staged vendor/native candidate input omitted; identities retained'
  body=f.read_bytes();row={'source_path':str(f),'relative_source_path':str(rel),'bytes':len(body),'sha256':hashlib.sha256(body).hexdigest(),'included':reason is None}
  if reason:row['omission_reason']=reason
  else:
   target=dest/'evidence'/name/rel;target.parent.mkdir(parents=True,exist_ok=True)
   with target.open('xb') as out:assert out.write(body)==len(body)
   row['packet_path']=str(target.relative_to(dest));total+=len(body);assert total<=8*1024*1024
  manifest.append(row)
(dest/'curation-manifest.json').write_text(json.dumps({'copied_payload_bytes':total,'cap_bytes':8*1024*1024,'files':manifest},indent=2)+'\n')
(dest/'source-inventory-checks.json').write_text(json.dumps(sourcechecks,indent=2)+'\n');print('copied',sum(x['included'] for x in manifest),'files',total,'bytes; omitted',sum(not x['included'] for x in manifest))
