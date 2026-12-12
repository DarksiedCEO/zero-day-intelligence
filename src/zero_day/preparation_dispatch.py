"""Trusted, one-attempt queue dispatch for public synthetic source preparation."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any

from zero_day.job_queue import Job, JobQueue, JobStatus, _time
from zero_day.ledger import canonical
from zero_day.policy import Capability, PolicyDenied, Principal, authorize
from zero_day.source_controller import (
    SourceController,
    SourcePreparationReceipt,
    SourcePreparationRequest,
    source_preparation_digest,
)

JOB_ID = "source-preparation"
PAYLOAD_KIND = "public-source-preparation-v3"


class PreparationDispatchHeld(RuntimeError):
    """The charged queue attempt requires explicit operator reconciliation."""


def _request(value: object) -> SourcePreparationRequest:
    if not isinstance(value, dict):
        raise ValueError("preparation request must be an object")
    return SourcePreparationRequest.model_validate_json(canonical(value))


def _payload(request: SourcePreparationRequest) -> dict[str, Any]:
    return {
        "format_version": 1,
        "kind": PAYLOAD_KIND,
        "definition_sha256": source_preparation_digest(request),
        "request": request.model_dump(mode="json"),
    }


def _decode(value: object, tenant: str, mission: str) -> SourcePreparationRequest:
    if (
        not isinstance(value, dict)
        or set(value) != {"format_version", "kind", "definition_sha256", "request"}
        or type(value["format_version"]) is not int
        or value["format_version"] != 1
        or value["kind"] != PAYLOAD_KIND
    ):
        raise ValueError("preparation job shape differs")
    request = _request(value["request"])
    if (
        request.mission.tenant_id != tenant
        or request.mission.mission_id != mission
        or value["definition_sha256"] != source_preparation_digest(request)
        or value != _payload(request)
    ):
        raise ValueError("preparation job source or scope differs")
    return request


def _result(receipt: SourcePreparationReceipt) -> dict[str, str]:
    return {
        "status": "FROZEN",
        "definition_sha256": receipt.definition_sha256,
        "checkpoint_sha256": receipt.checkpoint_sha256,
        "admission_sha256": receipt.admission.admission_sha256,
        "certification": "HELD",
    }


def _authorize(
    request: SourcePreparationRequest,
    principals: Mapping[Capability, Principal],
    now: datetime,
) -> None:
    for capability in (Capability.OBSERVE, Capability.SYNTHESIZE, Capability.EXPERIMENT):
        grant = principals.get(capability)
        if grant is None:
            raise PolicyDenied("required preparation capability missing")
        authorize(grant, request.mission, capability, now)


class PreparationDispatcher:
    """Bind queue delivery to a durable source checkpoint; never auto-retry."""

    def __init__(
        self,
        queue: JobQueue,
        controller: SourceController,
        *,
        clock: Callable[[], datetime],
    ) -> None:
        if (
            type(queue) is not JobQueue
            or type(controller) is not SourceController
            or not callable(clock)
            or queue.config != controller._ledger.config
            or queue.schema != controller._ledger.schema
            or queue.schema != controller._admissions.scope.schema_name
        ):
            raise ValueError("one trusted owned queue and source scope required")
        self._queue = queue
        self._controller = controller
        self._clock = clock

    def enqueue(
        self,
        request: SourcePreparationRequest,
        *,
        principals: Mapping[Capability, Principal],
    ) -> Job:
        """Admit one immutable source request; the caller authorizes enqueue."""
        request = _request(request.model_dump(mode="json"))
        if request.manifest.refs[0].scope != self._controller._admissions.scope:
            raise ValueError("preparation source owner differs")
        now = _time(self._clock())
        _authorize(request, principals, now)
        if now > request.mission.cutoff:
            raise ValueError("source freeze deadline expired")
        return self._queue.enqueue(
            request.mission.tenant_id,
            request.mission.mission_id,
            JOB_ID,
            _payload(request),
            max_attempts=1,
        )

    def run_once(
        self,
        expected: SourcePreparationRequest,
        worker_id: str,
        *,
        principals: Mapping[Capability, Principal],
    ) -> Job | None:
        """Claim one job and acknowledge only its historically confirmed checkpoint.

        Any error after claim leaves the attempt for explicit recovery. Even if
        preparation committed, this method never calls queue retry or silently
        adopts an uncertain acknowledgement.
        """
        expected = _request(expected.model_dump(mode="json"))
        if expected.manifest.refs[0].scope != self._controller._admissions.scope:
            raise ValueError("preparation source owner differs")
        now = _time(self._clock())
        _authorize(expected, principals, now)
        if now > expected.mission.cutoff:
            raise ValueError("source freeze deadline expired")
        try:
            lease = self._queue.claim(
                expected.mission.tenant_id,
                expected.mission.mission_id,
                worker_id,
                now=now,
                job_id=JOB_ID,
            )
        except Exception as exc:
            raise PreparationDispatchHeld(
                "preparation claim requires manual reconciliation"
            ) from exc
        if lease is None:
            return None
        try:
            if (
                lease.job.tenant != expected.mission.tenant_id
                or lease.job.mission != expected.mission.mission_id
                or lease.job.job_id != JOB_ID
                or lease.job.max_attempts != 1
                or lease.attempt != 1
                or lease.job.status is not JobStatus.RUNNING
                or lease.expires_at <= _time(self._clock())
            ):
                raise ValueError("unexpected preparation lease")
            request = _decode(
                lease.job.payload, expected.mission.tenant_id, expected.mission.mission_id
            )
            if request != expected:
                raise ValueError("preparation job differs from authorized request")
            prepared = self._controller.prepare(request, principals=principals)
            historical = self._controller.historical(request, principals=principals)
            if (
                prepared != historical
                or historical.status != "FROZEN"
                or historical.definition_sha256 != source_preparation_digest(request)
            ):
                raise ValueError("durable preparation confirmation differs")
            result = _result(historical)
            completed = self._queue.complete(lease, result=result, now=_time(self._clock()))
            if (
                completed.status is not JobStatus.SUCCEEDED
                or completed.result_json != canonical(result)
                or completed.job_id != lease.job.job_id
                or completed.attempts != lease.attempt
            ):
                raise ValueError("queue acknowledgement was not confirmed")
            return completed
        except Exception as exc:
            raise PreparationDispatchHeld(
                "preparation attempt requires manual reconciliation"
            ) from exc
