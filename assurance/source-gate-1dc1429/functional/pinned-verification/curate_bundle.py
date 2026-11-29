from pathlib import Path
import hashlib,json,shutil,subprocess
ROOT=Path.cwd().parents[1];A=ROOT/'artifacts';OUT=ROOT/'assurance/source-gate-1dc1429';OUT.mkdir(exist_ok=False)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def emit(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2)+'\n')
def tree(src,dst):
 for p in sorted(src.rglob('*')):
  rel=p.relative_to(src)
  if p.is_symlink() or not p.is_file() or p.suffix in {'.pyc','.pyo'} or any(x in {'data','socket','install','.venv','.venv314','__pycache__','.git','subject','src','tests','tools','integration'} for x in rel.parts) or p.name=='.genesis-empty-pgpass':continue
  d=dst/rel;d.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,d)
clones=[('functional',A/'source-gate-1dc1429-execution',[('unit312',82276,0),('unit314',32932,0),('native312',25816,0),('native314',73442,0),('core-mutations',22563,1),('postgres-mutations',20393,1)],['core-mutations-1dc','postgres-mutations-1dc']),('catalog',A/'gate-mutations-6e0a210-execution',[('core-mutations',66078,1),('postgres-mutations',64884,1)],['core-mutations-6e','postgres-mutations-6e'])]
for label,clone,sessions,campaigns in clones:
 emit(clone/'artifacts/pinned-verification/parent-observed-exits.json',{'attribution':'Root directly observed wait completion; curator did not independently observe historical waits. No invented wait transcript.','argv_status':'Top-level historical argv not attested in retained curation transcript. Raw per-mutant argv/cwd preserved in report.json.','sessions':[{'name':n,'session_id':i,'parent_observed_exit_code':e} for n,i,e in sessions]})
 tree(clone/'artifacts/pinned-verification',OUT/label/'pinned-verification')
 for campaign in campaigns:tree(clone/'artifacts'/campaign,OUT/label/campaign)
 if (clone/'artifacts/postgres-integration').exists():tree(clone/'artifacts/postgres-integration',OUT/label/'postgres-integration')
 emit(OUT/label/'postgres-relocation-manifest.json',json.loads((clone/'artifacts/postgres-lab/manifest.json').read_text()))
left=clones[0][1];right=clones[1][1]
paths=[p.relative_to(left) for p in sorted((left/'src/zero_day').glob('*.py'))]+[Path(p) for p in ['pyproject.toml','uv.lock','tools/postgres_lab.py','tools/owned_sysv_shm.c']]+[Path('artifacts/postgres-lab/install/bin')/p for p in ['postgres','initdb','pg_ctl','psql']]
assert len(list((left/'src/zero_day').glob('*.py')))==24
comparison=[]
for p in paths:
 assert sha(left/p)==sha(right/p);comparison.append({'path':str(p),'sha256':sha(left/p),'identical':True})
emit(OUT/'cross-pin-byte-comparison.json',{'runtime_source_count':24,'files':comparison,'scoped_catalog_diff':subprocess.check_output(['git','diff','--name-only','1dc14293fd56bba50e5c9842862931c5e95999fc','6e0a21039a9f12306065b12a67338496878bcfe2','--','src','tools','tests','integration','pyproject.toml','uv.lock'],cwd=ROOT,text=True).splitlines(),'limit':'Whole trees also contain added assurance documentation; equality limited to listed bytes.'})
for name in ['source-gate-0301899-review','source-gate-1dc1429-review','source-gate-catalog']:tree(A/name,OUT/'reviews'/name)
old=A/'source-gate-0301899-execution/artifacts/source-gate-native-conformance'
if old.exists():tree(old,OUT/'historical-030-native-conformance')
def pairs(items):
 d={}
 for k,v in items:
  assert k not in d,k
  d[k]=v
 return d
for p in OUT.rglob('*.json'):json.loads(p.read_bytes(),object_pairs_hook=pairs,parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
(OUT/'README.md').write_text('''# Source-gate builder evidence

Functional pin1dc14293fd56bba50e5c9842862931c5e95999fc/tree9210160e9513bb8c43f05799015661cdc530fc3c; catalog pin6e0a21039a9f12306065b12a67338496878bcfe2/treebae6670962da5310b33725eb8a4d406ec8ea8ba8. Both tracked trees clean. Fresh environment, installed24 runtime file hashes, Ruff and mypy passed (functional312/314, catalog312). Installed content inventory is not a preserved wheel archive or signed provenance.

Saved functional unit887 and focused native159 passed on each Python3.12/3.14; zero failures/errors/skips. Parent-observed historical exits are explicitly attributed. Functional campaigns core23/24, PostgreSQL37/39; catalog core25/26, PostgreSQL39/41. All campaign exits1, not green. Saved baseline/classification/patch/artifact hashes validated; no campaign rerun. PostgreSQL campaign lifecycle records show normal unforced reaping.

Known nonkills remain ledger-budget INCONCLUSIVE (LedgerCorruption), queue-expiry INCONCLUSIVE (QueueConflict), evidence-cap SURVIVED. No weakened guards or relabeling.

030 advisory plus native conformance retain observed identifier truncation and duplicate database-omitting scope; inferred race was not executed. 1dc review closes those findings. Same-transaction insertion control is not a two-session race. Initial catalog builder note native NOT_RUN is historical; later6e campaign provides actual execution.

No CLI1dc was run. Active Abb4hour soak71599 excluded. Current Durable DB2, later e798 and old f8 broad failures are outside this proof; old broad failures remain held. Historical16 IPC removal BLOCKED, zero removed, approval pending. No database/IPC actions during curation.

Same-host builder evidence only: no independent assurance, E4/E5, certification, predictive skill or live provider claim. Production NOT_CERTIFIED; qualification HELD. Databases, executables, virtual environments and bytecode excluded. Native focused profile is not a full forced-stop suite. Host receipt is not an independent attestation. Filesystem finalization has no hard elapsed-time guarantee.
''')
for _,clone,_,_ in clones:assert subprocess.check_output(['git','status','--porcelain'],cwd=clone,text=True).strip()==''
inventory={str(p.relative_to(OUT)):{'sha256':sha(p),'bytes':p.stat().st_size} for p in sorted(OUT.rglob('*')) if p.is_file()}
emit(OUT/'inventory.json',{'files':inventory,'count':len(inventory),'scope':'All regular files except inventory itself.'})
print(json.dumps({'inventory_entries':len(inventory),'inventory_sha256':sha(OUT/'inventory.json')}))
