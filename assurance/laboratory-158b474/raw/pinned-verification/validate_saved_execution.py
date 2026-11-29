"""Validate saved public synthetic outputs; no database/provider execution."""
from pathlib import Path
import argparse, datetime, hashlib, json, subprocess, sys
import xml.etree.ElementTree as ET
from zero_day.contracts import Outcome
from zero_day.controller import code_digest
from zero_day.forecast_book import FrozenForecastBundle, forecast_digest, outcome_digest, score_frozen
from zero_day.phased_controller import PreparationRequest, CompletionRequest, PreparationReceipt, PhasedIntelligencePacket, preparation_digest

parser=argparse.ArgumentParser(); parser.add_argument('--lane',choices=['312','314'],required=True)
args=parser.parse_args(); root=Path.cwd(); out=root/'artifacts/pinned-verification'
commit='158b474bbaa93fb9b2cb8a80184e91dc8a4888aa'; tree='37dac56e227935f6b5cfdedef0fa5e2186764726'
def git(*argv):return subprocess.check_output(['/usr/bin/git',*argv],cwd=root)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read_json(p):
 def closed_pairs(items):
  value={}
  for key,item in items:
   assert key not in value
   value[key]=item
  return value
 return json.loads(p.read_bytes(),object_pairs_hook=closed_pairs,parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite')))
assert git('rev-parse','HEAD').decode().strip()==commit
assert git('rev-parse','HEAD^{tree}').decode().strip()==tree
assert git('status','--porcelain').decode().strip()==''
lane=args.lane; folder=root/'artifacts'/('phased-cli-'+lane)
summary=read_json(folder/'summary.json'); heartbeat=read_json(folder/'heartbeat.json')
supervisor=read_json(out/('cli'+lane+'-supervisor.json'))
assert summary['state']=='COMPLETED' and summary['cycles']==2
assert summary['qualification']=='UNQUALIFIED_LABORATORY' and summary['certification']=='HELD'
assert summary['source_unchanged'] is True and summary['server_stopped'] is True
assert summary['source']['commit']==commit and summary['source']['tree']==tree
assert supervisor['exit_code']==0 and supervisor['subject_commit']==commit
assert supervisor['summary_sha256']==heartbeat['summary_sha256']==sha(folder/'summary.json')
assert summary['source']['interpreter_sha256']==sha(Path(sys.executable).resolve())
source_checks={}
for name,digest in summary['source']['files'].items():
 p=root/name; assert sha(p)==digest==hashlib.sha256(git('show',f'{commit}:{name}')).hexdigest()
 source_checks[name]=digest
xmlpath=out/('python'+lane+'.xml'); body=xmlpath.read_bytes(); assert b'<!DOCTYPE' not in body
xml=ET.fromstring(body); cases=list(xml.iter('testcase'))
counts={'total':len(cases),'failures':sum(c.find('failure') is not None for c in cases),'errors':sum(c.find('error') is not None for c in cases),'skips':sum(c.find('skipped') is not None for c in cases)}
assert counts=={'total':860,'failures':0,'errors':0,'skips':0}
assert sum(int(s.attrib['tests']) for s in xml.iter('testsuite'))==860
assert len({(c.attrib.get('classname'),c.attrib['name']) for c in cases})==860
assert '860 passed' in (out/('python'+lane+'.log')).read_text()
server=Path(summary['server_run']); assert server.is_relative_to(folder/'server')
lifecycle=read_json(server/'lifecycle.json'); connection=read_json(server/'connection.json')
identity=read_json(server/'server-identity.json'); marker=read_json(server/'.genesis-postgres-lab.json')
assert sha(server/'lifecycle.json')==summary['lifecycle_sha256']
assert lifecycle['lifecycle_version']==2 and lifecycle['server_started'] is True and lifecycle['stopped'] is True and lifecycle['faults']==[]
assert lifecycle['lab_id']==connection['lab_id']==marker['lab_id']
assert type(identity) is list and len(identity)==3
assert identity[1:]==[connection['database'],connection['user']]
assert marker['data_dir']==connection['data_dir']
assert len(lifecycle['processes'])==1
process=lifecycle['processes'][0]
assert all(process[k] is True for k in ('parent_owned','started','ready','reaped'))
assert type(process['returncode']) is int and process['returncode']==0
assert process['shutdown']=={'method':'Popen.send_signal','signal':2,'attempted':True,'forced':False}
assert type(process['shutdown']['signal']) is int
assert not Path(lifecycle['socket_alias']).parent.exists()
records=[read_json_line for read_json_line in (json.loads(line) for line in (folder/'cycles.jsonl').read_text().splitlines())]
assert len(records)==2 and [r['fixture'] for r in records]==['positive','negative']
recomputed=[]
for record in records:
 prep=PreparationRequest.model_validate_json(json.dumps(record['preparation']))
 prepared=PreparationReceipt.model_validate_json(json.dumps(record['prepared']))
 frozen=FrozenForecastBundle.model_validate_json(json.dumps(record['frozen']))
 completion=CompletionRequest.model_validate_json(json.dumps(record['completion']))
 packet=PhasedIntelligencePacket.model_validate_json(json.dumps(record['packet']))
 assert completion.preparation==prep
 assert preparation_digest(prep)==prepared.definition_sha256==packet.definition_sha256
 assert forecast_digest(frozen)==prepared.forecast_sha256==packet.forecast_sha256
 assert outcome_digest(completion.outcomes)==packet.outcomes_sha256
 assert packet.code_sha256==code_digest()
 for field,model in [('preparation',prep),('completion',completion),('packet',packet)]:
  assert hashlib.sha256(model.model_dump_json().encode()).hexdigest()==record[field+'_sha256']
 assert frozen.dataset_sha256==prep.dataset_sha256==record['source_sha256']
 assert frozen.baseline==prep.baseline and frozen.baseline_name==prep.baseline_name==packet.baseline_id
 stamps={name:datetime.datetime.fromisoformat(record[name]) for name in ['observed_at','prepared_at','cutoff','resolved_at','completed_at']}
 assert all(o.observed_at<=frozen.forecast_at for o in prep.observations)
 assert stamps['observed_at']<=frozen.forecast_at<=stamps['prepared_at']<=stamps['cutoff']<stamps['resolved_at']<=stamps['completed_at']
 computed=score_frozen(frozen,completion.outcomes)
 assert tuple(s.candidate_id for s in computed.scores)==tuple(e.hypothesis_id for e in packet.evaluations)
 assert tuple(s.summary for s in computed.scores)==tuple(e.summary for e in packet.evaluations)
 assert len(frozen.candidates)==packet.hypotheses_count==len(packet.evaluations)
 assert all(e.summary.count==24 for e in packet.evaluations)
 assert packet.stage_history==('STARTED','SCOUTED','SYNTHESIZED','EXPERIMENTED','CHALLENGED','ARBITRATED',packet.outcome.value)
 assert packet.outcome is (Outcome.HELD if record['fixture']=='positive' else Outcome.NO_DISCOVERY)
 assert packet.certification=='HELD' and packet.qualification=='UNQUALIFIED_LABORATORY'
 recomputed.append({'fixture':record['fixture'],'forecast_sha256':forecast_digest(frozen),'outcomes_sha256':outcome_digest(completion.outcomes),'definition_sha256':packet.definition_sha256,'candidate_count':len(computed.scores),'case_count':24,'summaries':[s.summary.model_dump(mode='json') for s in computed.scores],'packet_scores_equal':True,'actual_timestamps':{**{k:v.isoformat() for k,v in stamps.items()},'forecast_at':frozen.forecast_at.isoformat()}})
assert git('status','--porcelain').decode().strip()==''
report={'commit':commit,'tree':tree,'lane':lane,'python':sys.version,'junit_counts':counts,'source_hashes_checked':source_checks,'parent_supervisor_cli_exit':supervisor['exit_code'],'parent_supervisor_elapsed_seconds':supervisor['child_invocation_elapsed_seconds'],'summary_sha256':sha(folder/'summary.json'),'heartbeat_sha256':sha(folder/'heartbeat.json'),'lifecycle_sha256':sha(server/'lifecycle.json'),'lifecycle_reaped':True,'normal_unforced_shutdown':True,'socket_alias_absent':True,'score_recomputation':recomputed,'source_clean_after':True,'limits':['Saved-artifact recomputation on same host, not independent E4/E5 or certification.','Original suite command reconstructed; original suite exits separately attributed to parent continuation record.','No database/server/provider execution in this validator.']}
(out/('validated'+lane+'.json')).write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'lane':lane,'junit_counts':counts,'cli_exit':supervisor['exit_code'],'recomputed_controls':len(recomputed),'score_equality':True,'source_clean':True}))
