"""Saved-artifact consistency and canonical score recomputation; no native actions."""
from pathlib import Path
import datetime,hashlib,json,subprocess,sys
import xml.etree.ElementTree as ET
from zero_day.controller import code_digest
from zero_day.forecast_book import FrozenForecastBundle,forecast_digest,outcome_digest,score_frozen
from zero_day.phased_controller import PreparationRequest,PreparationReceipt,CompletionRequest,PhasedIntelligencePacket,preparation_digest
ROOT=Path.cwd();OUT=ROOT/'artifacts/pinned-verification'
COMMIT='1dc14293fd56bba50e5c9842862931c5e95999fc';TREE='9210160e9513bb8c43f05799015661cdc530fc3c'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def parse(raw):
 def pairs(items):
  value={}
  for key,item in items:
   assert key not in value
   value[key]=item
  return value
 def nonfinite(_):raise ValueError('nonfinite JSON')
 return json.loads(raw,object_pairs_hook=pairs,parse_constant=nonfinite)
def read(p):return parse(p.read_bytes())
def git(*args):return subprocess.check_output(['/usr/bin/git',*args],cwd=ROOT)
assert git('rev-parse','HEAD').decode().strip()==COMMIT and git('rev-parse','HEAD^{tree}').decode().strip()==TREE
assert git('status','--porcelain').decode().strip()==''
source_hashes={}
def bound(hashes):
 for name,digest in hashes.items():
  path=ROOT/name;assert path.resolve()==path and path.is_file() and not path.is_symlink()
  assert sha(path)==digest==hashlib.sha256(git('show',f'{COMMIT}:{name}')).hexdigest()
  if name in source_hashes:assert source_hashes[name]==digest
  source_hashes[name]=digest

def junit(path):
 raw=path.read_bytes();assert b'<!DOCTYPE' not in raw
 xml=ET.fromstring(raw);cases=list(xml.iter('testcase'))
 result={'total':len(cases),'failures':sum(c.find('failure') is not None for c in cases),'errors':sum(c.find('error') is not None for c in cases),'skips':sum(c.find('skipped') is not None for c in cases)}
 assert sum(int(s.attrib['tests']) for s in xml.iter('testsuite'))==len(cases)
 return result
suites={}
for name,total in [('unit312',887),('unit314',887),('native312',159),('native314',159)]:
 counts=junit(OUT/(name+'.xml'));assert counts=={'total':total,'failures':0,'errors':0,'skips':0}
 assert f'{total} passed' in (OUT/(name+'.log')).read_text();suites[name]=counts
for lane in ('312','314'):
 env=read(OUT/f'curation-environment{lane}.json');installed=read(OUT/f'curation-installed{lane}.stdout.log')
 assert env['git_head']==COMMIT and env['git_tree']==TREE and env['working_tree_status']==''
 bound(env['files']);assert installed['runtime_source_count']==24
 assert all(v['source_sha256']==v['installed_sha256'] for v in installed['runtime_source_files'].values())
 assert 'Success: no issues found in 24 source files' in (OUT/f'curation-mypy{lane}.stdout.log').read_text()
mutations={}
for lane,total,killed in [('core-mutations-1dc',24,23),('postgres-mutations-1dc',39,37)]:
 folder=ROOT/'artifacts'/lane;r=read(folder/'report.json');assert r['total']==total and r['killed']==killed
 assert r['source_binding']=='PINNED_CLEAN' and r['source_unchanged'] is True
 identity=r.get('git_base_identity',r.get('git_identity'))
 assert identity==({'commit':COMMIT,'tree':TREE} if type(identity) is dict else [COMMIT,TREE])
 bound(r['source_hashes']);measurements=[]
 for item in r['results']:
  mutation=item['mutation'];name=mutation['name'];before=(ROOT/'src/zero_day'/mutation['path']).read_text()
  assert before.count(mutation['old'])==1 and sha(ROOT/'src/zero_day'/mutation['path'])==item['source_before_sha256']
  assert hashlib.sha256(before.replace(mutation['old'],mutation['new'],1).encode()).hexdigest()==item['source_after_sha256']
  assert hashlib.sha256(json.dumps(mutation,sort_keys=True).encode()).hexdigest()==item['patch_sha256']
  testfile=(ROOT/'tests'/mutation['test'].split('::')[0]).resolve();assert testfile.is_relative_to(ROOT) and sha(testfile)==item['test_sha256']
  for phase in ('baseline','mutant'):
   data=item[phase];location=folder/name/phase
   names={'stdout_sha256':'stdout.log','stderr_sha256':'stderr.log','junit_sha256':'junit.xml','exception_classes_sha256':'junit.classes.json','exception_plugin_sha256':'mutation_exception_plugin.py'}
   for field,filename in names.items():assert sha(location/filename)==data[field]
   counts=junit(location/'junit.xml');classes=read(location/'junit.classes.json');rc=data['returncode']
   classification='INCONCLUSIVE'
   if counts['total'] and not counts['errors'] and not counts['skips']:
    if rc==0 and not counts['failures']:classification='SURVIVED'
    elif rc==1 and counts['failures'] and len(classes)==counts['failures'] and all(c in {'builtins.AssertionError','pytest.fail'} for c in classes):classification='KILLED'
   assert classification==data['classification']
   if phase=='baseline':assert classification=='SURVIVED' and rc==0
   else:assert classification==item['state']
  measurements.append({'name':name,'classification':item['state'],'baseline_tests':junit(folder/name/'baseline/junit.xml'),'mutant_tests':junit(folder/name/'mutant/junit.xml')})
 assert sum(m['classification']=='KILLED' for m in measurements)==killed
 mutations[lane]={'killed':killed,'total':total,'nonkills':[m for m in measurements if m['classification']!='KILLED'],'measurements':measurements,'source_binding':r['source_binding'],'source_unchanged':r['source_unchanged']}

def lifecycle(server,expected_sha=None):
 raw=server/'lifecycle.json';value=read(raw)
 if expected_sha is not None:assert sha(raw)==expected_sha
 assert value['lifecycle_version']==2 and value['server_started'] is True and value['stopped'] is True and value['faults']==[]
 assert len(value['processes'])==1
 process=value['processes'][0]
 assert all(process[k] is True for k in ('parent_owned','started','ready','reaped'))
 assert type(process['returncode']) is int and process['returncode']==0
 assert process['shutdown']=={'method':'Popen.send_signal','signal':2,'attempted':True,'forced':False}
 assert not Path(value['socket_alias']).parent.exists()
 return {'sha256':sha(raw),'normal_unforced_reaping':True,'recorded_pid':process['pid'],'socket_alias_absent':True}
pg=read(ROOT/'artifacts/postgres-mutations-1dc/report.json')
assert read(Path(pg['server_run'])/'lifecycle.json')==pg['lifecycle']
mutations['postgres-mutations-1dc']['lifecycle']=lifecycle(Path(pg['server_run']))

(OUT/'curation-validation.json').write_text(json.dumps({'suites':suites,'mutations':mutations,'source_hashes':source_hashes,'source_clean':True,'no_cli_run':True},indent=2)+'\n')
print('Saved suites, mutation classifications, hashes and normal PostgreSQL reaping validated.')
