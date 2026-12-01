"""Observe failure-record fields with synthetic negative startup and clock I/O fixtures."""
from pathlib import Path
from unittest.mock import patch
import sys, json, hashlib
here = Path(__file__).resolve().parent
root = here.parents[1]
sys.path.insert(0, str(root/'tools'))
import reviewer_capsule as capsule
import reviewer_transport as transport
from zero_day.isolation import IsolationCheck, IsolationReport, SandboxRunner
refs = root/'assurance/reviewer-reference-7085b69'
def public_binding(repo, fixture):
    return transport.bind_inputs(fixture,definition=(refs/'definition.md').read_bytes(),
        finder_contract=(refs/'finder-contract.md').read_bytes(),guardrails=(refs/'guardrails.md').read_bytes())
def dump(name,v):
    (here/name).write_text(json.dumps(v, indent=2,sort_keys=True)+'\n')
def inactive(*args,**kwargs):
    raise AssertionError('unexpected dispatch')
def fail_startup(self,paths):
    checks=[IsolationCheck('authorized-execution',False,'synthetic startup diagnostic: positive canary exited 1')]
    dump('returned-startup.json',{'backend':'macos-seatbelt','checks':[c.__dict__ for c in checks]})
    return IsolationReport('macos-seatbelt',tuple(checks))
profiles=[('startup',patch.object(SandboxRunner,'self_test',fail_startup)),
          ('clock',patch.object(capsule,'_utc',side_effect=OSError('synthetic clock read failed')))]
out={}
for name, profile in profiles:
    target=here/name
    with patch.object(capsule,'load_reference',public_binding), patch.object(SandboxRunner,'run',inactive), profile:
        try:
            capsule.run_capsule(root,'public-a',target)
        except Exception as exc:
            failure = json.loads((target/'failure.json').read_bytes()) if (target/'failure.json').exists() else {}
            out[name]=dict(raised=type(exc).__name__,message=str(exc),top_level_entries=sorted(x.name for x in target.iterdir()),
                receipt_exists=(target/'receipt.json').exists(),reservation_exists=(target/'reservation.json').exists(),
                failure_exists=(target/'failure.json').exists(),failure_has_returned_startup='startup' in failure,
                failure_has_control_detail='synthetic startup diagnostic:' in json.dumps(failure))
        else:
            raise AssertionError('negative control unexpectedly returned')
assert out['startup']['failure_exists'] and not out['startup']['receipt_exists']
assert not out['clock']['receipt_exists']
dump('observations.json',out)
print(json.dumps(out,sort_keys=True))
