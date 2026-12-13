"""Five singular deterministic laboratory primitives; none has tool authority."""

from collections.abc import Sequence
from datetime import datetime

from pydantic import Field

from zero_day.cognitive_worker import generate_hypotheses
from zero_day.contracts import Hypothesis, Identifier, Mission, Observation, Outcome, StrictModel
from zero_day.evaluation import EvaluationCase, EvaluationSummary, evaluate
from zero_day.temporal import instant_microseconds


class PrimitiveError(ValueError):
    """A primitive cannot produce its contracted output from these inputs."""


class CandidateResult(StrictModel):
    hypothesis_id: Identifier
    summary: EvaluationSummary


class ChallengeResult(StrictModel):
    concerns: tuple[str, ...]
    candidate_count: int = Field(ge=0, le=8)


class Arbitration(StrictModel):
    outcome: Outcome
    selected_hypothesis_id: Identifier | None
    reason: str = Field(min_length=1, max_length=4096)


def scout(observations: Sequence[Observation], mission: Mission) -> tuple[Observation, ...]:
    """Resolve data-contract provenance and reject future or duplicate observations.

    A well-formed digest is not proof of the source's truth or authenticity.
    Source bytes and digest verification belong to the importing authority.
    """
    validated_mission = Mission.model_validate(mission.model_dump())
    if not isinstance(observations, Sequence) or isinstance(observations, (str, bytes)):
        raise PrimitiveError("observations must be a sequence")
    if not 1 <= len(observations) <= 64:
        raise PrimitiveError("Scout requires 1..64 observations")
    result: list[Observation] = []
    identifiers: set[str] = set()
    for observation in observations:
        if not isinstance(observation, Observation):
            raise PrimitiveError("validated Observation required")
        item = Observation.model_validate(observation.model_dump())
        if item.observation_id in identifiers:
            raise PrimitiveError("duplicate observation identifier")
        if instant_microseconds(item.observed_at) > instant_microseconds(validated_mission.cutoff):
            raise PrimitiveError("observation timestamp exceeds mission cutoff")
        identifiers.add(item.observation_id)
        result.append(item)
    return tuple(result)


def synthesize(observations: Sequence[Observation], mission: Mission) -> tuple[Hypothesis, ...]:
    """Return at most three competing scalar hypotheses in one generation.

    This pure convenience API is builder-side computation. The controller must
    invoke the standalone worker under the OS sandbox for cognitive isolation.
    """
    items = scout(observations, mission)
    for item in items:
        if not 0 <= item.value <= 1:
            raise PrimitiveError("probability fixture values must lie in [0, 1]")
    raw = generate_hypotheses(
        [item.model_dump(mode="json") for item in items], mission.max_candidates
    )
    return tuple(
        Hypothesis.model_validate(
            {
                **item,
                "observation_ids": tuple(
                    item["observation_ids"]  # type: ignore[arg-type]
                ),
            }
        )
        for item in raw
    )


def experiment(
    hypotheses: Sequence[Hypothesis],
    evaluation_cases: Sequence[EvaluationCase],
    cutoff: datetime,
) -> tuple[CandidateResult, ...]:
    """Compute fixed scoring plans in the authority-owned evaluation stage."""
    if not isinstance(hypotheses, Sequence) or isinstance(hypotheses, (str, bytes)):
        raise PrimitiveError("hypotheses must be a sequence")
    if not 1 <= len(hypotheses) <= 8:
        raise PrimitiveError("Experimenter requires 1..8 hypotheses")
    if not isinstance(evaluation_cases, Sequence) or isinstance(evaluation_cases, (str, bytes)):
        raise PrimitiveError("evaluation cases must be a sequence")
    if any(not isinstance(case, EvaluationCase) for case in evaluation_cases):
        raise PrimitiveError("validated EvaluationCase entries required")
    results: list[CandidateResult] = []
    identifiers: set[str] = set()
    for hypothesis in hypotheses:
        if not isinstance(hypothesis, Hypothesis):
            raise PrimitiveError("validated Hypothesis required")
        item = Hypothesis.model_validate(hypothesis.model_dump())
        if item.hypothesis_id in identifiers:
            raise PrimitiveError("duplicate hypothesis identifier")
        identifiers.add(item.hypothesis_id)
        cases = [
            case.model_copy(update={"probability": item.probability}) for case in evaluation_cases
        ]
        results.append(
            CandidateResult(
                hypothesis_id=item.hypothesis_id, summary=evaluate(cases, cutoff=cutoff)
            )
        )
    return tuple(results)


def _validated_results(results: Sequence[CandidateResult]) -> tuple[CandidateResult, ...]:
    if not isinstance(results, Sequence) or isinstance(results, (str, bytes)) or len(results) > 8:
        raise PrimitiveError("candidate results require a sequence of at most eight")
    validated: list[CandidateResult] = []
    identifiers: set[str] = set()
    for result in results:
        if not isinstance(result, CandidateResult):
            raise PrimitiveError("validated CandidateResult required")
        item = CandidateResult.model_validate(result.model_dump())
        if item.hypothesis_id in identifiers:
            raise PrimitiveError("duplicate candidate result identifier")
        identifiers.add(item.hypothesis_id)
        validated.append(item)
    return tuple(validated)


def adversary(results: Sequence[CandidateResult], *, synthetic: bool) -> ChallengeResult:
    """Identify deterministic counterevidence and the limits of this experiment."""
    items = _validated_results(results)
    if type(synthetic) is not bool:
        raise PrimitiveError("synthetic status must be a boolean")
    concerns = ["No independent replication or novelty/superiority evidence is available."]
    if synthetic:
        concerns.append("Public synthetic fixtures establish engineering behavior only.")
    if not items:
        concerns.append("No candidates were evaluated.")
    if any(item.summary.count < 20 for item in items):
        concerns.append("Small sample: fewer than 20 resolved cases per candidate.")
    if any(item.summary.brier_improvement <= 0 for item in items):
        concerns.append("At least one candidate ties or loses to the named baseline.")
    return ChallengeResult(concerns=tuple(concerns), candidate_count=len(items))


def arbitrate(results: Sequence[CandidateResult], challenges: ChallengeResult) -> Arbitration:
    """Disposition by fixed policy; improved fixture scores remain HELD."""
    items = _validated_results(results)
    if not isinstance(challenges, ChallengeResult):
        raise PrimitiveError("validated challenge required")
    checked = ChallengeResult.model_validate(challenges.model_dump())
    expected = (
        adversary(items, synthetic=False),
        adversary(items, synthetic=True),
    )
    if checked not in expected:
        raise PrimitiveError("challenge does not cover the evaluated candidate set")
    if not items:
        return Arbitration(
            outcome=Outcome.UNKNOWN,
            selected_hypothesis_id=None,
            reason="No evaluated candidates; no disposition can be supported.",
        )
    best = max(items, key=lambda item: item.summary.brier_improvement)
    if best.summary.brier_improvement <= 0:
        return Arbitration(
            outcome=Outcome.NO_DISCOVERY,
            selected_hypothesis_id=None,
            reason="No candidate improves on the named baseline.",
        )
    return Arbitration(
        outcome=Outcome.HELD,
        selected_hypothesis_id=best.hypothesis_id,
        reason=(
            "Positive fixture improvement remains held: "
            "independent assurance and replication absent."
        ),
    )
