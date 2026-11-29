"""Closure checks on a pinned temporary Git extraction using synthetic inputs."""
import io
import json
import os
import runpy
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

PIN = "df8faaf3ff384329e3fe47c9719cc537accb095d"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def check(prep, probability, resolution_clock):
    from pydantic import ValidationError
    from zero_day.contracts import Hypothesis
    from zero_day.durable_source_gate import DurableAdmission, CurrentAdmission, _encode
    from zero_day.forecast_book import OutcomeBundle, ResolvedOutcome, forecast_digest, outcome_digest, score_frozen
    from zero_day.ledger import ORDER, ZERO, Event, Stage, _digest, canonical
    from zero_day.phased_controller import _SavedSynthesis, _packet_build, _candidate_results
    from zero_day.primitives import adversary, arbitrate
    from zero_day.source_completion import _Decision, _Experimented, _read_tail, SourceCompletionPacket
    from zero_day.source_controller import _prefix_payloads, _definition, _Checkpoint, _validate_checkpoint, _forecast
    from zero_day.source_evaluation import SourceEvaluator
    from zero_day.source_gate import GuardedForecastReceipt

    tenant, mission = prep.mission.tenant_id, prep.mission.mission_id
    when = prep.mission.cutoff
    saved = _SavedSynthesis(hypotheses=(Hypothesis(hypothesis_id="h", observation_ids=("o",),
        statement="Synthetic binary event", probability=probability),), forecast_at=when)
    frozen = _forecast(prep, saved)
    receipt = GuardedForecastReceipt(tenant_id=tenant, mission_id=mission, scope=prep.manifest.refs[0].scope,
        manifest=prep.manifest, manifest_sha256=prep.manifest.sha256(), forecast_sha256=forecast_digest(frozen),
        admitted_at=when, evidence_head_seq=4, evidence_head_sha256="6"*64)
    admission = DurableAdmission(forecast=frozen, receipt=receipt, admission_sha256=_encode(receipt)[1])
    current = CurrentAdmission(admission=admission, current_head_seq=4, current_head_sha256=receipt.evidence_head_sha256)
    build = _packet_build(); definition = _definition(prep,build)
    saved_checkpoint = _Checkpoint(synthesis=saved,definition_sha256=definition,manifest_sha256=prep.manifest.sha256(),
        forecast_sha256=receipt.forecast_sha256, admission_sha256=admission.admission_sha256)
    events = []
    def append(stage, wire):
        proposed=Event(len(events)+1, stage.value.lower(),stage,wire,events[-1].sha256 if events else ZERO,"")
        events.append(replace(proposed,sha256=_digest(tenant,mission,definition,proposed)))
    prefix = _prefix_payloads(prep,definition)
    for stage, payload in zip(ORDER[:3], (*prefix,saved_checkpoint.model_dump(mode="json")),strict=True):
        append(stage, canonical(payload))
    checkpoint=events[-1]
    _validate_checkpoint(prep,definition,checkpoint,admission)
    labels = OutcomeBundle(tenant_id=tenant,mission_id=mission,forecast_sha256=receipt.forecast_sha256,
        outcomes=(ResolvedOutcome(case_id="a",outcome=1,resolved_at=resolution_clock),))
    score = score_frozen(frozen,labels)
    evaluation = SourceEvaluator._receipt(current, score, outcome_digest(labels), resolution_clock)
    exp = _Experimented(definition_sha256=definition,checkpoint_sha256=checkpoint.sha256,evaluation=evaluation)
    scored = _candidate_results(score)
    challenge=adversary(scored,synthetic=True)
    decision=_Decision(exp,challenge,arbitrate(scored,challenge))
    for stage, wire in decision.payloads(): append(stage,wire)
    assert len(events)==7 and _read_tail(events,definition,admission)==decision
    head=events[-1].sha256
    packet = SourceCompletionPacket(**exp.model_dump(),manifest=prep.manifest,
        challenge=challenge,arbitration=decision.arbitration,stage_history=tuple(e.stage for e in events),
        ledger_head_sha256=head,**build,source_sha256=tuple(sorted({r.source_sha256 for r in prep.manifest.refs})))
    assert SourceCompletionPacket.model_validate_json(packet.model_dump_json())==packet
    fields=packet.model_dump(mode="json")
    rejected=[]
    for field in ("definition_sha256","checkpoint_sha256","ledger_head_sha256"):
        try: SourceCompletionPacket.model_validate_json(json.dumps(fields | {field:"3"*64}))
        except ValidationError as exc:
            assert "terminal head" in str(exc)
            rejected.append(field)
        else: raise AssertionError(field)
    for bad in ("local","CPython-03.12.0","CPython-3.12","CPython-3.12.01"):
        try: SourceCompletionPacket.model_validate_json(json.dumps(fields|{"runtime_id":bad}))
        except ValidationError: pass
        else: raise AssertionError(bad)
    for field, changed in [("runtime_id","CPython-3.99.1"),("code_sha256","4"*64),("primitive_registry_sha256","5"*64)]:
        assert SourceCompletionPacket.model_validate_json(json.dumps(fields | {field:changed})).ledger_head_sha256==head
        assert _definition(prep,build | {field:changed})!=definition
    return {"disposition":decision.arbitration.outcome.value,"canonical_score":score.model_dump(mode="json"),
            "positive_head":head,"changed_anchors_rejected":rejected,"invalid_runtime_spellings_rejected":4,
            "externally_checkable_declarations":3}


def main():
    tree=subprocess.check_output(["git","rev-parse",PIN+"^{tree}"],cwd=ROOT,text=True).strip()
    assert tree=="11c7ddb9601e27865671d861fe5199fdef076d81"
    archive=subprocess.check_output(["git","archive",PIN,"src/zero_day","tests/test_source_completion.py","pyproject.toml"],cwd=ROOT)
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        with tarfile.open(fileobj=io.BytesIO(archive)) as f:f.extractall(root,filter="data")
        sys.path.insert(0,str(root/"src"))
        os.chdir(root)
        fixture=runpy.run_path(str(root/"tests/test_source_completion.py"))
        if sys.argv[1]=="pytest":
            import pytest
            raise SystemExit(pytest.main(["-q","-p","no:cacheprovider","tests/test_source_completion.py","--junitxml="+str(HERE/"tests.xml")]))
        prep=fixture["request"]().preparation
        when=prep.mission.cutoff+timedelta(seconds=1)
        cases=[check(prep,p,when) for p in (0.8,0.5)]
        assert {c["disposition"] for c in cases}=={"HELD","NO_DISCOVERY"}
        print(json.dumps({"commit":PIN,"tree":tree,"cases":cases,"native_executed":False},indent=2))


if __name__=="__main__":main()
