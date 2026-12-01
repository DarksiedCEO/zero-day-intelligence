"""Single failed startup control in a complete synthetic eight-check return."""
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch
import json,sys
base=Path(__file__).resolve().parent
root=base.parents[1]
sys.path.insert(0,str(root/'tools'))
import reviewer_capsule as subject
import reviewer_transport as transport
from zero_day.isolation import IsolationCheck, IsolationReport,SandboxRunner,SandboxViolation
r=root/'assurance/reviewer-reference-7085b69'
def bind(repo,fixture):
    return transport.bind_inputs(fixture,definition=(r/'definition.md').read_bytes(),
        finder_contract=(r/'finder-contract.md').read_bytes(),guardrails=(r/'guardrails.md').read_bytes())
def startup(runner,canaries):
    names=['authorized-execution','deny-parent-process-environment','deny-outside-write','deny-loopback-network',
           *(f'deny-read:{x}' for x in canaries),'deny-read:/synthetic-reference/synthetic-credentials','deny-read:/synthetic-reference/synthetic-answer-key']
    good=IsolationReport('macos-seatbelt',tuple(IsolationCheck(n,True,'') for n in names))
    assert len(subject._startup(good,canaries)['checks'])==8
    actual=IsolationReport('macos-seatbelt',tuple(IsolationCheck(n,n!='authorized-execution','synthetic positive canary exit 1' if n=='authorized-execution' else '') for n in names))
    (base/'complete-returned-checks.json').write_text(json.dumps(asdict(actual),indent=2)+'\n')
    return actual
out=base/'eight-checks'
with patch.object(subject,'load_reference',bind),patch.object(SandboxRunner,'self_test',startup),patch.object(SandboxRunner,'run',side_effect=AssertionError('unexpected dispatch')) as runner:
    try:
        subject.run_capsule(root,'public-a',out)
    except SandboxViolation:
        fail=json.loads((out/'failure.json').read_bytes())
        obs=dict(stage=fail['failed_stage'],message=fail['error'],actual_runner_calls=runner.call_count,received_checks=8,received_passes=7,receipt_exists=(out/'receipt.json').exists(),
                 failure_records_check_name='authorized-execution' in json.dumps(fail),failure_records_diagnostic='synthetic positive canary exit 1' in json.dumps(fail))
        assert not obs['receipt_exists'] and obs['actual_runner_calls']==0
        (base/'eight-check-observation.json').write_text(json.dumps(obs,indent=2)+'\n')
        print(obs)
    else: raise AssertionError('negative report unexpectedly accepted')
