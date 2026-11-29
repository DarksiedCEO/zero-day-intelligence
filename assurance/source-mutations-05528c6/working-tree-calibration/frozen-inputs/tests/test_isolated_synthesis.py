import json

import pytest

from zero_day.fixtures import synthetic_fixture
from zero_day.isolated_synthesis import IsolatedSynthesizer, StartupProofFailed
from zero_day.isolation import IsolationReport, SandboxResult, SandboxRunner, SandboxViolation
from zero_day.primitives import scout


def test_real_isolated_synthesis_receives_no_labels():
    mission, observations, _ = synthetic_fixture("positive")
    service = IsolatedSynthesizer(SandboxRunner())
    result = service.synthesize(mission, scout(observations, mission))
    assert 1 <= len(result) <= mission.max_candidates
    assert "outcome" not in service.last_input and "resolved_at" not in service.last_input
    assert json.loads(service.last_input)["mission"] == {
        "max_candidates": mission.max_candidates,
        "max_generations": mission.max_generations,
    }


def test_failed_startup_does_not_launch_worker():
    class Denied:
        def self_test(self, protected):
            return IsolationReport("test", ())

        def run(self, *args, **kwargs):
            pytest.fail("failed startup dispatched worker")

    mission, observations, _ = synthetic_fixture("positive")
    with pytest.raises(StartupProofFailed):
        IsolatedSynthesizer(Denied()).synthesize(mission, observations)


@pytest.mark.parametrize("fault", ["duplicate", "foreign-source", "extra-authority", "failed"])
def test_bad_cognitive_envelopes_fail_closed(fault):
    class Response:
        def self_test(self, protected):
            from zero_day.isolation import IsolationCheck

            return IsolationReport("test", (IsolationCheck("positive", True, "test"),))

        def run(self, *args, **kwargs):
            item = {
                "hypothesis_id": "h",
                "observation_ids": ["obs-0"],
                "statement": "candidate",
                "probability": 0.8,
            }
            values = [item, item] if fault == "duplicate" else [item]
            if fault == "foreign-source":
                item["observation_ids"] = ["unregistered"]
            envelope = {"hypotheses": values}
            if fault == "extra-authority":
                envelope["authority"] = "grant"
            return SandboxResult(1 if fault == "failed" else 0, json.dumps(envelope), "")

    mission, observations, _ = synthetic_fixture("positive")
    with pytest.raises((ValueError, SandboxViolation)):
        IsolatedSynthesizer(Response()).synthesize(mission, observations)
