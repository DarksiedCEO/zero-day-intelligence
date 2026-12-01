"""Curate both immutable budget rounds, never execute subject/vendor code."""
from pathlib import Path
import os,stat,hashlib,json,base64,subprocess
P=Path(__file__).resolve().parent;R=P.parents[1];S=R/'artifacts/mission-budget-mutations';C=S/'checkout-0a0dd48';rows=[];omitted=[]
def sha(b):return hashlib.sha256(b).hexdigest()
for base,dirs,files in os.walk(S,followlinks=False):
 for name in files:
  f=Path(base)/name;rel=f.relative_to(S);info=f.lstat();excluded=rel.parts[0]=='checkout-0a0dd48' or '__pycache__' in rel.parts or f.suffix=='.pyc'
  if stat.S_ISLNK(info.st_mode):
   if not excluded:raise ValueError('included source symlink')
   target=os.readlink(f);omitted.append({'source_relative':str(rel),'kind':'symlink','link_text':target,'link_text_sha256':sha(target.encode()),'reason':'checkout/environment symlink omitted; not followed'});continue
  if not stat.S_ISREG(info.st_mode):raise ValueError('nonregular input')
  b=f.read_bytes();row={'source_relative':str(rel),'bytes':len(b),'sha256':sha(b)}
  if excluded:row.update(kind='regular',reason='checkout/environment/cache omitted');omitted.append(row);continue
  dest=P/'evidence'/rel;dest.parent.mkdir(parents=True,exist_ok=True)
  with dest.open('xb') as out:out.write(b)
  row['packet_path']=str(dest.relative_to(P));rows.append(row)
(P/'curation-manifest.json').write_text(json.dumps({'included':rows,'omitted_regular_columns':['source_relative','bytes','sha256'],'omitted_regular':[[x['source_relative'],x['bytes'],x['sha256']] for x in omitted if x['kind']=='regular'],'omitted_symlink_columns':['source_relative','link_text','link_text_sha256'],'omitted_symlinks':[[x['source_relative'],x['link_text'],x['link_text_sha256']] for x in omitted if x['kind']=='symlink'],'omission_rule':'entire checkout-0a0dd48 plus __pycache__/*.pyc; symlinks recorded not followed'},separators=(',',':'))+'\n')
def git(*args):return subprocess.run(['/usr/bin/git',*args],cwd=C,capture_output=True,check=True).stdout
objects={};rounds=[]
def keep(oid,kind):
 if oid not in objects:objects[oid]={'kind':kind,'body_base64':base64.b64encode(git('cat-file',kind,oid)).decode()}
for label,commit,tree,path in [('original','2cf726f16d3fdfd261cf382f48f720b6496fb1a2','23e149c6854f37ab9f0bb75ee88e0ed0fb2cca6f','execution-2cf726f'),('strengthened','0a0dd48a2ed1071899177d95fd3a0f0d5a9b1e3b','28238a3bda6b7ca3ac7b70e6e0bbb4bd6ab4f6d3','v2-0a0dd48/execution')]:
 mapping=json.loads((S/path/'source-before.json').read_text());keep(commit,'commit');keep(tree,'tree')
 for name,value in mapping.items():
  parts=Path(name).parts
  for i in range(1,len(parts)):keep(git('rev-parse',commit+':'+('/'.join(parts[:i]))).decode().strip(),'tree')
  oid=git('rev-parse',commit+':'+name).decode().strip();keep(oid,'blob')
  if sha(base64.b64decode(objects[oid]['body_base64']))!=value:raise ValueError('Git/source mismatch')
 rounds.append({'label':label,'commit':commit,'tree':tree,'evidence_path':'evidence/'+path,'source_path_sha256':mapping})
(P/'git-bindings.json').write_text(json.dumps({'rounds':rounds,'objects':objects},indent=2)+'\n')
(P/'scope.json').write_text(json.dumps({'kind':'BUILDER_SYNTHETIC_BUDGET_MUTATION_CALIBRATION','catalog_entries':14,'lanes':['312','314'],'model_invocations':0,'real_spend':0,'qualification':'HELD','certified':False,'independently_verified':False,'old_catalogs_changed':False},indent=2)+'\n');print('included',len(rows),'omitted',len(omitted),'Gitobjects',len(objects))
