"""Pinned standalone transport calibration. Preparation does not authorize execution."""
from pathlib import Path
import argparse,datetime,hashlib,importlib.util,json,math,os,shutil,stat,subprocess,sys,tempfile,time
import xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
SCOPES=('src','tests','tools','assurance/reviewer-reference-7085b69','pyproject.toml','uv.lock')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,obj):p.write_text(json.dumps(obj,indent=2)+'\n')
def git(root,*args):return subprocess.run(['/usr/bin/git',*args],cwd=root,capture_output=True,check=True).stdout
def source_map(root):
 names=git(root,'ls-files','-z','--',*SCOPES).decode().split('\0');names=[n for n in names if n]
 assert names and all(not Path(n).is_absolute() and '..' not in Path(n).parts for n in names)
 expected=set(names)
 for directory in SCOPES[:4]:
  for f in (root/directory).rglob('*'):
   if '__pycache__' in f.parts or f.suffix=='.pyc':continue
   if f.is_file():assert str(f.relative_to(root)) in expected,'untracked/ignored snapshot input'
 result={}
 for n in names:
  f=root/n;assert not f.is_symlink() and stat.S_ISREG(f.lstat().st_mode)
  result[n]=sha(f)
 return result
def bind(root,commit,tree,expected=None):
 assert git(root,'rev-parse','HEAD').decode().strip()==commit
 assert git(root,'rev-parse','HEAD^{tree}').decode().strip()==tree
 assert not git(root,'status','--porcelain','--untracked-files=all','--',*SCOPES),'dirty scoped inputs'
 subprocess.run(['/usr/bin/git','diff','--quiet','HEAD'],cwd=root,check=True)
 result=source_map(root)
 for n,s in result.items():assert hashlib.sha256(git(root,'show',f'{commit}:{n}')).hexdigest()==s
 if expected is not None:assert result==expected,'source changed'
 return result
def copy_subject(root,target,mapping):
 target.mkdir()
 for n,s in mapping.items():
  d=target/n;d.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(root/n,d);assert sha(d)==s
 return {n:sha(target/n) for n in mapping}
def single_case(junit,test):
 try:
  root=ET.parse(junit).getroot();cases=list(root.iter('testcase'))
  return len(cases)==1 and cases[0].get('name')==test.split('::',1)[1] and cases[0].get('classname','').endswith(Path(test.split('::')[0]).stem) and not list(root.iter('error')) and not list(root.iter('skipped'))
 except (OSError,ET.ParseError):return False
def installed(root,interpreter,mapping):
 code="""import importlib.metadata as m,json,sys,pathlib,hashlib
s=json.loads(sys.argv[1]);d=m.distribution('zero-day-intelligence');u=d.read_text('direct_url.json');assert not(u and json.loads(u).get('dir_info',{}).get('editable'))
r={}
for k,v in s.items():
 p=d.locate_file(k);assert p.is_file();x=hashlib.sha256(p.read_bytes()).hexdigest();assert x==v,(k,x,v);r[k]={'path':str(p),'sha256':x}
print(json.dumps({'executable':sys.executable,'version':sys.version,'base_prefix':sys.base_prefix,'module_files':r,'direct_url_json':u}))
"""
 modules={n.removeprefix('src/'):s for n,s in mapping.items() if n.startswith('src/zero_day/') and n.endswith('.py')}
 r=subprocess.run([str(interpreter),'-I','-B','-c',code,json.dumps(modules)],cwd=root,capture_output=True,text=True,timeout=20)
 assert r.returncode==0,('installed package mismatch',r.stderr)
 return json.loads(r.stdout)
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',required=True,type=Path);p.add_argument('--commit',required=True);p.add_argument('--tree',required=True);p.add_argument('--output',required=True,type=Path);p.add_argument('--lane',choices=['312','314','both'],default='both');p.add_argument('--timeout',type=float,default=30);a=p.parse_args()
 assert len(a.commit)==len(a.tree)==40 and all(x in '0123456789abcdef' for x in a.commit+a.tree)
 assert math.isfinite(a.timeout) and 0<a.timeout<=120
 root=a.source.resolve(strict=True);out=a.output.absolute();assert out.is_absolute() and out.is_relative_to(HERE) and not out.exists();out.mkdir(parents=True)
 report={'state':'INCONCLUSIVE','source_binding':'UNBOUND','commit':a.commit,'tree':a.tree,'results':[],'started_at':datetime.datetime.now(datetime.UTC).isoformat(),'harness_sha256':sha(Path(__file__)),'catalog_sha256':sha(HERE/'catalog.json')};start=time.monotonic();mapping=None
 try:
  mapping=bind(root,a.commit,a.tree);write(out/'source-before.json',mapping)
  spec=importlib.util.spec_from_file_location('pinned_mutation_check',root/'tools/mutation_check.py');module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
  report['canonical_mutation_module_sha256']=sha(root/'tools/mutation_check.py');assert len(module.MUTATIONS)==32
  catalog=json.loads((HERE/'catalog.json').read_text())['mutations'];assert len(catalog)==18
  lanes=['312','314'] if a.lane=='both' else [a.lane]
  for lane in lanes:
   interpreter=root/('.venv' if lane=='312' else '.venv314')/'bin/python';assert interpreter.is_file()
   env=installed(root,interpreter,mapping);env['executable_binary_sha256']=sha(interpreter.resolve());write(out/f'interpreter-{lane}.json',env)
   for definition in catalog:
    mutation=module.Mutation(**{k:definition[k] for k in ['name','path','old','new','test']});record={'lane':lane,'mutation':definition,'state':'INCONCLUSIVE','raw_canonical_classification':None};report['results'].append(record)
    place=out/lane/mutation.name;place.mkdir(parents=True);write(place/'patch.json',definition);record['patch_sha256']=sha(place/'patch.json')
    with tempfile.TemporaryDirectory(prefix='snapshot-',dir=place) as tmp:
     snapshot=Path(tmp)/'subject';before=copy_subject(root,snapshot,mapping);write(place/'snapshot-before.json',before)
     assert sha(snapshot/mutation.path)==definition['prepared_source_sha256'],'prepared target differs from pin'
     assert sha(snapshot/'tests'/mutation.test.split('::')[0])==definition['designated_test_sha256'],'prepared detector differs from pin'
     record['target_before_sha256']=sha(snapshot/mutation.path);record['test_sha256']=sha(snapshot/'tests'/mutation.test.split('::')[0]);record['native_control']=definition['native']
     baseline=module.run_tests(interpreter,snapshot,mutation.test,place/'baseline',a.timeout);record['baseline']=baseline
     assert {n:sha(snapshot/n) for n in before}==before,'baseline modified copied input'
     if baseline['classification']!='SURVIVED' or baseline['returncode']!=0 or not single_case(place/'baseline/junit.xml',mutation.test):record['reason']='clean exact single-case baseline not established; mutant not run'
     else:
      module.apply_patch(snapshot/mutation.path,mutation.old,mutation.new);after={n:sha(snapshot/n) for n in before};assert [n for n in before if before[n]!=after[n]]==[mutation.path];write(place/'snapshot-patched.json',after);record['target_after_sha256']=after[mutation.path]
      mutant=module.run_tests(interpreter,snapshot,mutation.test,place/'mutant',a.timeout);record['mutant']=mutant;record['raw_canonical_classification']=mutant['classification']
      assert {n:sha(snapshot/n) for n in after}==after,'mutant modified copied input'
      if single_case(place/'mutant/junit.xml',mutation.test):record['state']=mutant['classification']
      else:record['reason']='mutant did not retain exact designated single-case identity'
    write(place/'record.json',record);write(out/'report.json',report);print(lane,mutation.name,record['state'],flush=True)
  bind(root,a.commit,a.tree,mapping);write(out/'source-after.json',source_map(root));report['source_binding']='PINNED_CLEAN';report['source_unchanged']=True
  report['killed']=sum(r['state']=='KILLED' for r in report['results']);report['total']=len(report['results']);report['state']='PASSED' if report['total']==18*len(lanes) and report['killed']==report['total'] else 'NOT_PASSED'
 except BaseException as e:
  report['error']={'type':type(e).__name__,'message':str(e)};report['state']='INCONCLUSIVE'
  if mapping is not None:
   try:bind(root,a.commit,a.tree,mapping);report['source_binding']='PINNED_CLEAN';report['source_unchanged']=True
   except BaseException as changed:report['source_binding']='INVALIDATED';report['source_error']=str(changed)
 finally:
  report['ended_at']=datetime.datetime.now(datetime.UTC).isoformat();report['elapsed_seconds']=time.monotonic()-start;write(out/'report.json',report)
 return 0 if report['state']=='PASSED' else 1
if __name__=='__main__':raise SystemExit(main())
