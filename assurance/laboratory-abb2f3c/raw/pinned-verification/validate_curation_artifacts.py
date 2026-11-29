"""Saved-artifact consistency and canonical score recomputation; no native actions."""
from pathlib import Path
import datetime,hashlib,json,subprocess,sys
import xml.etree.ElementTree as ET
from zero_day.controller import code_digest
from zero_day.forecast_book import FrozenForecastBundle,forecast_digest,outcome_digest,score_frozen
from zero_day.phased_controller import PreparationRequest,PreparationReceipt,CompletionRequest,PhasedIntelligencePacket,preparation_digest
ROOT=Path.cwd();OUT=ROOT/'artifacts/pinned-verification'
COMMIT='abb2f3cac26c6991af26e67ec2447bd799ccea80';TREE='0ef82c8d9d4c6dce22908489d67941b349f915e9'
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
for name,total in [('unit312',844),('unit314',844),('binding-native312',101),('binding-native314',101)]:
 counts=junit(OUT/(name+'.xml'));assert counts=={'total':total,'failures':0,'errors':0,'skips':0}
 assert f'{total} passed' in (OUT/(name+'.log')).read_text();suites[name]=counts
for lane in ('312','314'):
 env=read(OUT/f'curation-environment{lane}.json');installed=read(OUT/f'curation-installed{lane}.stdout.log')
 assert env['git_head']==COMMIT and env['git_tree']==TREE and env['working_tree_status']==''
 bound(env['files']);assert installed['runtime_source_count']==23
 assert all(v['source_sha256']==v['installed_sha256'] for v in installed['runtime_source_files'].values())
 assert 'Success: no issues found in 23 source files' in (OUT/f'mypy{lane}.log').read_text()
mutations={}
for lane,total,killed in [('core-mutations-abb',22,21),('postgres-mutations-abb',37,35)]:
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
pg=read(ROOT/'artifacts/postgres-mutations-abb/report.json')
assert read(Path(pg['server_run'])/'lifecycle.json')==pg['lifecycle']
mutations['postgres-mutations-abb']['lifecycle']=lifecycle(Path(pg['server_run']))
folder=ROOT/'artifacts/phased-soak-smoke';summary=read(folder/'summary.json');heartbeat=read(folder/'heartbeat.json');supervisor=read(OUT/'phased-soak-supervisor.json')
assert summary['state']=='COMPLETED' and summary['cycles']==2 and summary['actual_resolved_cases']==48 and summary['exact_replay_checks']==1
assert summary['fixtures_observed']==['negative','positive'] and summary['certification']=='HELD' and summary['qualification']=='UNQUALIFIED_LABORATORY'
assert summary['source']['commit']==COMMIT and summary['source']['tree']==TREE and summary['source_unchanged'] is True
bound(summary['source']['files'])
assert summary['source']['interpreter_sha256']==sha(Path(sys.executable).resolve())
assert supervisor['exit_code']==0 and supervisor['summary_sha256']==heartbeat['summary_sha256']==sha(folder/'summary.json')
assert supervisor['child_elapsed_through_exit_seconds']>=summary['elapsed_before_publication_seconds']
server=Path(summary['server_run']);assert server.is_relative_to(folder/'server')
smoke_lifecycle=lifecycle(server,summary['lifecycle_sha256'])
records=[parse(line) for line in (folder/'cycles.jsonl').read_bytes().splitlines()]
assert len(records)==2 and [r['fixture'] for r in records]==['negative','positive']
assert sum(r['exact_replay_checks'] for r in records)==1
recomputed=[]
for record in records:
 prep=PreparationRequest.model_validate_json(json.dumps(record['preparation']));ready=PreparationReceipt.model_validate_json(json.dumps(record['prepared']))
 frozen=FrozenForecastBundle.model_validate_json(json.dumps(record['frozen']));completion=CompletionRequest.model_validate_json(json.dumps(record['completion']));packet=PhasedIntelligencePacket.model_validate_json(json.dumps(record['packet']))
 assert completion.preparation==prep and preparation_digest(prep)==ready.definition_sha256==packet.definition_sha256
 assert forecast_digest(frozen)==ready.forecast_sha256==packet.forecast_sha256 and outcome_digest(completion.outcomes)==packet.outcomes_sha256
 assert packet.code_sha256==code_digest() and frozen.dataset_sha256==prep.dataset_sha256==record['source_sha256']
 for field,model in [('preparation',prep),('completion',completion),('packet',packet)]:assert hashlib.sha256(model.model_dump_json().encode()).hexdigest()==record[field+'_sha256']
 computed=score_frozen(frozen,completion.outcomes)
 assert tuple(s.candidate_id for s in computed.scores)==tuple(s.hypothesis_id for s in packet.evaluations)==tuple(c.candidate_id for c in frozen.candidates)
 assert tuple(s.summary for s in computed.scores)==tuple(s.summary for s in packet.evaluations)
 assert packet.hypotheses_count==len(packet.evaluations)==len(frozen.candidates)
 assert all(e.summary.count==24 for e in packet.evaluations)
 stamps={name:datetime.datetime.fromisoformat(record[name]) for name in ['observed_at','prepared_at','cutoff','resolved_at','completed_at']}
 assert all(o.observed_at<=frozen.forecast_at for o in prep.observations)
 assert stamps['observed_at']<=frozen.forecast_at<=stamps['prepared_at']<=stamps['cutoff']<stamps['resolved_at']<=stamps['completed_at']
 if record['exact_replay_checks']:
  assert record['replay_ledger_head_sha256']==packet.ledger_head_sha256
  assert record['replay_frozen_sha256']==forecast_digest(frozen)
 recomputed.append({'fixture':record['fixture'],'candidate_count':len(computed.scores),'case_count':24,'definition_sha256':packet.definition_sha256,'forecast_sha256':forecast_digest(frozen),'outcomes_sha256':outcome_digest(completion.outcomes),'scores_equal':True,'summaries':[s.summary.model_dump(mode='json') for s in computed.scores]})
assert git('status','--porcelain').decode().strip()==''
result={'commit':COMMIT,'tree':TREE,'runtime_source_count':23,'source_clean_after':True,'pinned_source_hash_count':len(source_hashes),'pinned_source_hashes':source_hashes,'suites':suites,'mutations':mutations,'completed_smoke':{'cycles':2,'resolved_cases':48,'exact_replay_sequences':1,'supervisor_exit':0,'supervisor_elapsed_through_exit_seconds':supervisor['child_elapsed_through_exit_seconds'],'summary_sha256':sha(folder/'summary.json'),'heartbeat_sha256':sha(folder/'heartbeat.json'),'lifecycle':smoke_lifecycle,'score_recomputation':recomputed},'active_extended_soak':'Excluded; no completion claim, no growing artifact read/copy.','limits':['Builder-side saved-artifact consistency/recomputation, not independent assurance or certification.','No suite/mutation rerun, no database, IPC, helper execution or kernel change during curation.','Full forced-stop integration remains held; no aggregating limited101case native profile into a full integration pass.']}
(OUT/'curation-validation.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({'suites':suites,'core':f'{mutations["core-mutations-abb"]["killed"]}/22','postgres':f'{mutations["postgres-mutations-abb"]["killed"]}/37','smoke_scores_equal':True,'source_clean':True,'input_hashes':len(source_hashes)}))
