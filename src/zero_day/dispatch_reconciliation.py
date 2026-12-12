"""Read-only, non-atomic snapshots for uncertain one-attempt synthetic dispatches."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from zero_day.completion_dispatch import (
    JOB_ID as COMPLETION_JOB_ID,
)
from zero_day.completion_dispatch import (
    _decode as decode_completion,
)
from zero_day.completion_dispatch import (
    _request as completion_request,
)
from zero_day.completion_dispatch import (
    _result as completion_result,
)
from zero_day.contracts import Mission
from zero_day.durable_source_gate import AdmissionMissing
from zero_day.forecast_book import outcome_digest
from zero_day.job_queue import Job, JobQueue, JobStatus, QueueConflict, _time
from zero_day.ledger import LedgerConflict, MissionBusy, canonical
from zero_day.phased_controller import PhaseDenied
from zero_day.policy import Capability, PolicyDenied, Principal, authorize
from zero_day.postgres import PostgresUnavailable
from zero_day.preparation_dispatch import (
    JOB_ID as PREPARATION_JOB_ID,
)
from zero_day.preparation_dispatch import (
    _payload as preparation_payload,
)
from zero_day.preparation_dispatch import (
    _request as preparation_request,
)
from zero_day.preparation_dispatch import (
    _result as preparation_result,
)
from zero_day.source_completion import (
    SourceCompletion,
    SourceCompletionPacket,
    SourceCompletionRequest,
)
from zero_day.source_controller import (
    SourceController,
    SourcePreparationReceipt,
    SourcePreparationRequest,
    source_preparation_digest,
)


@dataclass(frozen=True, slots=True)
class DispatchSnapshot:
    """Point-in-time observations; even a consistent view is not a verdict."""

    kind: Literal["PREPARATION", "COMPLETION"]
    state: Literal["OBSERVED_CONSISTENT", "REQUIRES_OPERATOR"]
    queue_observation: Literal["OBSERVED", "ABSENT", "UNKNOWN"]
    queue_status: JobStatus | None
    attempts: int | None
    payload_matches: bool | None
    durable_observation: Literal["CONFIRMED", "UNKNOWN"]
    result_matches: bool | None
    certification: Literal["HELD"] = "HELD"


_UNCERTAIN = (
    PhaseDenied,
    LedgerConflict,
    MissionBusy,
    AdmissionMissing,
    PostgresUnavailable,
    QueueConflict,
    ValueError,
)
QueueObservation = Literal["OBSERVED", "ABSENT", "UNKNOWN"]


def _authorized(
    mission: Mission, principals: Mapping[Capability, Principal], clock: Callable[[], datetime]
) -> None:
    if not callable(clock):
        raise ValueError("trusted clock required")
    grant = principals.get(Capability.OBSERVE)
    if grant is None:
        raise PolicyDenied("reconciliation observation capability missing")
    authorize(grant, mission, Capability.OBSERVE, _time(clock()))


def _queue(
    queue: JobQueue, tenant: str, mission: str, job_id: str
) -> tuple[QueueObservation, Job | None]:
    try:
        job = queue.inspect(tenant, mission, job_id)
    except (QueueConflict, PostgresUnavailable):
        return "UNKNOWN", None
    return ("ABSENT", None) if job is None else ("OBSERVED", job)


def _report(
    kind: Literal["PREPARATION", "COMPLETION"],
    observation: QueueObservation,
    job: Job | None,
    payload_matches: bool | None,
    durable_confirmed: bool,
    result_matches: bool | None,
) -> DispatchSnapshot:
    consistent = (
        observation == "OBSERVED"
        and job is not None
        and job.status is JobStatus.SUCCEEDED
        and job.max_attempts == 1
        and job.attempts == 1
        and payload_matches is True
        and durable_confirmed
        and result_matches is True
    )
    return DispatchSnapshot(
        kind=kind,
        state="OBSERVED_CONSISTENT" if consistent else "REQUIRES_OPERATOR",
        queue_observation=observation,
        queue_status=job.status if job is not None else None,
        attempts=job.attempts if job is not None else None,
        payload_matches=payload_matches,
        durable_observation="CONFIRMED" if durable_confirmed else "UNKNOWN",
        result_matches=result_matches,
    )


def reconcile_preparation(
    queue: JobQueue,
    controller: SourceController,
    expected: SourcePreparationRequest,
    *,
    principals: Mapping[Capability, Principal],
    clock: Callable[[], datetime],
) -> DispatchSnapshot:
    """Observe queue and original preparation without changing either one."""
    if type(queue) is not JobQueue or type(controller) is not SourceController:
        raise ValueError("trusted queue and controller required")
    if (
        queue.config != controller._ledger.config
        or queue.schema != controller._ledger.schema
        or queue.schema != controller._admissions.scope.schema_name
    ):
        raise ValueError("queue and source owner differ")
    if type(expected) is not SourcePreparationRequest:
        raise ValueError("trusted preparation request required")
    expected = preparation_request(expected.model_dump(mode="json"))
    if expected.manifest.refs[0].scope != controller._admissions.scope:
        raise ValueError("preparation source owner differs")
    mission = expected.mission
    _authorized(mission, principals, clock)
    observation, job = _queue(queue, mission.tenant_id, mission.mission_id, PREPARATION_JOB_ID)
    payload_matches = (
        job.payload_json == canonical(preparation_payload(expected)) if job is not None else None
    )
    receipt: SourcePreparationReceipt | None = None
    try:
        candidate = controller.historical(expected, principals=principals)
        if (
            candidate.status == "FROZEN"
            and candidate.definition_sha256 == source_preparation_digest(expected)
        ):
            receipt = candidate
    except _UNCERTAIN:
        pass
    result_matches = (
        job.result_json == canonical(preparation_result(receipt))
        if job is not None and receipt is not None and job.result_json is not None
        else None
    )
    return _report(
        "PREPARATION", observation, job, payload_matches, receipt is not None, result_matches
    )


def reconcile_completion(
    queue: JobQueue,
    service: SourceCompletion,
    expected: SourceCompletionRequest,
    *,
    principals: Mapping[Capability, Principal],
    clock: Callable[[], datetime],
    binding_key: bytes,
) -> DispatchSnapshot:
    """Observe queue and original terminal packet with the trusted external key."""
    if type(queue) is not JobQueue or type(service) is not SourceCompletion:
        raise ValueError("trusted queue and completion service required")
    controller = service._preparation
    if (
        queue.config != controller._ledger.config
        or queue.schema != controller._ledger.schema
        or queue.schema != controller._admissions.scope.schema_name
        or type(binding_key) is not bytes
        or len(binding_key) < 32
    ):
        raise ValueError("owned queue and external binding key required")
    expected = completion_request(expected)
    if expected.preparation.manifest.refs[0].scope != controller._admissions.scope:
        raise ValueError("completion source owner differs")
    mission = expected.preparation.mission
    _authorized(mission, principals, clock)
    observation, job = _queue(queue, mission.tenant_id, mission.mission_id, COMPLETION_JOB_ID)
    payload_matches: bool | None = None
    if job is not None:
        try:
            decode_completion(job.payload, expected, binding_key)
            payload_matches = True
        except ValueError:
            payload_matches = False
    packet: SourceCompletionPacket | None = None
    try:
        candidate = service.historical_completion(expected, principals=principals)
        if (
            len(candidate.stage_history) == 7
            and candidate.certification == "HELD"
            and candidate.definition_sha256 == expected.definition_sha256
            and candidate.checkpoint_sha256 == expected.checkpoint_sha256
            and candidate.evaluation.outcomes_sha256 == outcome_digest(expected.outcomes)
        ):
            packet = candidate
    except _UNCERTAIN:
        pass
    result_matches = (
        job.result_json == canonical(completion_result(packet, expected, binding_key))
        if job is not None and packet is not None and job.result_json is not None
        else None
    )
    return _report(
        "COMPLETION", observation, job, payload_matches, packet is not None, result_matches
    )
