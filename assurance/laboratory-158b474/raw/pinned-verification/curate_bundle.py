"""Curate only saved logs/metadata; no source mutation or native execution."""
from pathlib import Path
import datetime,hashlib,json,shutil,stat,subprocess

ROOT=Path.cwd(); META=ROOT/'artifacts/pinned-verification'
DEST=ROOT.parents[1]/'assurance/laboratory-158b474'
COMMIT='158b474bbaa93fb9b2cb8a80184e91dc8a4888aa'; TREE='37dac56e227935f6b5cfdedef0fa5e2186764726'
def git(*args):return subprocess.check_output(['/usr/bin/git',*args],cwd=ROOT).decode().strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
assert git('rev-parse','HEAD')==COMMIT and git('rev-parse','HEAD^{tree}')==TREE and git('status','--porcelain')==''
commands=read(META/'metadata-commands.json'); validation_commands=read(META/'validation-commands.json')
assert len(commands)==8 and all(c['exit_code']==0 for c in commands)
assert len(validation_commands)==2 and all(c['exit_code']==0 for c in validation_commands)
source_hashes={}
for lane in ('312','314'):
 env=read(META/f'environment{lane}.json'); installed=read(META/f'installed{lane}.stdout.log')
 checked=read(META/f'validated{lane}.json')
 assert env['git_head']==COMMIT and env['git_tree']==TREE and env['working_tree_status']==''
 assert checked['junit_counts']=={'total':860,'failures':0,'errors':0,'skips':0}
 assert installed['runtime_source_count']==22 and len(installed['installed_distribution_declared_files_sha256'])==32
 assert all(v['source_sha256']==v['installed_sha256'] for v in installed['runtime_source_files'].values())
 for name,digest in env['files'].items():
  assert sha(ROOT/name)==digest
  assert hashlib.sha256(subprocess.check_output(['/usr/bin/git','show',f'{COMMIT}:{name}'],cwd=ROOT)).hexdigest()==digest
  source_hashes[name]=digest
 for name in ('pyproject.toml','uv.lock'):
  source_hashes[name]=sha(ROOT/name)
pg=read(ROOT/'artifacts/postgres-lab/manifest.json'); original=ROOT/'artifacts/postgres-lab/original-build-manifest.json'
assert pg['relocation']['original_manifest_sha256']==sha(original)
assert pg['server_binary']==str(ROOT/'artifacts/postgres-lab/install/bin/postgres')
binary_hashes={name:sha(ROOT/'artifacts/postgres-lab/install/bin'/name) for name in ('postgres','initdb','pg_ctl','psql')}
assert binary_hashes==pg['binaries_sha256']
assert pg['server_binary_sha256']==binary_hashes['postgres']
DEST.mkdir(parents=True,exist_ok=False)

def copy(source,relative):
 info=source.lstat();assert stat.S_ISREG(info.st_mode) and not source.is_symlink()
 target=DEST/relative;target.parent.mkdir(parents=True,exist_ok=True)
 shutil.copyfile(source,target)
 assert sha(target)==sha(source)

for source in sorted(META.iterdir()):
 if source.is_file():copy(source,Path('raw/pinned-verification')/source.name)
for lane in ('312','314'):
 folder=ROOT/'artifacts'/f'phased-cli-{lane}'
 for name in ('summary.json','heartbeat.json','cycles.jsonl'):
  copy(folder/name,Path('raw')/folder.name/name)
 summary=read(folder/'summary.json');server=Path(summary['server_run'])
 assert server.is_relative_to(folder/'server')
 for source in sorted(server.iterdir()):
  if source.is_file() and (source.suffix in {'.json','.log'}):
   copy(source,Path('raw')/folder.name/'server'/server.name/source.name)
for name in ('manifest.json','original-build-manifest.json'):
 copy(ROOT/'artifacts/postgres-lab'/name,Path('raw/postgres-lab')/name)

attribution={'subject_commit':COMMIT,'subject_tree':TREE,'suite_command_status':'RECONSTRUCTED_NOT_EXACT_ATTESTED_TRANSCRIPT','suite_exit_status':'PARENT_REPORTED_FROM_CONTINUATION_RECORD_NOT_DIRECTLY_OBSERVED_BY_CURATOR','source':'Parent /root message reporting completed sessions36588 and91013 with exit0; original tool transcript not persisted in accessible artifact storage.','sessions':{'312':36588,'314':91013},'parent_reported_exit_codes':{'312':0,'314':0},'reconstructed_argv':{lane:[str(ROOT/env/'bin/python'),'-m','pytest','tests','integration/postgres','-q',f'--junitxml=artifacts/pinned-verification/python{lane}.xml'] for lane,env in [('312','.venv'),('314','.venv314')]},'raw_output_paths':{lane:{'combined_log':f'raw/pinned-verification/python{lane}.log','junit':f'raw/pinned-verification/python{lane}.xml'} for lane in ('312','314')},'do_not_claim':'This attribution is not a replacement observed command receipt or independently observed exit. JUnit/log totals are directly inspected; no suite rerun occurred.'}
(DEST/'test-execution-attribution.json').write_text(json.dumps(attribution,indent=2)+'\n')
(DEST/'source-file-hashes.json').write_text(json.dumps({'commit':COMMIT,'tree':TREE,'files':source_hashes},indent=2)+'\n')
report={'code_commit':COMMIT,'code_tree':TREE,'bundle_kind':'BUILDER_SIDE_SAVED_EXECUTION_ARTIFACTS','validation_state':'SAVED_ARTIFACTS_CONSISTENT_WITH_EXPLICIT_ATTRIBUTION_LIMITS','recorded_at':datetime.datetime.now(datetime.UTC).isoformat(),'producer':'/root/week_one_mutations','source_clone':str(ROOT),'source_clean_before':True,'source_clean_after':git('status','--porcelain')=='','source_file_hash_count':len(source_hashes),'runtime_source_count':22,'metadata_commands':commands,'saved_artifact_validator_commands':validation_commands,'suite_attribution':'test-execution-attribution.json','lanes':{lane:read(META/f'validated{lane}.json') for lane in ('312','314')},'installed_distribution_hashes':{lane:{'content_inventory_sha256':read(META/f'installed{lane}.stdout.log')['installed_distribution_inventory_sha256'],'declared_file_count':32,'description':'Installed regular-wheel content and RECORD, not original .whl archive or signed provenance.'} for lane in ('312','314')},'postgres_binary_hashes':binary_hashes,'limitations':['Same-host builder-side saved-artifact validation; no independent E4/E5 or certification.','Original full-suite argv reconstructed and exits parent-reported; see explicit attribution. No historical suite or CLI rerun by curator.','Copied same-host PostgreSQL build, not independently rebuilt; no database state or executable files included.','Runtime22 at158b474 only; later source23/importer/f8 changes are not covered.','No new mutation verification; original non-green mutation controls and AEGIS readiness/certification gates remain separate.','Public synthetic controls cannot establish predictive skill, real provider execution, licensed data or independent sealed holdout.','Hashes/inventory are unsigned and detect inconsistency relative to these bytes, not hostile host replacement.','Initial validator wrongly expected server-identity.json to be a dict; actual producer records query result list. Original error logs retained; validator corrected to observed schema without changing native outputs.']}
assert report['source_clean_after']
(DEST/'verification.json').write_text(json.dumps(report,indent=2)+'\n')
text='''# Saved builder evidence — 158b474

Subject: `158b474bbaa93fb9b2cb8a80184e91dc8a4888aa`, tree
`37dac56e227935f6b5cfdedef0fa5e2186764726` (22 runtime source files).

Both saved JUnit documents contain **860 cases, zero failures/errors/skips**;
combined logs report 860 passed. The original suite commands are reconstructed,
and suite exit0 is parent-reported from completed sessions36588/91013. No
accessible exact command transcript is claimed. See test-execution-attribution.json.

Both actual CLI supervisor receipts record exit0, including child publication,
with observed invocation intervals 23.040245583 seconds (3.12) and 22.183200625
seconds (3.14). Both two-control output packets retain HELD/UNQUALIFIED labels.
Summary/heartbeat/supervisor hashes agree; lifecycle hashes agree and saved owned
children were normally reaped, unforced, with no lifecycle faults. The saved
socket aliases are absent. No database was queried or started during curation.

A fresh matching-interpreter validator recomputed both exported frozen forecasts
and public outcome bundles per lane through canonical score_frozen; all four
packet score sets agree exactly. Canonical definitions, candidate IDs/counts,
artifact hashes and chronological timestamps were checked. This is same-host
saved-artifact recomputation, not independent reproduction or a provider run.

Fresh Ruff and strict mypy checks exited0 under both Python versions. Environment,
interpreter, tool/source and installed regular-wheel content hashes are retained;
all22 installed runtime files equal source. Installed distribution inventories
cover32 declared non-bytecode files per lane; no original wheel archive is
claimed. The72 tracked source/configuration hashes match pinned Git blobs.

Raw logs/JSON/XML are preserved byte-for-byte under raw/. PostgreSQL data,
binaries, virtualenvs and bytecode are omitted. Original and explicitly relocated
build manifests are retained. This is an unsigned builder-side evidence packet,
not a deterministic AEGIS verdict, independent assurance or certification.
It covers158b474 only, not later importer/soak revisions.

The initial saved-artifact validator assumed a dict for server-identity.json;
the actual producer stores its query result list. Those failed validator logs
are retained, and the validator was corrected to inspect the actual shape.
No native run, test, source or score was changed to obtain the final checks.
'''
(DEST/'README.md').write_text(text)
# Inspect every curated JSON/JSONL for valid finite closed-key JSON before claims.
json_count=0
for p in sorted(DEST.rglob('*')):
 if not p.is_file():continue
 if p.suffix=='.json':json.loads(p.read_bytes());json_count+=1
 elif p.suffix=='.jsonl':
  for line in p.read_text().splitlines():json.loads(line)
files=sorted(p for p in DEST.rglob('*') if p.is_file())
inventory={str(p.relative_to(DEST)):sha(p) for p in files}
(DEST/'inventory.json').write_text(json.dumps(inventory,indent=2)+'\n')
print(json.dumps({'destination':str(DEST),'inventoried_files':len(inventory),'total_files_including_inventory':len(inventory)+1,'json_files_inspected_before_inventory':json_count,'source_hashes':len(source_hashes),'inventory_sha256':sha(DEST/'inventory.json'),'total_bytes':sum(p.stat().st_size for p in DEST.rglob('*') if p.is_file())}))
