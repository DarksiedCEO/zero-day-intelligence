"""Read-only source advisory samples. All cases use a newly owned lab cluster."""
import importlib.util
import json
import sys
from datetime import timedelta, timezone
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
PIN = HERE / "source"
sys.path.insert(0, str(PIN / "src"))

def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

harness = load_module("review_harness", PIN / "tools/postgres_lab.py")
fixtures = load_module("review_fixtures", PIN / "integration/postgres/test_phased_controller.py")

def record(name, **fields):
    print(json.dumps({"case": name, **fields}, sort_keys=True), flush=True)

def main():
    pg_bin = PIN / "artifacts/postgres-lab/install/bin"
    with harness.owned_postgres_session(pg_bin, artifact_root=PIN / "artifacts/postgres-integration") as session:
        with pytest.MonkeyPatch.context() as patch:
            api, req, grants, _, book, ctrl, clock, calls, sub = fixtures.make(session.config, patch)
            future = clock[0] + timedelta(seconds=30)
            observations = tuple(obs.model_copy(update={"observed_at": future}) for obs in req.observations)
            req = api.PreparationRequest.model_validate({**req.model_dump(), "observations": observations})
            frozen = ctrl.prepare(req, principals=grants)
            saved = book.frozen(req.mission.tenant_id, req.mission.mission_id, authority=sub)
            record("observation_clock", status=frozen.status, forecast_at=saved.forecast_at.isoformat(), observed_at=future.isoformat(), cutoff=saved.cutoff.isoformat(), worker_calls=len(calls))
            count = []
            orig = api.scout
            def counted(*args):
                count.append(1)
                return orig(*args)
            patch.setattr(api, "scout", counted)
            clock[0] = req.mission.cutoff + timedelta(seconds=2)
            resolved = fixtures.completion(api, req, frozen)
            first = ctrl.complete(resolved, principals=grants)
            replay = ctrl.complete(resolved, principals=grants)
            record("completion_reuses_scout", calls_for_complete_and_replay=len(count), same_packet=first==replay)
            alt = req.mission.cutoff.astimezone(timezone(timedelta(hours=2)))
            reread = req.model_copy(update={"mission": req.mission.model_copy(update={"cutoff":alt})})
            record("equivalent_utc_cutoff", same_instant=alt==req.mission.cutoff, same_definition=api.preparation_digest(req)==api.preparation_digest(reread))
        with pytest.MonkeyPatch.context() as patch:
            _, req, grants, _, _, ctrl, clock, calls, _ = fixtures.make(session.config, patch)
            clock[0] = req.mission.cutoff + timedelta(seconds=2)
            receipt = ctrl.prepare(req, principals=grants)
            record("late_first_prepare", status=receipt.status, reason=receipt.reason, stages=receipt.stage_history, worker_calls=len(calls))
    record("closed_review_cluster", complete=True)
if __name__ == "__main__":
    main()
