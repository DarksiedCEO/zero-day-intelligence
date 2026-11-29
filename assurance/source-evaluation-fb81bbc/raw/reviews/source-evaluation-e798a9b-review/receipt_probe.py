"""Offline receipt consistency checks using the project's public synthetic test fixture."""

import copy
import json
import runpy

from zero_day.forecast_book import MAX_CASES
from zero_day.source_evaluation import GuardedEvaluationReceipt

receipt = runpy.run_path("tests/test_source_evaluation.py")["receipt"]()
for label in ("larger_than_frozen_limit", "duplicate_candidate", "unequal_sample_counts",
              "unequal_baseline_scores"):
    wire = receipt.model_dump(mode="json")
    scores = wire["score"]["scores"]
    if label == "larger_than_frozen_limit":
        scores[0]["summary"]["count"] = MAX_CASES + 1
    else:
        second = copy.deepcopy(scores[0])
        if label != "duplicate_candidate":
            second["candidate_id"] = "other"
        if label == "unequal_sample_counts":
            second["summary"]["count"] += 1
        if label == "unequal_baseline_scores":
            second["summary"]["baseline_log_loss"] += 1
        scores.append(second)
    result = GuardedEvaluationReceipt.model_validate_json(json.dumps(wire))
    print(f"{label}: accepted {[c.summary.count for c in result.score.scores]}")
