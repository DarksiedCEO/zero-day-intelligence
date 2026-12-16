"""Recover an original source-bound synthetic disposition from its atomic mission transaction."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any, Literal, Self

import psycopg
from pydantic import ConfigDict, Field, model_validator

from zero_day.durable_source_gate import CurrentAdmission, DurableAdmission
from zero_day.evidence import Digest
from zero_day.forecast_book import (
    OutcomeBundle,
    _outcome_snapshot,
    outcome_digest,
    validate_resolution,
)
from zero_day.isolated_adversary import IsolatedAdversary
from zero_day.ledger import (
    MAX_PAYLOAD_BYTES,
    ORDER,
    BudgetExhausted,
    Event,
    Stage,
    _digest,
    canonical,
)
from zero_day.phased_controller import (
    PhasedController,
    PhaseDenied,
    _candidate_results,
    _packet_build,
    _PhaseClock,
    _validated,
)
from zero_day.policy import Capability, PolicyDenied, Principal, authorize
from zero_day.postgres import PostgresUnavailable, _LedgerSQL
from zero_day.primitives import Arbitration, ChallengeResult, adversary, arbitrate
from zero_day.source_controller import (
    SourceController,
    SourcePreparationRequest,
    _definition,
    _validate_checkpoint,
    _Version3,
)
from zero_day.source_evaluation import GuardedEvaluationReceipt, SourceEvaluator
from zero_day.source_gate import SourceManifest

_REQUIRED = (Capability.EXPERIMENT, Capability.CHALLENGE, Capability.ARBITRATE)


class SourceCompletionRequest(_Version3):
    model_config = ConfigDict(revalidate_instances="always")

    format_version: Literal[3]
    preparation: SourcePreparationRequest
    definition_sha256: Digest
    checkpoint_sha256: Digest
    admission_sha256: Digest
    outcomes: OutcomeBundle

    @model_validator(mode="after")
    def same_mission(self) -> Self:
        mission = self.preparation.mission
        if (mission.tenant_id, mission.mission_id) != (
            self.outcomes.tenant_id,
            self.outcomes.mission_id,
        ):
            raise ValueError("outcomes belong to a different prepared mission")
        return self


class _Experimented(_Version3):
    model_config = ConfigDict(revalidate_instances="always")

    definition_sha256: Digest
    checkpoint_sha256: Digest
    evaluation: GuardedEvaluationReceipt


class SourceCompletionPacket(_Experimented):
    manifest: SourceManifest
    challenge: ChallengeResult
    arbitration: Arbitration
    stage_history: Annotated[tuple[Stage, ...], Field(min_length=7, max_length=7)]
    ledger_head_sha256: Digest
    runtime_id: str = Field(
        max_length=128, pattern=r"^CPython-[1-9][0-9]*(?:\.(?:0|[1-9][0-9]*)){2}$"
    )
    code_sha256: Digest
    primitive_registry_sha256: Digest
    source_sha256: Annotated[tuple[Digest, ...], Field(min_length=1, max_length=64)]
    certification: Literal["HELD"] = "HELD"
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"

    @model_validator(mode="after")
    def consistent_terminal(self) -> Self:
        results = _candidate_results(self.evaluation.score)
        if (
            self.stage_history != (*ORDER, Stage(self.arbitration.outcome.value))
            or self.manifest.sha256() != self.evaluation.manifest_sha256
            or self.manifest.refs[0].scope != self.evaluation.scope
            or self.manifest.refs[0].tenant_id != self.evaluation.tenant_id
            or self.evaluation.admission_head_seq < 4 * len(self.manifest.refs)
            or self.source_sha256 != tuple(sorted({r.source_sha256 for r in self.manifest.refs}))
            or self.challenge != adversary(results, synthetic=True)
            or self.arbitration != arbitrate(results, self.challenge)
        ):
            raise ValueError("completion packet differs from its guarded score and disposition")
        experiment = _Experimented(
            definition_sha256=self.definition_sha256,
            checkpoint_sha256=self.checkpoint_sha256,
            evaluation=self.evaluation,
        )
        if (
            _Decision(experiment, self.challenge, self.arbitration).terminal_head()
            != self.ledger_head_sha256
        ):
            raise ValueError("completion packet terminal head differs from its four ledger events")
        return self


@dataclass(frozen=True)
class _Decision:
    experiment: _Experimented
    challenge: ChallengeResult
    arbitration: Arbitration

    def terminal_head(self) -> str:
        receipt = self.experiment.evaluation
        head = self.experiment.checkpoint_sha256
        for sequence, (stage, encoded) in enumerate(self.payloads(), start=4):
            event = Event(sequence, stage.value.lower(), stage, encoded, head, "")
            head = _digest(
                receipt.tenant_id, receipt.mission_id, self.experiment.definition_sha256, event
            )
        return head

    def payloads(self) -> tuple[tuple[Stage, str], ...]:
        terminal = Stage(self.arbitration.outcome.value)
        if terminal not in {Stage.HELD, Stage.NO_DISCOVERY}:
            raise PhaseDenied("unsupported synthetic terminal disposition")
        payloads = (
            (Stage.EXPERIMENTED, self.experiment.model_dump(mode="json")),
            (
                Stage.CHALLENGED,
                {"format_version": 3, "challenge": self.challenge.model_dump(mode="json")},
            ),
            (
                Stage.ARBITRATED,
                {"format_version": 3, "arbitration": self.arbitration.model_dump(mode="json")},
            ),
            (
                terminal,
                {
                    "format_version": 3,
                    "outcome": terminal.value,
                    "certification": "HELD",
                    "qualification": "UNQUALIFIED_LABORATORY",
                },
            ),
        )
        encoded = tuple((stage, canonical(payload)) for stage, payload in payloads)
        if any(len(body.encode()) > MAX_PAYLOAD_BYTES for _, body in encoded):
            raise PhaseDenied("source completion exceeds ledger payload capacity")
        return encoded


def _original_snapshot(
    admission: DurableAdmission, receipt: GuardedEvaluationReceipt
) -> CurrentAdmission:
    return CurrentAdmission(
        admission=admission,
        current_head_seq=receipt.evaluation_head_seq,
        current_head_sha256=receipt.evaluation_head_sha256,
    )


def _read_tail(events: list[Event], definition: str, admission: DurableAdmission) -> _Decision:
    """Validate complete application payloads against the retained preparation and chain."""
    if len(events) != 7:
        raise PhaseDenied("source completion has no exact terminal tail")
    experiment = _Experimented.model_validate_json(events[3].payload_json)
    receipt, original = experiment.evaluation, admission.receipt
    if (
        experiment.definition_sha256 != definition
        or experiment.checkpoint_sha256 != events[2].sha256
        or (
            receipt.scope,
            receipt.tenant_id,
            receipt.mission_id,
            receipt.admission_sha256,
            receipt.forecast_sha256,
            receipt.manifest_sha256,
            receipt.admission_head_seq,
            receipt.admission_head_sha256,
            receipt.admitted_at,
        )
        != (
            original.scope,
            original.tenant_id,
            original.mission_id,
            admission.admission_sha256,
            original.forecast_sha256,
            original.manifest_sha256,
            original.evidence_head_seq,
            original.evidence_head_sha256,
            original.admitted_at,
        )
    ):
        raise PhaseDenied("experiment differs from its source preparation")
    snapshot = _original_snapshot(admission, receipt)
    SourceEvaluator._validate_score(snapshot, receipt.score, receipt.outcomes_sha256)
    results = _candidate_results(receipt.score)
    challenge = adversary(results, synthetic=True)
    decision = _Decision(experiment, challenge, arbitrate(results, challenge))
    for event, (stage, encoded) in zip(events[3:], decision.payloads(), strict=True):
        if (event.event_id, event.stage, event.payload_json) != (
            stage.value.lower(),
            stage,
            encoded,
        ):
            raise PhaseDenied("stored terminal tail differs from its guarded experiment")
    return decision


@dataclass(frozen=True)
class _Access:
    request: SourceCompletionRequest
    grants: dict[Capability, Principal]
    clock: _PhaseClock

    def check(self, capability: Capability, *also: Capability) -> datetime:
        required = (capability, *also)
        if any(cap not in self.grants for cap in required):
            raise PolicyDenied("required source completion capability missing")
        now = self.clock.now()
        for cap in required:
            authorize(self.grants[cap], self.request.preparation.mission, cap, now)
        return now


class SourceCompletion:
    def __init__(self, preparation: SourceController, evaluator: SourceEvaluator):
        if (
            type(preparation) is not SourceController
            or type(evaluator) is not SourceEvaluator
            or preparation._admissions is not evaluator._admissions
        ):
            raise PhaseDenied("completion requires the actual preparation and evaluation owners")
        evaluator._authorize()
        self._preparation, self._evaluator = preparation, evaluator

    def complete(
        self, request: SourceCompletionRequest, *, principals: Mapping[Capability, Principal]
    ) -> SourceCompletionPacket:
        return self._run(request, principals, historical=False)

    def historical_completion(
        self, request: SourceCompletionRequest, *, principals: Mapping[Capability, Principal]
    ) -> SourceCompletionPacket:
        return self._run(request, principals, historical=True)

    def _run(
        self,
        request: SourceCompletionRequest,
        principals: Mapping[Capability, Principal],
        *,
        historical: bool,
    ) -> SourceCompletionPacket:
        self._evaluator._authorize()
        request = _validated(SourceCompletionRequest, request)
        prep, outcomes = request.preparation, _outcome_snapshot(request.outcomes)
        owner = self._preparation._admissions
        ledger = self._preparation._ledger
        access = _Access(
            request, PhasedController._grants(principals), _PhaseClock(owner._gate._now)
        )
        capabilities = (Capability.OBSERVE,) if historical else _REQUIRED
        for cap in capabilities:
            access.check(cap)
        build = _packet_build()
        if (
            _definition(prep, build) != request.definition_sha256
            or prep.manifest.refs[0].scope != owner.scope
        ):
            raise PhaseDenied("completion request differs from source preparation profile")
        t, m = outcomes.tenant_id, outcomes.mission_id
        try:
            with ledger.exclusive(t, m), ledger.config.connect() as db:
                owner._evidence._lock_tenant(db, t)
                admission = owner._read_pair(db, t, m)
                adapter = _LedgerSQL(db, ledger.schema)
                events, pending = self._preparation._state(adapter, prep, request.definition_sha256)
                if len(events) < 3 or pending:
                    raise PhaseDenied("exact source preparation required for completion")
                if len(events) == 7:
                    access.check(*capabilities)
                _validate_checkpoint(prep, request.definition_sha256, events[2], admission)
                if (
                    request.checkpoint_sha256 != events[2].sha256
                    or request.admission_sha256 != admission.admission_sha256
                    or outcomes.forecast_sha256 != admission.receipt.forecast_sha256
                ):
                    raise PhaseDenied("completion request differs from admitted forecast")
                if not historical:
                    current, size = owner._current_locked(db, t, m)
                    if current.admission.model_dump_json() != admission.model_dump_json():
                        raise PhaseDenied("current source decision differs from admission")
                fresh = len(events) == 3
                if fresh:
                    if historical:
                        raise PhaseDenied("source completion has not committed")
                    if len(events) + 4 > prep.mission.max_steps:
                        raise BudgetExhausted("four source completion slots required")
                    events = self._write(db, adapter, access, current, events)
                # Source verification or a fresh write may outlast a grant.
                access.check(*capabilities)
                decision = _read_tail(events, request.definition_sha256, admission)
                self._verify_original(
                    db,
                    access,
                    admission,
                    decision.experiment.evaluation,
                    check_anchors=not fresh,
                    score_grant=Capability.OBSERVE if historical else Capability.EXPERIMENT,
                )
                if fresh:
                    self._evaluator._confirm_evidence(db, current, size)
                for cap in capabilities:
                    access.check(cap)
                packet = SourceCompletionPacket(
                    definition_sha256=request.definition_sha256,
                    checkpoint_sha256=events[2].sha256,
                    evaluation=decision.experiment.evaluation,
                    manifest=prep.manifest,
                    challenge=decision.challenge,
                    arbitration=decision.arbitration,
                    stage_history=tuple(e.stage for e in events),
                    ledger_head_sha256=events[-1].sha256,
                    **build,
                    source_sha256=tuple(sorted({r.source_sha256 for r in prep.manifest.refs})),
                )
            return packet
        except psycopg.Error as exc:
            raise PostgresUnavailable("source completion unavailable or uncertain") from exc

    def _write(
        self,
        db: Any,
        adapter: _LedgerSQL,
        access: _Access,
        current: CurrentAdmission,
        prefix: list[Event],
    ) -> list[Event]:
        req, evaluator = access.request, self._evaluator
        outcomes = req.outcomes
        t, m = outcomes.tenant_id, outcomes.mission_id
        ledger = self._preparation._ledger
        evaluator._require_fresh(db, outcomes)
        at = access.check(Capability.EXPERIMENT)
        digest = evaluator._resolve_locked(db, outcomes, at)
        access.check(Capability.EXPERIMENT)
        score = evaluator._score_locked(db, current, outcomes, digest)
        receipt = evaluator._receipt(current, score, digest, at)
        if (
            receipt.evaluated_at != at
            or receipt.evaluation_head_seq != current.current_head_seq
            or receipt.evaluation_head_sha256 != current.current_head_sha256
            or receipt.score.model_dump_json() != score.model_dump_json()
        ):
            raise PhaseDenied("guarded receipt differs from the locked evaluation decision")
        experiment = _Experimented(
            definition_sha256=req.definition_sha256,
            checkpoint_sha256=req.checkpoint_sha256,
            evaluation=receipt,
        )
        results = _candidate_results(score)
        access.check(Capability.CHALLENGE)
        challenge = IsolatedAdversary(self._preparation._sandbox).challenge(
            req.preparation.mission,
            results,
            principal=access.grants[Capability.CHALLENGE],
            clock=access.clock.now,
        )
        access.check(Capability.CHALLENGE)
        access.check(Capability.ARBITRATE)
        decision = _Decision(experiment, challenge, arbitrate(results, challenge))
        expected = list(prefix)
        for stage, encoded in decision.payloads():
            # An idempotently matching event planted by a preceding write is not a fresh append.
            if (
                ledger._history(adapter, t, m) != expected
                or ledger._pending(adapter, t, m)
                or ledger._header(adapter, t, m)
                != (
                    req.definition_sha256,
                    req.preparation.mission.max_steps,
                    len(expected),
                    expected[-1].sha256,
                )
            ):
                raise PhaseDenied("mission changed during source completion")
            event = ledger._append(adapter, t, m, stage.value.lower(), stage, encoded)
            if (
                event.sequence,
                event.event_id,
                event.stage,
                event.payload_json,
                event.previous_sha256,
            ) != (len(expected) + 1, stage.value.lower(), stage, encoded, expected[-1].sha256):
                raise PhaseDenied("source completion append was not confirmed")
            expected.append(event)
        ledger._flush_deferred_checks(adapter)
        if self._preparation._state(adapter, req.preparation, req.definition_sha256) != (
            expected,
            [],
        ):
            raise PhaseDenied("source completion tail was not confirmed")
        return expected

    def _verify_original(
        self,
        db: Any,
        access: _Access,
        admission: DurableAdmission,
        receipt: GuardedEvaluationReceipt,
        *,
        check_anchors: bool,
        score_grant: Capability,
    ) -> None:
        outcomes = access.request.outcomes
        digest = outcome_digest(outcomes)
        if digest != receipt.outcomes_sha256:
            raise PhaseDenied("completion request differs from original outcome identity")
        validate_resolution(admission.forecast, outcomes, now=receipt.evaluated_at)
        if check_anchors:
            rows, _ = self._preparation._admissions._evidence._verified_rows(db, outcomes.tenant_id)
            for seq, anchor in (
                (receipt.admission_head_seq, receipt.admission_head_sha256),
                (receipt.evaluation_head_seq, receipt.evaluation_head_sha256),
            ):
                if seq > len(rows) or rows[seq - 1][4] != anchor:
                    raise PhaseDenied("original source completion evidence anchor missing")
        original = _original_snapshot(admission, receipt)
        access.check(score_grant)
        score = self._evaluator._score_locked(db, original, outcomes, digest)
        if score.model_dump_json() != receipt.score.model_dump_json():
            raise PhaseDenied("stored guarded evaluation differs from the original scoring inputs")
