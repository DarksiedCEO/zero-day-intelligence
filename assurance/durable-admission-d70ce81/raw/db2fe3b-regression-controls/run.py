from pathlib import Path
from datetime import UTC, datetime
import hashlib, importlib.util, json, subprocess, sys
import pytest
from _pytest.outcomes import Failed
root=Path.cwd();out=root/'artifacts/review-controls'
sys.path.insert(0,str(root/'tools'))
from postgres_lab import owned_postgres
spec=importlib.util.spec_from_file_location('durable_review_detectors',out/'detectors.py')
tests=importlib.util.module_from_spec(spec);spec.loader.exec_module(tests)
report={'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'source_tree':subprocess.check_output(['git','rev-parse','HEAD^{tree}'],text=True).strip(),'detector_sha256':hashlib.sha256((out/'detectors.py').read_bytes()).hexdigest(),'started_at':datetime.now(UTC).isoformat(),'records':[],'qualification':'UNQUALIFIED_LABORATORY','certification':'HELD'}
with owned_postgres(root/'artifacts/postgres-lab/install/bin',artifact_root=out/'server') as config:
 report['owned_run']=str(config.owned_root)
 for fault in ['guard_columns','extra_unique_index','extra_plain_index']:
  lab=tests.lab.__wrapped__(config)
  try:
   tests.test_reopen_checks_guard_coverage_and_exact_primary_index(lab,fault)
  except Failed as exc:
   if 'DID NOT RAISE' not in str(exc):raise
   report['records'].append({'case':fault,'state':'EXPECTED_RED','actual_exception':'_pytest.outcomes.Failed','detail':str(exc)})
  else:
   raise RuntimeError('old source unexpectedly passed a new rejection control')
 lab=tests.lab.__wrapped__(config)
 with pytest.MonkeyPatch.context() as patch:
  tests.test_canonical_reopen_accepts_multiple_missions_for_one_tenant(lab,patch)
 report['records'].append({'case':'canonical_two_missions','state':'PASSED'})
report.update(state='COMPLETED',finished_at=datetime.now(UTC).isoformat())
(out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'state':report['state'],'negative_controls_red':3,'positive_controls_passed':1}))
