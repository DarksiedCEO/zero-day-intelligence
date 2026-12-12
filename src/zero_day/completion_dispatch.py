"""One-attempt queue dispatch for trusted, externally supplied synthetic outcomes."""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any

from zero_day.forecast_book import outcome_digest
from zero_day.job_queue import Job, JobQueue, JobStatus, _time
from zero_day.ledger import canonical
from zero_day.policy import Capability, PolicyDenied, Principal, authorize
from zero_day.source_completion import (
    SourceCompletion,
    SourceCompletionPacket,
    SourceCompletionRequest,
)

JOB_ID = "source-completion"
PAYLOAD_KIND = "synthetic-source-completion-v1"
_REQUIRED = (
    Capability.OBSERVE,
    Capability.EXPERIMENT,
    Capability.CHALLENGE,
    Capability.ARBITRATE,
)


class CompletionDispatchHeld(RuntimeError):
    """A charged completion attempt needs explicit operator reconciliation."""


def _request(value: SourceCompletionRequest) -> SourceCompletionRequest:
    if type(value) is not SourceCompletionRequest:
        raise ValueError("trusted source completion request required")
    return SourceCompletionRequest.model_validate_json(canonical(value.model_dump(mode="json")))


def _digest(request: SourceCompletionRequest, key: bytes) -> str:
    return hmac.new(
        key, canonical(request.model_dump(mode="json")).encode(), hashlib.sha256
    ).hexdigest()


def _payload(request: SourceCompletionRequest, key: bytes) -> dict[str, Any]:
    # The opaque HMAC binds low-entropy labels without making them guessable.
    return {
        "format_version": 1,
        "kind": PAYLOAD_KIND,
        "request_hmac_sha256": _digest(request, key),
        "definition_sha256": request.definition_sha256,
        "checkpoint_sha256": request.checkpoint_sha256,
        "admission_sha256": request.admission_sha256,
    }


def _decode(value: object, expected: SourceCompletionRequest, key: bytes) -> None:
    wanted = _payload(expected, key)
    if (
        not isinstance(value, dict)
        or set(value) != set(wanted)
        or type(value.get("format_version")) is not int
        or type(value.get("request_hmac_sha256")) is not str
        or not hmac.compare_digest(value["request_hmac_sha256"], wanted["request_hmac_sha256"])
        or any(
            value[name] != body for name, body in wanted.items() if name != "request_hmac_sha256"
        )
    ):
        raise ValueError("completion job differs from trusted request")


def _result(
    packet: SourceCompletionPacket, request: SourceCompletionRequest, key: bytes
) -> dict[str, str]:
    return {
        "status": packet.arbitration.outcome.value,
        "request_hmac_sha256": _digest(request, key),
        "definition_sha256": packet.definition_sha256,
        "checkpoint_sha256": packet.checkpoint_sha256,
        "ledger_head_sha256": packet.ledger_head_sha256,
        "certification": "HELD",
    }


def _authorize(
    request: SourceCompletionRequest,
    principals: Mapping[Capability, Principal],
    now: datetime,
) -> None:
    for capability in _REQUIRED:
        grant = principals.get(capability)
        if grant is None:
            raise PolicyDenied("required completion capability missing")
        authorize(grant, request.preparation.mission, capability, now)


class CompletionDispatcher:
    """Acknowledge a queue lease only after exact durable terminal confirmation."""

    def __init__(
        self,
        queue: JobQueue,
        service: SourceCompletion,
        *,
        clock: Callable[[], datetime],
        binding_key: bytes,
    ) -> None:
        if (
            type(queue) is not JobQueue
            or type(service) is not SourceCompletion
            or not callable(clock)
            or queue.config != service._preparation._ledger.config
            or queue.schema != service._preparation._ledger.schema
            or queue.schema != service._preparation._admissions.scope.schema_name
            or type(binding_key) is not bytes
            or len(binding_key) < 32
        ):
            raise ValueError("one trusted owned completion queue and source scope required")
        self._queue = queue
        self._service = service
        self._clock = clock
        self._binding_key = binding_key

    def _prepared(
        self,
        request: SourceCompletionRequest,
        principals: Mapping[Capability, Principal],
    ) -> None:
        receipt = self._service._preparation.historical(request.preparation, principals=principals)
        if (
            receipt.status != "FROZEN"
            or receipt.definition_sha256 != request.definition_sha256
            or receipt.checkpoint_sha256 != request.checkpoint_sha256
            or receipt.admission.admission_sha256 != request.admission_sha256
        ):
            raise ValueError("durable preparation differs from completion request")

    def enqueue(
        self,
        request: SourceCompletionRequest,
        *,
        principals: Mapping[Capability, Principal],
    ) -> Job:
        request = _request(request)
        if (
            request.preparation.manifest.refs[0].scope
            != self._service._preparation._admissions.scope
        ):
            raise ValueError("completion source owner differs")
        _authorize(request, principals, _time(self._clock()))
        self._prepared(request, principals)
        return self._queue.enqueue(
            request.preparation.mission.tenant_id,
            request.preparation.mission.mission_id,
            JOB_ID,
            _payload(request, self._binding_key),
            max_attempts=1,
        )

    def run_once(
        self,
        expected: SourceCompletionRequest,
        worker_id: str,
        *,
        principals: Mapping[Capability, Principal],
    ) -> Job | None:
        """Claim once; uncertain completion or acknowledgement is never retried here."""
        expected = _request(expected)
        mission = expected.preparation.mission
        if (
            expected.preparation.manifest.refs[0].scope
            != self._service._preparation._admissions.scope
        ):
            raise ValueError("completion source owner differs")
        now = _time(self._clock())
        _authorize(expected, principals, now)
        self._prepared(expected, principals)
        try:
            lease = self._queue.claim(
                mission.tenant_id,
                mission.mission_id,
                worker_id,
                now=now,
                job_id=JOB_ID,
            )
        except Exception as exc:
            raise CompletionDispatchHeld("completion claim requires manual reconciliation") from exc
        if lease is None:
            return None
        try:
            if (
                lease.job.tenant != mission.tenant_id
                or lease.job.mission != mission.mission_id
                or lease.job.job_id != JOB_ID
                or lease.job.max_attempts != 1
                or lease.attempt != 1
                or lease.job.status is not JobStatus.RUNNING
                or lease.expires_at <= _time(self._clock())
            ):
                raise ValueError("unexpected completion lease")
            _decode(lease.job.payload, expected, self._binding_key)
            completed = self._service.complete(expected, principals=principals)
            historical = self._service.historical_completion(expected, principals=principals)
            if (
                completed != historical
                or historical.certification != "HELD"
                or historical.definition_sha256 != expected.definition_sha256
                or historical.checkpoint_sha256 != expected.checkpoint_sha256
                or len(historical.stage_history) != 7
                or historical.evaluation.outcomes_sha256 != outcome_digest(expected.outcomes)
            ):
                raise ValueError("durable completion confirmation differs")
            result = _result(historical, expected, self._binding_key)
            acknowledged = self._queue.complete(lease, result=result, now=_time(self._clock()))
            if (
                acknowledged.status is not JobStatus.SUCCEEDED
                or acknowledged.result_json != canonical(result)
                or acknowledged.job_id != lease.job.job_id
                or acknowledged.attempts != lease.attempt
            ):
                raise ValueError("queue acknowledgement was not confirmed")
            return acknowledged
        except Exception as exc:
            raise CompletionDispatchHeld(
                "completion attempt requires manual reconciliation"
            ) from exc
