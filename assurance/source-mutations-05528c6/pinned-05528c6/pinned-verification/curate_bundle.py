from pathlib import Path
import hashlib,json,shutil
R=Path.cwd();M=R.parents[1];O=M/'assurance/source-mutations-05528c6';O.mkdir(exist_ok=False)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def emit(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2)+'\n')
def copy_tree(src,dst,extra_exclusions=()):
 for p in sorted(src.rglob('*')):
  rel=p.relative_to(src)
  if (not p.is_file() or p.is_symlink() or p.suffix in {'.pyc','.pyo'} or p.name=='.genesis-empty-pgpass'
      or any(n in {'data','socket','__pycache__','.pytest_cache','.venv','.venv314','install',*extra_exclusions} for n in rel.parts)):continue
  d=dst/rel;d.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,d)
emit(R/'artifacts/pinned-verification/parent-observed-exits.json',{'attribution':'Root parent directly observed historical childwait completions. Curator inspected saved artifacts, did not independently observe those waits.','sessions':[{'name':'core-mutations','session_id':42538,'parent_observed_exit_code':1},{'name':'postgres-mutations','session_id':66307,'parent_observed_exit_code':1}],'argv_status':'Top-level historical argv not attested in retained curation transcript. Exact per-phase child argv/cwd retained in report.json.'})
for name in ['core-mutations','postgres-mutations','pinned-verification']:copy_tree(R/'artifacts'/name,O/'pinned-05528c6'/name)
manifest=R/'artifacts/postgres-lab/manifest.json';shutil.copyfile(manifest,O/'copied-postgres-manifest.json');raw=json.loads(manifest.read_text());pg=json.loads((R/'artifacts/postgres-mutations/report.json').read_text());life=pg['lifecycle'];actual=life['processes'][0]['argv'][0]
assert Path(actual)==R/'artifacts/postgres-lab/install/bin/postgres'
emit(O/'postgres-relocation.json',{'copied_manifest_sha256':sha(manifest),'copied_manifest_server_binary':raw.get('server_binary'),'actual_executed_server_binary_from_lifecycle':actual,'actual_binary_hashes':{n:sha(R/'artifacts/postgres-lab/install/bin'/n) for n in ['postgres','initdb','pg_ctl','psql']},'kind':'Same-host verified binary copy, not an independent build. Original copied manifest path is retained unchanged; this separately records actual relocation.'})
original=M/'artifacts/postgres-lab/manifest.json';assert sha(original)==raw['relocation']['original_manifest_sha256'];shutil.copyfile(original,O/'original-postgres-build-manifest.json')
cal=M/'artifacts/intrinsic-core-mutation-calibration';copy_tree(cal,O/'working-tree-calibration',('subject',))
v=json.loads((O/'working-tree-calibration/verification.json').read_text());assert len(v['results'])==8 and v['catalog_total']==32
for row in v['results']:
 assert row['baseline']['returncode']==0 and row['baseline']['classification']=='SURVIVED'
 assert row['mutant']['returncode']==1 and row['mutant']['classification']=='KILLED'
 assert set(row['actual_mutant_failure_classes'])=={'pytest.fail'}
metadata=json.loads((R/'artifacts/pinned-verification/curation-environment-installed.json').read_text());assert metadata['runtime_count']==27
(O/'README.md').write_text('''# Pinned source mutation evidence

Subject05528c6829d87ed9ba845697f3ecfe08ab6c78c7, tree7fcb8f8125242783c36cf66ac8aaf2ab4833ffd5. Core31/32 and PostgreSQL42/44; both actual campaigns returned1, observed by the parent in sessions42538 and66307. They are not green. Saved reports are PINNED_CLEAN/source_unchanged; source Git blobs, individual patches, detector hashes, all baseline/mutant phase hashes and actual failure classifications were checked without rerunning either campaign. Baselines pass; killed mutations fail only through the canonical accepted assertion/pytest.fail classes. One PostgreSQL server was normally reaped0 without force, with raw lifecycle retained.

The original three nonkills remain ledger-budget-ignored INCONCLUSIVE, queue-expiry-automatic-redelivery INCONCLUSIVE, evidence-append-event-cap-ignored SURVIVED. No relabeling or guard weakening. No aggregate all-catalog PASS or complete-assurance claim.

Fresh selected regular installed package matches all27 runtime source/Git bytes. The27 runtime modules plus pyproject.toml/uv.lock are byte-identical to78004b791d0eb2da847b0a71e8e209cbea81d36b. Scoped src/tools/tests/integration diff consists only of tools/mutation_check.py and tests/test_mutation_runner.py: four appended core controls and their detector test. Other whole-tree differences include added proof/documentation commits, outside this scoped equality claim. The original28 core entries remain unchanged. Source remains clean. The wheel-content inventory is not a preserved wheel archive or signed provenance.

Working-tree calibration is included separately and retains its original truth:8 clean baselines and8 actual mutants over four additions/two Python lanes, plus19 runner tests per lane. Observed HEAD was78004; frozen source_controller.py and source_evaluation.py differed from that HEAD because of concurrently authorized then-uncommitted completion work. They were stable during calibration, and exact frozen module/test hashes and source snapshots are retained. That calibration is explicitly WORKING_TREE_SNAPSHOT evidence, not retroactively pinned to05528c6. This packet's full campaigns are separately bound to05528c6 and do not borrow that working-tree pin claim.

No test, campaign, database, IPC, native helper, provider or installed hotpatch was executed during curation. Active old four-hour soak excluded; no completion inference. No source edits or commits. Historical16 IPC removal remains blocked, zero removed, approval pending. Production NOT_CERTIFIED; qualification HELD. This same-host builder evidence is not independent E4/E5 assurance or predictive skill. DB contents, executables, virtual environments and bytecode are excluded. PostgreSQL as-found copied manifest is retained exactly; separate relocation metadata identifies the actual lifecycle executable and hashes.
''')
def pairs(items):
 d={}
 for k,v in items:assert k not in d;d[k]=v
 return d
for p in O.rglob('*.json'):json.loads(p.read_bytes(),object_pairs_hook=pairs,parse_constant=lambda x:(_ for _ in ()).throw(ValueError(x)))
i={str(p.relative_to(O)):{'sha256':sha(p),'bytes':p.stat().st_size} for p in sorted(O.rglob('*')) if p.is_file()}
emit(O/'inventory.json',{'count':len(i),'files':i,'scope':'All regular bundle files except inventory itself.'})
print(json.dumps({'files':len(i),'inventory_sha256':sha(O/'inventory.json')}))
