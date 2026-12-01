"""Curate immutable proof data; no subject/test/vendor execution."""
from pathlib import Path
import json,hashlib,base64,subprocess,stat
P=Path(__file__).resolve().parent;R=P.parents[1];S=R/'artifacts/reviewer-transport-mutations';C=R/'artifacts/reviewer-operator-native-34ce1d9/checkout'
PIN='34ce1d96016ce73f33783cefedbaf7a28ebf5144';TREE='3660734dafca7b3d873bdacedee78c7390164cc3'
def git(*args):return subprocess.run(['/usr/bin/git',*args],cwd=C,capture_output=True,check=True).stdout
if git('rev-parse','HEAD').decode().strip()!=PIN or git('rev-parse','HEAD^{tree}').decode().strip()!=TREE:raise ValueError('wrong pin')
if git('status','--porcelain','--untracked-files=all','--','src','tools','tests','pyproject.toml','uv.lock','assurance/reviewer-reference-7085b69'):raise ValueError('dirty inputs')
rows=[]
for f in sorted(S.rglob('*')):
 if not f.is_file():continue
 if f.is_symlink() or not stat.S_ISREG(f.lstat().st_mode):raise ValueError('unsafe source')
 rel=f.relative_to(S);b=f.read_bytes();omit='__pycache__' in rel.parts or f.suffix=='.pyc';row={'source':str(f),'source_relative':str(rel),'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest(),'included':not omit}
 if omit:row['reason']='bytecode/cache, not execution evidence'
 else:
  d=P/'evidence'/rel;d.parent.mkdir(parents=True,exist_ok=True)
  with d.open('xb') as stream:stream.write(b)
  row['packet_path']=str(d.relative_to(P))
 rows.append(row)
(P/'curation-manifest.json').write_text(json.dumps({'files':rows,'copied_count':sum(x['included'] for x in rows)},indent=2)+'\n')
mapping=json.loads((S/'execution-34ce1d9-matching/source-before.json').read_text());objects={}
def keep(oid,kind):
 if oid not in objects:
  body=git('cat-file',kind,oid);objects[oid]={'kind':kind,'body_base64':base64.b64encode(body).decode()}
keep(PIN,'commit');keep(TREE,'tree')
for name,expected in mapping.items():
 parts=Path(name).parts
 for i in range(1,len(parts)):
  oid=git('rev-parse',f'{PIN}:'+('/'.join(parts[:i]))).decode().strip();keep(oid,'tree')
 oid=git('rev-parse',f'{PIN}:{name}').decode().strip();keep(oid,'blob');body=base64.b64decode(objects[oid]['body_base64'])
 if hashlib.sha256(body).hexdigest()!=expected:raise ValueError('map differs from Git blob')
(P/'git-bindings.json').write_text(json.dumps({'commit':PIN,'tree':TREE,'source_path_sha256':mapping,'objects':objects},indent=2)+'\n')
(P/'scope.json').write_text(json.dumps({'evidence_kind':'BUILDER_MUTATION_CALIBRATION','catalog_entries':18,'lanes':['312','314'],'model_invocations':0,'reviewer_activation':'UNVERIFIED','qualification':'HELD','certified':False,'independently_verified':False,'old_core_catalog_expanded':False,'old_postgres_catalog_expanded':False,'model_count_basis':'Fixed deterministic offline code; not a model-dispatch instrumentation claim.'},indent=2)+'\n');print('copied',sum(x['included'] for x in rows),'objects',len(objects))
