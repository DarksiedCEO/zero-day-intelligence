"""Pinned source-soak pure/fake-owner controls; never start a database."""
from pathlib import Path
import copy,hashlib,importlib.util,json,subprocess,sys,tarfile,io,tempfile,contextlib
import pytest
P='5e6f4cc9df9d7d6957181432444d2388902d8987';T='769a3e77e1d9aa57a3c321d01bcd0fa1d576a7ec'
O=Path(__file__).resolve().parent;R=O.parents[1]
assert subprocess.check_output(['/usr/bin/git','rev-parse',P+'^{tree}'],cwd=R,text=True).strip()==T
SCOPE=['src','tools','tests/test_source_soak.py','tests/test_source_completion.py','tests/test_source_laboratory_cli.py','pyproject.toml']
archive=subprocess.check_output(['/usr/bin/git','archive',P,*SCOPE],cwd=R)
(O/'archive.sha256').write_text(hashlib.sha256(archive).hexdigest()+'\n')
root=O/'snapshot';root.mkdir(exist_ok=False)
with tarfile.open(fileobj=io.BytesIO(archive)) as tar:tar.extractall(root,filter='data')
sys.path.insert(0,str(root/'src'));sys.path.insert(0,str(root/'tools'))
import soak_source_laboratory as m
assert Path(m.__file__).resolve()==root/'tools/soak_source_laboratory.py'
import zero_day.source_completion
assert Path(zero_day.source_completion.__file__).resolve().is_relative_to(root/'src')
results=[]
def record(name,call,deny=False):
 try:
  value=call()
 except Exception as exc:
  results.append({'name':name,'denied':True,'type':type(exc).__name__,'message':str(exc),'expected_denial':deny})
  if not deny:raise
 else:
  results.append({'name':name,'denied':False,'expected_denial':deny,'result':value})
  assert not deny,name
path=R/'artifacts/source-cli-6accfbf-execution/artifacts/source-final312/cycles.jsonl'
records=[json.loads(x) for x in path.read_bytes().splitlines()];assert len(records)==2
origin={'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'status':'Previously completed finite-run export; this probe only revalidates its bytes against the new projection, not a new driver/native run.'}
for i,body in enumerate(records):
 projected=m.project(body,i,'positive' if i==0 else 'negative')
 record('projection-'+str(i),lambda p=projected:{'fixture':p['fixture'],'sources_retained':'sources' in p,'replay':p['exact_replay_checks'],'source_count':p['source_count'],'phase_time':p['prepared_at']})
for fault in ['modelhash','rawsource','historicalbuild','workerclaim','workerallowedsubset','ledgerhead','sourcebinding','score']:
 body=copy.deepcopy(records[0])
 if fault=='modelhash':body['model_sha256']['frozen']='0'*64
 if fault=='rawsource':body['sources'][0]['raw_utf8']+=' '
 if fault=='historicalbuild':body['historical_packet']['code_sha256']='0'*64
 if fault in {'workerclaim','workerallowedsubset'}:
  worker=body['worker_capture']['workers'][0];reply=json.loads(worker['result']['stdout'])
  if fault=='workerclaim':reply['hypotheses'][0]['statement']='different public claim'
  else:reply['hypotheses'][0]['observation_ids']=['obs-00']
  worker['result']['stdout']=json.dumps(reply);worker['stdout_sha256']=hashlib.sha256(worker['result']['stdout'].encode()).hexdigest()
 if fault=='ledgerhead':body['events'][-1]['sha256']='0'*64
 if fault=='sourcebinding':body['sources'][0]['binding']['observation']['value']=.1
 if fault=='score':body['packet']['evaluation']['score']['scores'][0]['summary']['brier']=.99
 record('denial-'+fault,lambda b=body:m.project(b,0,'positive'),deny=True)
# Run the pinned tests, all database I/O explicitly substituted by their fixtures.
code=pytest.main(['-q','-p','no:cacheprovider','-c',str(root/'pyproject.toml'),str(root/'tests/test_source_soak.py'),'--junitxml='+str(O/'tests.xml')])
assert code==0
(O/'results.json').write_text(json.dumps({'pin':P,'tree':T,'python':sys.version,'archive_sha256':hashlib.sha256(archive).hexdigest(),'native_database_executed':False,'input_export':origin,'projection_controls':results,'pinned_test_exit':code},indent=2)+'\n')
print(json.dumps({'projection_controls':len(results),'pinned_test_exit':code,'no_native':True}))
