"""Offline checks of public model consistency using the synthetic unit fixtures."""

import json
import math
import runpy
from pathlib import Path

from pydantic import ValidationError
from zero_day.durable_source_gate import CurrentAdmission, DurableAdmission, _encode
from zero_day.evaluation import LOG_LOSS_EPSILON
from zero_day.forecast_book import CandidateForecast, CaseProbability, FrozenForecastBundle, forecast_digest
from zero_day.source_evaluation import GuardedEvaluationReceipt

root = Path("artifacts/evaluation-fb81bbc-execution")
sample = runpy.run_path(str(root / "tests/test_durable_source_gate.py"))["receipt"]()
probs = (CaseProbability(case_id="public", probability=0.5),)
forecast = FrozenForecastBundle(
    tenant_id=sample.tenant_id, mission_id=sample.mission_id,
    forecast_at=sample.admitted_at, cutoff=sample.admitted_at, dataset_sha256=sample.manifest_sha256,
    baseline_name="half", baseline=probs, candidates=(CandidateForecast(candidate_id="h", predictions=probs),),
)
sample = sample.model_copy(update={"evidence_head_seq": 4, "forecast_sha256": forecast_digest(forecast)})
pair = DurableAdmission(forecast=forecast, receipt=sample, admission_sha256=_encode(sample)[1])
def accepted(model, data):
    try:
        model.model_validate_json(json.dumps(data))
    except ValidationError:
        return False
    return True

for label, seq, digest in (
    ("aligned", 4, sample.evidence_head_sha256), ("earlier", 3, sample.evidence_head_sha256),
    ("disagreeing same-sequence hash", 4, "f" * 64), ("later", 5, "f" * 64),
):
    fields = {"admission": pair.model_dump(mode="json"), "current_head_seq": seq, "current_head_sha256": digest}
    print("CurrentAdmission", label, "accepted:", accepted(CurrentAdmission, fields))

for event_count in (3, 4):
    prior = sample.model_copy(update={"evidence_head_seq": event_count})
    data = {"forecast": forecast.model_dump(mode="json"), "receipt": prior.model_dump(mode="json"),
            "admission_sha256": _encode(prior)[1]}
    print("DurableAdmission one distinct binding at event", event_count, "accepted:", accepted(DurableAdmission, data))

result = runpy.run_path(str(root / "tests/test_source_evaluation.py"))["receipt"]()
fields = result.model_dump(mode="json")
upper = max(-math.log(LOG_LOSS_EPSILON), -math.log1p(-(1.0 - LOG_LOSS_EPSILON)))
print("maximum individual clipped loss:", upper)
for field in ("log_loss", "baseline_log_loss"):
    saved = fields["score"]["scores"][0]["summary"][field]
    fields["score"]["scores"][0]["summary"][field] = 1000.0
    print("GuardedEvaluationReceipt", field, "1000 accepted:", accepted(GuardedEvaluationReceipt, fields))
    fields["score"]["scores"][0]["summary"][field] = saved

# These negative controls use ordinary public-model validation, without owner or storage access.
for key in ("tenant_id", "mission_id"):
    changed = pair.model_dump(mode="json")
    changed["receipt"][key] = "unrelated"
    print("DurableAdmission mismatched", key, "accepted:", accepted(DurableAdmission, changed))
print("GuardedEvaluationReceipt empty scores accepted:", accepted(
    GuardedEvaluationReceipt, fields | {"score": fields["score"] | {"scores": []}}
))
unchecked = GuardedEvaluationReceipt.model_construct(**(result.model_dump() | {"mission_id": "unrelated"}))
try:
    GuardedEvaluationReceipt.model_validate(unchecked)
except ValidationError:
    print("Unchecked mismatched identity accepted by model revalidation: False")
else:
    raise AssertionError("mismatched evaluation identity passed revalidation")
