"""Offline checks for exported receipts and the two public control oracles."""

import copy
import json
import runpy
from datetime import UTC, datetime, timedelta

from pydantic import ValidationError
from zero_day.contracts import Outcome
from zero_day.evaluation import EvaluationCase, evaluate
from zero_day.forecast_book import MAX_CASES
from zero_day.primitives import CandidateResult, adversary, arbitrate
from zero_day.source_evaluation import GuardedEvaluationReceipt

original = runpy.run_path("tests/test_source_evaluation.py")["receipt"]()
for change in ("oversize", "duplicate", "count", "baseline_brier", "baseline_log_loss"):
    wire = original.model_dump(mode="json")
    scores = wire["score"]["scores"]
    if change == "oversize":
        scores[0]["summary"]["count"] = MAX_CASES + 1
    else:
        other = copy.deepcopy(scores[0])
        if change != "duplicate":
            other["candidate_id"] = "other"
        if change == "count":
            other["summary"]["count"] += 1
        if change == "baseline_brier":
            other["summary"].update(baseline_brier=0.5, brier_improvement=0.25)
        if change == "baseline_log_loss":
            other["summary"]["baseline_log_loss"] += 1
        scores.append(other)
    try:
        GuardedEvaluationReceipt.model_validate_json(json.dumps(wire))
    except ValidationError:
        print(change, "rejected")
    else:
        raise AssertionError(f"accepted {change}")

cutoff = datetime(2026, 11, 29, tzinfo=UTC)
fixed_candidates = (0.8, 0.5)
for control, labels in (("positive", [1] * 24), ("negative", [i % 2 for i in range(24)])):
    results = []
    for i, probability in enumerate(fixed_candidates):
        cases = tuple(
            EvaluationCase(case_id=f"case-{n:02}", forecast_at=cutoff,
                           resolved_at=cutoff + timedelta(seconds=1), probability=probability,
                           baseline_probability=0.5, outcome=label)
            for n, label in enumerate(labels)
        )
        results.append(CandidateResult(hypothesis_id=f"h-{i}", summary=evaluate(cases, cutoff=cutoff)))
    decision = arbitrate(results, adversary(results, synthetic=True))
    best = max(r.summary.brier_improvement for r in results)
    if control == "positive":
        assert decision.outcome == Outcome.HELD and abs(best - 0.21) < 1e-12
    else:
        assert decision.outcome == Outcome.NO_DISCOVERY and best == 0.0
    print(control, "unchanged candidate probabilities", fixed_candidates, decision.outcome.value, best)
