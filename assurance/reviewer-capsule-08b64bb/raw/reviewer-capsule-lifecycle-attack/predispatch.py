"""Bookkeeping test. Ordinary I/O error on the task's mandatory predispatch snapshot."""
from pathlib import Path
from unittest.mock import MagicMock,patch
import json,sys
base=Path(__file__).resolve().parent; root=base.parents[1]
sys.path.insert(0,str(root/'tools'))
import reviewer_capsule as subject
import reviewer_transport as transport
from zero_day.isolation import IsolationCheck,IsolationReport,SandboxResult,SandboxRunner
r=root/'assurance/reviewer-reference-7085b69'
def binding(repo,fixture):
    return transport.bind_inputs(fixture,definition=(r/'definition.md').read_bytes(),finder_contract=(r/'finder-contract.md').read_bytes(),guardrails=(r/'guardrails.md').read_bytes())
def startup(self,canaries):
    names=['authorized-execution','deny-parent-process-environment','deny-outside-write','deny-loopback-network',*(f'deny-read:{p}' for p in canaries),'deny-read:/synthetic-reference/synthetic-credentials','deny-read:/synthetic-reference/synthetic-answer-key']
    return IsolationReport('macos-seatbelt',tuple(IsolationCheck(n,True,'synthetic accounting fixture') for n in names))
out=base/'predispatch-attempt'
owner=subject._snapshot_inputs; snapshots=[]; calls=[]
def snapshot(p,e):
    snapshots.append(len(snapshots)+1)
    if len(snapshots)==4:
        raise OSError('simulated transient predispatch input-read I/O error')
    return owner(p,e)
def scope(self,argv,**kwargs):
    calls.append(Path(argv[3]).name)
    if calls!=['scope-probe.py']:raise AssertionError('test fixture cannot dispatch a task')
    checks={n:True for n in subject.SCOPE_NAMES}
    public=(out/'inputs/public-input.txt').read_bytes()
    return SandboxResult(0, subject.canonical({'checks':checks,'input_sha256':subject.digest(public)})+'\n','')
sock=MagicMock();sock.__enter__.return_value.getsockname.return_value=('127.0.0.1',12345)
with patch.object(subject,'load_reference',binding), patch.object(SandboxRunner,'self_test',startup),patch.object(SandboxRunner,'run',scope),patch.object(subject,'_snapshot_inputs',snapshot),patch.object(subject.socket,'socket',return_value=sock):
    try:subject.run_capsule(root,'public-a',out)
    except OSError as exc:
        fail=json.loads((out/'failure.json').read_bytes())
        assert str(exc).startswith('simulated transient') and calls==['scope-probe.py'] and fail['failed_stage']=='task'
        obs={'fixture':'synthetic runner/listener bookkeeping only','received_runner_calls':calls,'actual_task_calls':calls.count('reader.py'),'recorded_task_run_calls':fail['task_run_calls'],'record_has_task_command':'task_command' in fail,'receipt_exists':(out/'receipt.json').exists()}
        print(obs);(base/'predispatch-observation.json').write_text(json.dumps(obs,indent=2)+'\n')
    else:raise AssertionError('task fault did not stop the attempt')
