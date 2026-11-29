"""Curate completed abb2f3c records only. Never read/copy active extended outputs."""
from pathlib import Path
import datetime,hashlib,json,shutil,stat,subprocess
ROOT=Path.cwd();META=ROOT/'artifacts/pinned-verification';DEST=ROOT.parents[1]/'assurance/laboratory-abb2f3c'
COMMIT='abb2f3cac26c6991af26e67ec2447bd799ccea80';TREE='0ef82c8d9d4c6dce22908489d67941b349f915e9'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def git(*args):return subprocess.check_output(['/usr/bin/git',*args],cwd=ROOT,text=True).strip()
assert git('rev-parse','HEAD')==COMMIT and git('rev-parse','HEAD^{tree}')==TREE and git('status','--porcelain')==''
validated=read(META/'curation-validation.json');assert validated['commit']==COMMIT and validated['source_clean_after'] is True
commands=read(META/'curation-metadata-commands.json');assert len(commands)==5 and all(c['exit_code']==0 for c in commands)
supervisor=read(META/'phased-soak-supervisor.json');assert supervisor['exit_code']==0
receipts=read(META/'execution-receipts-enriched.json');assert len(receipts['records'])==7
assert {r['session'] for r in receipts['records']}=={29275,99557,17117,79622,80155,73972,28953}
assert all(r['exit_code']==(1 if r['session'] in {80155,73972} else 0) for r in receipts['records'])
assert validated['mutations']['core-mutations-abb']['killed']==21 and validated['mutations']['postgres-mutations-abb']['killed']==35
manifest=read(ROOT/'artifacts/postgres-lab/manifest.json');original=Path(manifest['relocation']['original_manifest_path'])
assert original==ROOT.parents[1]/'artifacts/postgres-lab/manifest.json'
assert manifest['relocation']['original_manifest_sha256']==sha(original)
assert manifest['server_binary']==str(ROOT/'artifacts/postgres-lab/install/bin/postgres')
assert {name:sha(ROOT/'artifacts/postgres-lab/install/bin'/name) for name in manifest['binaries_sha256']}==manifest['binaries_sha256']
DEST.mkdir(parents=True,exist_ok=True)
assert not (DEST/'inventory.json').exists(), 'completed bundle must not be overwritten'
def copy(source,relative):
 info=source.lstat();assert stat.S_ISREG(info.st_mode) and not source.is_symlink()
 target=DEST/relative;target.parent.mkdir(parents=True,exist_ok=True)
 shutil.copyfile(source,target);assert sha(source)==sha(target)

def server_files(server,relative):
 for p in sorted(server.iterdir()):
  if p.is_file() and p.suffix in {'.json','.log'}:copy(p,relative/p.name)

metadata_names={
 'execution-receipts.json','execution-receipts-enriched.json','phased-soak-supervisor.json',
 'binding-native312.log','binding-native312.xml','binding-native314.log','binding-native314.xml',
 'unit312.log','unit312.xml','unit314.log','unit314.xml','ruff.log','mypy312.log','mypy314.log',
 'core-mutations.stdout.log','core-mutations.stderr.log','postgres-mutations.stdout.log','postgres-mutations.stderr.log',
 'phased-soak.stdout.log','phased-soak.stderr.log','collect_curation_metadata.py','validate_curation_artifacts.py','curate_completed_bundle.py',
}
metadata_names|={p.name for p in META.iterdir() if p.is_file() and p.name.startswith('curation-')}
assert not any('extended' in name for name in metadata_names)
for name in sorted(metadata_names):copy(META/name,Path('raw/pinned-verification')/name)
for lane in ('core-mutations-abb','postgres-mutations-abb'):
 folder=ROOT/'artifacts'/lane
 copy(folder/'report.json',Path('raw')/lane/'report.json')
 report=read(folder/'report.json')
 for result in report['results']:
  name=result['mutation']['name']
  for phase in ('baseline','mutant'):
   for p in sorted((folder/name/phase).iterdir()):
    if p.name=='__pycache__' and p.is_dir():continue
    assert p.is_file() and p.suffix in {'.json','.log','.xml','.py'}
    copy(p,Path('raw')/lane/name/phase/p.name)
 if lane=='postgres-mutations-abb':
  server=Path(report['server_run']);assert server.is_relative_to(folder/'server')
  server_files(server,Path('raw')/lane/'server'/server.name)
folder=ROOT/'artifacts/phased-soak-smoke';summary=read(folder/'summary.json')
for name in ('summary.json','heartbeat.json','cycles.jsonl'):copy(folder/name,Path('raw/phased-soak-smoke')/name)
server=Path(summary['server_run']);assert server.is_relative_to(folder/'server')
server_files(server,Path('raw/phased-soak-smoke/server')/server.name)
native_lifecycles=[]
for server in sorted((ROOT/'artifacts/postgres-integration').iterdir()):
 if not server.is_dir() or not (server/'lifecycle.json').exists():continue
 record=read(server/'lifecycle.json');assert record['stopped'] is True and record['server_started'] is True and record['faults']==[]
 assert all(p['reaped'] is True and type(p['returncode']) is int and p['returncode']==0 and p['shutdown']['forced'] is False for p in record['processes'])
 native_lifecycles.append({'run':server.name,'processes':len(record['processes']),'lifecycle_sha256':sha(server/'lifecycle.json'),'normal_reaping':True})
 server_files(server,Path('raw/native-profile-servers')/server.name)
copy(ROOT/'artifacts/postgres-lab/manifest.json',Path('raw/postgres-lab/manifest.json'))
copy(original,Path('raw/postgres-lab/original-build-manifest.json'))
(DEST/'source-file-hashes.json').write_text(json.dumps({'commit':COMMIT,'tree':TREE,'files':validated['pinned_source_hashes']},indent=2)+'\n')
report={'code_commit':COMMIT,'code_tree':TREE,'recorded_at':datetime.datetime.now(datetime.UTC).isoformat(),'producer':'/root/week_one_mutations','bundle_kind':'BUILDER_SIDE_COMPLETED_LIMITED_PROFILES','source_clean_after':git('status','--porcelain')=='','runtime_source_count':23,'source_file_hash_count':validated['pinned_source_hash_count'],'suites':validated['suites'],'execution_receipts':'raw/pinned-verification/execution-receipts-enriched.json','receipt_attribution':'Original retained records preserved. Unit314 actual argv/environment/session/exit confirmed by parent from tool command, without a fabricated wait receipt. Smoke argv/exit/elapsed are copied from actual parent supervisor.','mutations':{lane:{k:value[k] for k in ('killed','total','nonkills','source_binding','source_unchanged')} for lane,value in validated['mutations'].items()},'completed_smoke':validated['completed_smoke'],'native_profile_server_lifecycles':native_lifecycles,'environment':{lane:{'python':read(META/f'curation-installed{lane}.stdout.log')['python'],'executable_sha256':read(META/f'curation-installed{lane}.stdout.log')['executable_sha256'],'runtime_source_count':23,'installed_distribution_inventory_sha256':read(META/f'curation-installed{lane}.stdout.log')['installed_distribution_inventory_sha256'],'declared_nonbytecode_file_count':len(read(META/f'curation-installed{lane}.stdout.log')['installed_distribution_declared_hashes'])} for lane in ('312','314')},'fresh_metadata_static_commands':commands,'mypy':{'status':'Reused saved raw success logs for both23-file profiles; no repeat.','command_attribution':'Invocation not separately retained in execution receipt; do not treat as a new observed child returncode.'},'active_extended_soak':{'session':71599,'state':'SEPARATE_ACTIVE_EXECUTION_NOT_COMPLETED_EVIDENCE','included':False},'historical_ipc_removal':{'status':'BLOCKED_PENDING_USER_APPROVAL','removed':0},'limits':['Builder-side same-host evidence, not independent E4/E5 assurance, signed attestation or certification.','844unit and101selectednative tests perinterpreter are separate limited profiles, not a complete integration/harness pass.','Full forced-stop integration remains held while historicalIPCcleanup is rejected/pending. Earlier f8 failedfullattempts remain valid historical failures, not erased by this bundle.','Core21/22 andPostgreSQL35/37 both exited1; three original nonkills remain INCONCLUSIVE, INCONCLUSIVE, SURVIVED. No relabeling as all-green.','The completed shortsmoke has2controls,48publicsyntheticcases,1APIreplay sequence; it is not the active4hoursoak or a predictive-skill/provider/cost claim.','Installed regular-wheel content hashes describe installed distribution bytes, not preserved original wheel archives or independent builds.','PostgreSQL copied same-host build; no executable, virtualenv, bytecode, SDK or database data bundled.','No suite/mutation rerun, database operation, IPC/helper action or active-soak artifact copy during curation.','Hashes are unsigned consistency checks under a trusted host, not protection from malicious same-UID replacement.']}
assert report['source_clean_after']
(DEST/'verification.json').write_text(json.dumps(report,indent=2)+'\n')
(DEST/'README.md').write_text('''# Completed limited-profile builder evidence — abb2f3c

Subject abb2f3cac26c6991af26e67ec2447bd799ccea80; tree
0ef82c8d9d4c6dce22908489d67941b349f915e9;23runtime source files.

- Saved unit profiles:844 cases per Python, zero failures/errors/skips.
- Selected native profiles:101 cases per Python, zero failures/errors/skips.
- Core mutations21/22 and PostgreSQL35/37, both exit1. The ledger-budget and
  queue-expiry mutants remain INCONCLUSIVE; evidence event-cap remains SURVIVED.
  These non-green results are retained, not relabeled.
- The completed phased shortsmoke has2 controls/48publicsynthetic resolved cases
  and1 exact API replay sequence. Its actual parent supervisor observed exit0
  through publication in22.239046958 seconds. Both exported score sets recompute
  exactly through canonical score_frozen. Publication/lifecycle hashes agree;
  normal unforced owned-server closure is recorded.

The separately active4hour phased soak (session71599) is EXCLUDED. Its progress
and growing artifacts are not presented as completed evidence. The complete
integration suite with forced-stop harness tests was not rerun: historical IPC
cleanup is BLOCKED pending user approval, with zero historical segments removed.
Earlier failed f8 full-suite attempts remain separate historical failures.

Original execution receipts are preserved. The added unit314 completion is
parent-attributed to session99557/exit0, with actual argv/environment confirmed;
no fabricated original wait transcript is claimed. Smoke command/elapsed/exit
come directly from its retained supervisor. See the enriched receipt.

Fresh environment metadata and installed wheel-content hashes cover both Python
versions; all23 installed runtime source files match. Fresh Ruff exited0.
Both saved strict mypy logs report23 source files with no issues; they were
reused rather than rerun, and no new mypy child observation is invented.
All82 source/configuration hashes match the pinned Git blobs.

Raw completed logs, phase JUnit/classification evidence, typed frozen/outcome/
packet exports, selected server records and original/relocated build manifests
are preserved. No database data, binaries, SDK, venv, bytecode or active-run logs
are included. This is unsigned same-host builder evidence, not independent
assurance, certification, licensed data, provider execution or predictive skill.
''')
# Strictly inspect all curated JSON/JSONL, including phase exception sidecars.
def closed(raw):
 def pairs(items):
  value={}
  for k,v in items:
   if k in value:raise ValueError('duplicate JSON key')
   value[k]=v
  return value
 def nonfinite(_):raise ValueError('nonfinite')
 return json.loads(raw,object_pairs_hook=pairs,parse_constant=nonfinite)
json_count=0
for p in DEST.rglob('*'):
 if not p.is_file():continue
 if p.suffix=='.json':closed(p.read_bytes());json_count+=1
 elif p.suffix=='.jsonl':
  for line in p.read_bytes().splitlines():closed(line)
files=sorted(p for p in DEST.rglob('*') if p.is_file())
inventory={str(p.relative_to(DEST)):sha(p) for p in files}
(DEST/'inventory.json').write_text(json.dumps(inventory,indent=2)+'\n')
print(json.dumps({'bundle':str(DEST),'inventoried_files':len(inventory),'total_files_including_inventory':len(inventory)+1,'inventory_sha256':sha(DEST/'inventory.json'),'total_bytes':sum(p.stat().st_size for p in DEST.rglob('*') if p.is_file()),'json_parsed':json_count,'active_run_artifacts_included':False}))
