from pathlib import Path
import hashlib,json,shutil
O=Path(__file__).resolve().parent;M=O.parents[1];R=M/'artifacts/source-controller-1849bb9-execution'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def emit(n,v):(O/n).write_text(json.dumps(v,indent=2)+'\n')
s=json.loads((O/'summary.json').read_text());assert s['state']=='COMPLETED';server=Path(s['server_run']);assert server.is_relative_to(R/'artifacts/source-controller-concurrency-review/server')
for p in server.iterdir():
 if p.is_file() and not p.is_symlink() and p.name!='.genesis-empty-pgpass':
  d=O/'server-proof'/p.name;d.parent.mkdir(exist_ok=True);shutil.copyfile(p,d)
v=json.loads((server/'lifecycle.json').read_text());assert sha(server/'lifecycle.json')==s['lifecycle_sha256'];assert v==s['lifecycle'] and v['stopped'] and not v['faults']
assert len(v['processes'])==1 and v['processes'][0]['returncode']==0 and v['processes'][0]['reaped'] and not v['processes'][0]['shutdown']['forced']
before=json.loads((O/'identity-before.json').read_text());assert before==json.loads((O/'identity-after.json').read_text())
measurements=[]
for name in ['retraction-first','freeze-first','competing-prepare']:
 p=json.loads((O/(name+'.json')).read_text());state=p['state'];assert state['worker_dispatches']==len(state['workers'])==len(state['startups'])==1
 startup=state['startups'][0];assert startup['backend']=='macos-seatbelt' and len(startup['checks'])==7 and all(c['passed'] for c in startup['checks'])
 worker=state['workers'][0];assert worker['read_roots']==[] and worker['result']['returncode']==0
 hypotheses=json.loads(worker['result']['stdout'])['hypotheses'];assert [h['probability'] for h in hypotheses]==[.8,1-.8,.5]
 record={'probe':name,'real_worker_dispatches':1,'actual_startup_controls':7,'all_startup_controls_passed':True,'probability_vector':[h['probability'] for h in hypotheses]}
 if 'blocking' in p:
  b=p['blocking'];assert b['actual_blocking_observed'] and b['samples'][-1][1]=='Lock' and b['samples'][-1][2]=='advisory' and b['holder'] in b['samples'][-1][3]
  record['waiter']=b['waiter'];record['holder']=b['holder']
 measurements.append(record)
manifest=R/'artifacts/postgres-lab/manifest.json';shutil.copyfile(manifest,O/'copied-postgres-manifest.json');m=json.loads(manifest.read_text());actual=v['processes'][0]['argv'][0];assert actual==str(R/'artifacts/postgres-lab/install/bin/postgres')
emit('postgres-relocation.json',{'as_found_manifest_sha256':sha(manifest),'as_found_server_binary':m.get('server_binary'),'actual_executed_binary_from_owned_lifecycle':actual,'actual_postgres_sha256':sha(Path(actual)),'kind':'Same-host copied binary, not independent build; as-found manifest retained without rewriting.','binary_hashes':before['postgres_binaries']})
emit('execution-receipt.json',{'session_id':95533,'observed_exit_code':0,'wait_tool_chunk_id':'ebb48a','attribution':'This child agent directly received write_stdin completion for session95533. This structured summary is transcribed from that tool outcome, not a separately signed raw wait transcript.','argv':[str(R/'.venv/bin/python'),'-I',str(O/'probe.py')],'cwd':str(R),'stdout':str(O/'stdout.log'),'stderr':str(O/'stderr.log'),'stderr_bytes':(O/'stderr.log').stat().st_size,'probe_source_sha256':sha(O/'probe.py'),'completed_actual_probes':measurements,'server_normal_unforced_reaped':True,'post_reap_source_unchanged':True})
(O/'report.md').write_text('''# SourceController actual concurrency conformance

Pinned commit7c999f712181b81af5b6304de85f317e48cd3068, tree6d62927c2602ee3e8b20cd32ce3a984a893ba643. Fresh before/after checks establish clean tracked source and all27 runtime files equal their exact Git blobs and selected regular installed package. Session95533 exited0, observed by this agent. Three probes ran on one fresh owned server, with one normal unforced reaped process; database lane released immediately after observed completion. No existing database or historical IPC was targeted.

1. **Retraction first:** real worker finishes, then the retraction backend acquires the evidence tenant lock. Preparation's commit backend27768 is observed in PostgreSQL waiting on advisory lock held by27767. Releasing retraction lets it commit; preparation raises EvidenceDenied and creates no forecast/admission. The exported history/pending fields are sampled before the explicit retry. That retry returns PhaseDenied and the executed probe's final assertions confirm FAILED ledger terminal state/no pending reservation, without another dispatch. The final post-retry history itself was not exported separately.
2. **Freeze first:** preparation backend27865 holds the validated evidence lock; actual retraction backend27868 is observed blocked by it. Preparation commits its joint forecast/admission/checkpoint before retraction proceeds. Historical recovery returns the exact original preparation receipt; current preparation rejects the now-retracted evidence with EvidenceDenied. The frozen forecast remains historical evidence, not a current-source endorsement.
3. **Competing callers:** while the first actual worker is paused, PostgreSQL reports its granted advisory mission lock. A separate real caller using a new ledger/controller receives MissionBusy from the actual pg_try_advisory_lock path. After the first commits, a retry returns precisely the same historical/current receipt. Exactly three ledger events, no pending reservation, and one actual dispatch/startup establish that this same-definition overlap neither doubles dispatch nor adopts a different receipt.

Instrumentation pauses the real method after worker completion or after real tenant-lock acquisition. It delegates to the real SQL, real worker and real Seatbelt controls; it does not substitute ordering results. Both lock-order probes include saved pg_stat_activity wait_event=advisory and pg_blocking_pids samples, with exact distinct backend PIDs. Controlled releases occur within the canonical1second lock timeout. All threads join; no mocked backend or mocked cognitive answer was used. The competing caller intentionally encounters an immediate try-lock denial rather than a blocking wait; no blocking claim is made for that third case.

Each of the three probes records one actual worker request/reply and seven passing macOS Seatbelt startup controls, including environment, fixtures/synthetic credentials/synthetic answer-key denial, outside-write and loopback denial. These are synthetic canaries, not protected evaluation answers. Actual worker probability vector is(0.8,0.19999999999999996,0.5). All inputs are public synthetic fixtures and the gate clock is explicitly controlled, not a claim about real forecast timing or predictive skill.

Scope limits: one Python3.12 host, one server, one run per schedule; no exhaustive interleaving, independent process crash, late transport uncertainty or prolonged contention proof. Separate unguarded occupied-forecast races and conflicting-definition concurrent callers were not executed by this probe. No model/provider calls, production deployment, mutations, certification or independent E4/E5 assurance. Same-host builder-directed advisory evidence cannot attest malicious same-UID isolation. The PostgreSQL copied manifest is retained exactly; relocation metadata records the actual owned lifecycle executable and current binary hashes. Compiler/SDK activity was not independently traced. Executables, database contents, secrets, bytecode and virtual environments are excluded from the proof copy. Historical16 IPC cleanup remains blocked with zero removals, outside this task.
''')
def pairs(items):
 d={}
 for k,x in items:assert k not in d;d[k]=x
 return d
for p in O.rglob('*.json'):json.loads(p.read_bytes(),object_pairs_hook=pairs,parse_constant=lambda x:(_ for _ in ()).throw(ValueError(x)))
i={str(p.relative_to(O)):{'sha256':sha(p),'bytes':p.stat().st_size} for p in sorted(O.rglob('*')) if p.is_file() and p.name!='inventory.json'}
emit('inventory.json',{'count':len(i),'files':i,'scope':'All regular proof-folder files except this inventory; excludes original server DB directory.'})
print(json.dumps({'files':len(i),'inventory_sha256':sha(O/'inventory.json')}))
