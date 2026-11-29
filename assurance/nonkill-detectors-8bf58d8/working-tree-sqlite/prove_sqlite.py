"""Only SQLite baseline/seeded omission; PostgreSQL changes are unexecuted source review."""
from pathlib import Path
import dataclasses,hashlib,importlib.util,json,subprocess,sys
R=Path.cwd();O=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('unchanged_mutation_checker',R/'tools/mutation_check.py');c=importlib.util.module_from_spec(spec);sys.modules[spec.name]=c;spec.loader.exec_module(c)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):return subprocess.check_output(['/usr/bin/git',*a],cwd=R,text=True).strip()
mutation=next(m for m in c.MUTATIONS if m.name=='ledger-budget-ignored')
source_before=sha(R/'src/zero_day/ledger.py');test_before=sha(R/'tests/test_ledger.py');records=[]
for lane in ['.venv','.venv314']:
 location=O/lane.lstrip('.');snapshot=location/'subject';c.copy_snapshot(R,snapshot)
 baseline=c.run_tests(R/lane/'bin/python',snapshot,mutation.test,location/'baseline',30)
 assert baseline['classification']=='SURVIVED' and baseline['returncode']==0,baseline
 target=snapshot/'src/zero_day/ledger.py';c.apply_patch(target,mutation.old,mutation.new);compile(target.read_text(),str(target),'exec')
 mutant=c.run_tests(R/lane/'bin/python',snapshot,mutation.test,location/'mutant',30)
 classes=json.loads((location/'mutant/junit.classes.json').read_text())
 assert mutant['classification']=='KILLED' and mutant['returncode']==1 and classes==['pytest.fail'],mutant
 stdout=(location/'mutant/stdout.log').read_text();assert 'exhausted mission attempted an event INSERT before denial' in stdout
 records.append({'lane':lane,'source_before_sha256':source_before,'mutated_source_sha256':sha(target),'detector_sha256':sha(snapshot/'tests/test_ledger.py'),'baseline':baseline,'mutant':mutant,'actual_failure_classes':classes})
assert sha(R/'src/zero_day/ledger.py')==source_before and sha(R/'tests/test_ledger.py')==test_before
paths=['tests/test_ledger.py','integration/postgres/test_queue.py','integration/postgres/test_evidence.py']
for name in paths:
 p=R/name;compile(p.read_text(),str(p),'exec')
value={'scope':'FOCUSED_WORKING_TREE_DETECTOR_PROOF_NOT_FRESH_PINNED_FULL_CAMPAIGN','head_observed':git('rev-parse','HEAD'),'tree_observed':git('rev-parse','HEAD^{tree}'),'mutation':dataclasses.asdict(mutation),'source_and_detector_stable':True,'results':records,'modified_test_hashes':{p:sha(R/p) for p in paths},'postgres_queue_and_evidence_execution':'UNEXECUTED; syntax compiled and source-reviewed only; no DB, native fixture or campaign launched.','historical_fa3_classifications':'UNCHANGED: ledger INCONCLUSIVE, queue INCONCLUSIVE, evidence SURVIVED.','runtime_classifier_catalog_edits':False}
(O/'verification.json').write_text(json.dumps(value,indent=2)+'\n');print(json.dumps({'sqlite_baselines':2,'sqlite_mutants':2,'mutant_classes':'pytest.fail','postgres':'UNEXECUTED'}))
