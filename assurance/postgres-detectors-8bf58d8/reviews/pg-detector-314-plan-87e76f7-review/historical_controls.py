"""Read completed historical JUnits through only the prepared stdlib decision functions."""
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

root = Path.cwd()
folder = root / 'artifacts/pg-detector-314-plan'
runner_path = folder / 'run.py'
assert hashlib.sha256(runner_path.read_bytes()).hexdigest() == '87e76f70a5d2f7116855fe873fb4834af95ff90f25ca472ea05ab4605e1db46b'
spec = importlib.util.spec_from_file_location('prepared_stdlib_decisions', runner_path)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)
historical = root / 'assurance/source-cli-91fd9fa/raw/mutations-fa3ea84/postgres'
results = {}
for mutation in json.loads((folder/'plan.json').read_bytes())['mutations']:
    directory = historical/mutation['name']
    baseline = runner.validate_phase(mutation,directory/'baseline/junit.xml',
                                     {'classification':'SURVIVED','returncode':0},baseline=True)
    # Feed the historical nonkill evidence an intentionally incorrect raw KILLED
    # label. Its failure class/count still must prevent a calibrated acceptance.
    record = {'state':'INCONCLUSIVE','mutant':{'classification':'KILLED','returncode':1}}
    try:
        runner.accept_mutant(record,mutation,directory/'mutant/junit.xml')
    except ValueError:
        assert record['state']=='INCONCLUSIVE' and record['canonical_classification']=='KILLED'
    else:
        raise AssertionError('historical nonkill incorrectly accepted')
    results[mutation['name']] = {'historical_baseline_metadata_accepted':baseline,
                                 'deliberately_mislabeled_historical_mutant_state':record['state']}
assert not any(x in sys.modules for x in ('psycopg','postgres_lab','postgres_mutation_check','mutation_check','zero_day'))
print(json.dumps(results,indent=2,sort_keys=True))
