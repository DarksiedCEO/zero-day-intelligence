"""Regression observations with the pinned CLI's own positive unit fixture."""
from pathlib import Path
import hashlib
import importlib.util
import json
import os
import sys
import time

import pytest

base = Path(__file__).resolve().parent
pinned = base / "pinned"
sys.path[:0] = [str(pinned / "src"), str(pinned / "tools")]
spec = importlib.util.spec_from_file_location("pinned_cli_tests", pinned / "tests/test_phased_laboratory_cli.py")
cases = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cases)
from zero_day.forecast_book import FrozenForecastBundle, OutcomeBundle, score_frozen
from zero_day.phased_controller import PreparationRequest, preparation_digest

def read_json(path):
    return json.loads(path.read_text())

observations = []
for mode in ("final_fsync_eio", "slow_final_fsync", "existing_success_fixture"):
    directory = base / mode
    directory.mkdir()
    with pytest.MonkeyPatch.context() as patch:
        cli, args, output, _, _, _ = cases.setup_run(directory, patch)
        real_fsync = os.fsync
        def fsync(fd):
            summary = output / "summary.json"
            if summary.exists() and os.path.samestat(summary.stat(), os.fstat(fd)):
                if mode == "final_fsync_eio":
                    raise OSError(5, "simulated evidence-store writeback failure")
                if mode == "slow_final_fsync":
                    time.sleep(0.4)
            return real_fsync(fd)
        patch.setattr(os, "fsync", fsync)
        start = time.monotonic()
        status = cli.main(args)
        elapsed = time.monotonic() - start
        summary = read_json(output / "summary.json")
        result = dict(mode=mode, exit=status, persisted_state=summary["state"],
                      persisted_reason=summary["reason"], reported_elapsed=summary["actual_elapsed_seconds"],
                      externally_measured=elapsed,
                      heartbeat_matches_summary=(hashlib.sha256((output / "summary.json").read_bytes()).hexdigest()
                        == read_json(output / "heartbeat.json")["summary_sha256"]))
        if mode == "existing_success_fixture":
            result["controls"] = []
            for line in (output / "cycles.jsonl").read_text().splitlines():
                record = json.loads(line)
                fr = FrozenForecastBundle.model_validate_json(json.dumps(record["frozen"]))
                ob = OutcomeBundle.model_validate_json(json.dumps(record["completion"]["outcomes"]))
                pr = PreparationRequest.model_validate_json(json.dumps(record["preparation"]))
                score = score_frozen(fr, ob)
                result["controls"].append(dict(
                    fixture=record["fixture"],
                    canonical_definition_matches=preparation_digest(pr) == record["prepared"]["definition_sha256"],
                    frozen_candidate=score.scores[0].candidate_id,
                    packet_candidate=record["packet"]["evaluations"][0]["hypothesis_id"],
                    recomputed_brier=score.scores[0].summary.brier,
                    packet_brier=record["packet"]["evaluations"][0]["summary"]["brier"],
                ))
        observations.append(result)
(base / "observations.json").write_text(json.dumps(observations, indent=2) + "\n")
print(json.dumps(observations, indent=2))
