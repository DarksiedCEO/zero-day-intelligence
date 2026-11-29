"""Observe positive-fixture integrity and time-of-use boundaries at a pinned revision."""
import ast
import hashlib
import io
import json
import runpy
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

PIN = "4fc2a1efc217bcefc24a503cbf855dfd2bc143e0"
ROOT = Path(__file__).resolve().parents[2]


def trace_read_order(module, fixture, *, historical):
    from contextlib import ExitStack, nullcontext
    from datetime import timedelta
    from types import SimpleNamespace
    from unittest.mock import patch

    from zero_day.forecast_book import outcome_digest
    from zero_day.ledger import Event
    from zero_day.policy import Principal

    req = fixture["request"]()
    d = fixture["decision"]()
    order = []
    current_time = [fixture["NOW"]]
    checkpoint = req.checkpoint_sha256
    value = fixture["packet"]()
    admission = SimpleNamespace(
        receipt=SimpleNamespace(forecast_sha256=req.outcomes.forecast_sha256),
        admission_sha256=req.admission_sha256, forecast=object(), model_dump_json=lambda: "pair",
    )
    current = SimpleNamespace(admission=admission)
    # No physical rows or handles. Advance one tick at the simulated lock boundary.
    def state(*_):
        current_time[0] += timedelta(seconds=1)
        order.append("mission state returned")
        return ([Event(i, s.value.lower(), s, "{}", "a" * 64, checkpoint if i == 3 else "b" * 64)
                 for i, s in enumerate(value.stage_history, 1)], [])

    def score(*_):
        order.append("scoring owner called")
        return d.experiment.evaluation.score

    def check(cap, original, self):
        order.append(f"grant {cap.value} at +{(current_time[0]-fixture['NOW']).total_seconds():g}s")
        return original(self, cap)

    digest = outcome_digest(req.outcomes)
    receipt = d.experiment.evaluation
    score_receipt = receipt.score.model_copy(update={"outcomes_sha256": digest})
    receipt = receipt.model_copy(update={"outcomes_sha256": digest, "score": score_receipt})
    d = module._Decision(d.experiment.model_copy(update={"evaluation": receipt}), d.challenge, d.arbitration)
    clock = SimpleNamespace(_now=lambda: current_time[0])
    rows = [(i, "", "", "", receipt.evaluation_head_sha256) for i in range(1, 5)]
    owner = SimpleNamespace(
        _gate=clock, scope=req.preparation.manifest.refs[0].scope,
        _evidence=SimpleNamespace(_lock_tenant=lambda *_: None, _verified_rows=lambda *_: (rows, 4)),
        _read_pair=lambda *_: admission, _current_locked=lambda *_: (current, 4),
    )
    service = object.__new__(module.SourceCompletion)
    service._evaluator = SimpleNamespace(_authorize=lambda: None, _score_locked=score)
    service._preparation = SimpleNamespace(
        _admissions=owner, _state=state,
        _ledger=SimpleNamespace(exclusive=lambda *_: nullcontext(), config=SimpleNamespace(connect=lambda: nullcontext(object())), schema="fixture"),
    )
    roles=(module.Capability.OBSERVE,) if historical else module._REQUIRED
    # Every grant stays valid throughout this harmless synthetic control.
    principals={cap: Principal(principal_id="p",tenant_id="t",mission_id="m",
        capabilities=frozenset({cap}),expires_at=fixture["NOW"]+timedelta(hours=1)) for cap in roles}
    original=module._Access.check
    def tail(*_):
        order.append("terminal decision rechecked")
        return d
    with ExitStack() as stack:
        for name, fn in {
            "_definition":lambda *_:req.definition_sha256,
            "_packet_build":lambda:dict(runtime_id="r",code_sha256="a"*64,primitive_registry_sha256="c"*64),
            "_validate_checkpoint":lambda *_:None, "_read_tail":tail,
            "validate_resolution":lambda *_args,**_kw:None, "_original_snapshot":lambda *_:current,
        }.items():stack.enter_context(patch.object(module,name,fn))
        stack.enter_context(patch.object(module._Access,"check",lambda self,cap:check(cap,original,self)))
        if historical:service.historical_completion(req,principals=principals)
        else:service.complete(req,principals=principals)
    return order


def main():
    tree = subprocess.check_output(["git","rev-parse",PIN+"^{tree}"],cwd=ROOT,text=True).strip()
    assert tree=="1220b1430da0c6c593238e8958df3621ac222da2"
    blob = subprocess.check_output(["git","archive",PIN,"src/zero_day","tests/test_source_completion.py"],cwd=ROOT)
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        with tarfile.open(fileobj=io.BytesIO(blob)) as archive:
            archive.extractall(root,filter="data")
        sys.path.insert(0,str(root/"src"))
        import zero_day.source_completion as module
        from zero_day.ledger import Event, _digest
        testfile=root/"tests/test_source_completion.py"
        fixture=runpy.run_path(str(testfile))
        value=fixture["packet"]()
        value=module.SourceCompletionPacket.model_validate_json(value.model_dump_json())
        previous=value.checkpoint_sha256
        for i,(stage,wire) in enumerate(fixture["decision"]().payloads(),4):
            event=Event(i,stage.value.lower(),stage,wire,previous,"")
            previous=_digest(value.evaluation.tenant_id,value.evaluation.mission_id,value.definition_sha256,event)
        assert previous!=value.ledger_head_sha256
        bound=module.SourceCompletionPacket.model_validate(value.model_dump() | {"ledger_head_sha256":previous})
        assert module.SourceCompletionPacket.model_validate_json(bound.model_dump_json())==bound
        traces={name:trace_read_order(module,fixture,historical=(name=="historical")) for name in ["live","historical"]}
        for trace in traces.values():
            lo=trace.index("mission state returned");hi=trace.index("scoring owner called")
            assert not any(s.startswith("grant ") for s in trace[lo:hi+1])
            assert any(s.startswith("grant ") for s in trace[hi+1:])
        print(json.dumps({"commit":PIN,"tree":tree,"runtime_files":len(list((root/"src/zero_day").glob("*.py"))),
              "completion_blob_sha256":hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest(),
              "public_fixture_wire_round_trip_accepted":True,"fixture_declared_head":value.ledger_head_sha256,
              "canonical_four_event_head":previous,"corrected_positive_round_trip":True,
              "terminal_positive_read_traces":traces,"native_database_executed":False},indent=2))


if __name__=="__main__":main()
