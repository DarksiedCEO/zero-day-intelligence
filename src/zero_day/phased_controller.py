"""Label-free, phased public-synthetic laboratory orchestration.

The trusted controller retains all book roles. This is neither an independent
holdout owner nor an authenticated public service, and never certifies results.
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Annotated, Literal, Self, TypedDict

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from zero_day.contracts import Hypothesis, Identifier, Mission, Observation, Outcome, StrictModel
from zero_day.controller import code_digest
from zero_day.forecast_book import (
    CandidateForecast,
    CaseProbability,
    Digest,
    ForecastBookMissing,
    FrozenForecastBundle,
    LaboratoryScoreReceipt,
    OutcomeBundle,
    ResolutionAuthority,
    ScoringAuthority,
    SubmissionAuthority,
    forecast_digest,
    outcome_digest,
)
from zero_day.isolated_adversary import AdversaryStartupProofFailed, IsolatedAdversary
from zero_day.isolated_scout import IsolatedScout, ScoutStartupProofFailed, scout_worker_sha256
from zero_day.isolated_synthesis import IsolatedSynthesizer, StartupProofFailed
from zero_day.isolation import SandboxRunner, SandboxUnavailable, SandboxViolation
from zero_day.ledger import BudgetExhausted, Event, Stage, canonical
from zero_day.policy import Capability, PolicyDenied, Principal, authorize
from zero_day.postgres import PostgresLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.primitives import CandidateResult, PrimitiveError, arbitrate
from zero_day.registry import registry_digest
from zero_day.specialist_qualification import SpecialistPreflightDenied

MAX_PREPARATION_BYTES = 4 * 1024 * 1024


class PhaseDenied(ValueError):
    """A phased request or stored application payload is invalid."""


class _ScoutPreflightRejected(Exception):
    """The current isolated Scout worker cannot satisfy its bound contract."""


class _ScoutExecutionRejected(Exception):
    """The isolated Scout returned an invalid or incomplete result."""


class _ScoutAuthorityRejected(Exception):
    """Scout authority or source availability changed after STARTED."""


def _actual(value: object, *, depth: int = 0, remaining: list[int] | None = None) -> object:
    """Read bounded actual fields; unchecked copies cannot hide through model_dump."""
    if remaining is None:
        remaining = [100000]
    remaining[0] -= 1
    if depth > 16 or remaining[0] < 0:
        raise PhaseDenied("contract nesting or capacity exceeded")
    if isinstance(value, BaseModel):
        fields = type(value).model_fields
        if set(value.__dict__) != set(fields) or value.model_extra:
            raise PhaseDenied("unexpected model fields")
        return {
            name: _actual(getattr(value, name), depth=depth + 1, remaining=remaining)
            for name in fields
        }
    if isinstance(value, (tuple, list, frozenset)):
        if len(value) > 8192:
            raise PhaseDenied("contract collection capacity exceeded")
        values = [_actual(item, depth=depth + 1, remaining=remaining) for item in value]
        if isinstance(value, tuple):
            return tuple(values)
        if isinstance(value, frozenset):
            return frozenset(values)
        return values
    return value


def _validated[T: BaseModel](model: type[T], value: T) -> T:
    if type(value) is not model:
        raise PhaseDenied("exact typed contract required")
    try:
        return model.model_validate(_actual(value))
    except (ValueError, TypeError, AttributeError, RecursionError):
        raise PhaseDenied("invalid phased contract") from None


class _Contract(StrictModel):
    model_config = ConfigDict(revalidate_instances="always")


class _Versioned(_Contract):
    format_version: Literal[2] = 2

    @field_validator("format_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int or value != 2:
            raise ValueError("unsupported phased request version")
        return value


class PreparationRequest(_Versioned):
    mission: Mission
    observations: Annotated[tuple[Observation, ...], Field(min_length=1, max_length=64)]
    dataset_sha256: Digest
    baseline_name: Identifier
    baseline: Annotated[tuple[CaseProbability, ...], Field(min_length=1, max_length=4096)]
    synthetic: Literal[True] = True

    @field_validator("mission")
    @classmethod
    def normalized_mission(cls, value: Mission) -> Mission:
        mission = _validated(Mission, value)
        fields = {name: getattr(mission, name) for name in Mission.model_fields}
        fields["cutoff"] = _utc(mission.cutoff)
        return Mission.model_validate(fields)

    @field_validator("observations")
    @classmethod
    def normalized_observations(cls, values: tuple[Observation, ...]) -> tuple[Observation, ...]:
        normalized = []
        for value in values:
            observation = _validated(Observation, value)
            if not 0 <= observation.value <= 1:
                raise ValueError("phased probability fixture value must lie in [0, 1]")
            fields = {name: getattr(observation, name) for name in Observation.model_fields}
            fields["observed_at"] = _utc(observation.observed_at)
            normalized.append(Observation.model_validate(fields))
        return tuple(normalized)

    @field_validator("synthetic", mode="before")
    @classmethod
    def exact_synthetic_scope(cls, value: object) -> object:
        if type(value) is not bool or value is not True:
            raise ValueError("only exact public-synthetic scope is supported")
        return value

    @model_validator(mode="after")
    def ordered_sample(self) -> Self:
        identifiers = tuple(item.case_id for item in self.baseline)
        if identifiers != tuple(sorted(set(identifiers))):
            raise ValueError("baseline identifiers must be unique and sorted")
        if len({item.observation_id for item in self.observations}) != len(self.observations):
            raise ValueError("observation identifiers must be unique")
        if any(item.observed_at > self.mission.cutoff for item in self.observations):
            raise ValueError("observations must precede mission cutoff")
        return self


class CompletionRequest(_Versioned):
    preparation: PreparationRequest
    outcomes: OutcomeBundle


def _preparation(request: PreparationRequest) -> PreparationRequest:
    value = _validated(PreparationRequest, request)
    if len(canonical(value.model_dump(mode="json")).encode()) > MAX_PREPARATION_BYTES:
        raise PhaseDenied("preparation payload capacity exceeded")
    return value


def _runtime() -> str:
    return f"CPython-{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"


def _preparation_digest(request: PreparationRequest, scout_sha256: str) -> str:
    """Bind one captured Scout worker identity to preparation and replay."""
    value = _preparation(request)
    content = {
        "profile": "zero-day-phased-public-synthetic-v2-isolated-scout",
        "runtime_id": _runtime(),
        "code_sha256": code_digest(),
        "primitive_registry_sha256": registry_digest(),
        "scout_worker_sha256": scout_sha256,
        "persistence_backend": "postgresql-laboratory",
        "preparation": value.model_dump(mode="json"),
    }
    return hashlib.sha256(canonical(content).encode()).hexdigest()


def preparation_digest(request: PreparationRequest) -> str:
    """Bind label-free inputs and the current isolated Scout worker."""
    return _preparation_digest(request, scout_worker_sha256())


def _utc(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise PhaseDenied("aware controller clock required")
    try:
        return value.astimezone(UTC)
    except (OverflowError, ValueError):
        raise PhaseDenied("clock outside representable UTC range") from None


class PreparationReceipt(_Contract):
    schema_version: Literal[1] = 1
    status: Literal["FROZEN", "HELD", "FAILED"]
    reason: Annotated[str, Field(min_length=1, max_length=4096)]
    tenant_id: Identifier
    mission_id: Identifier
    definition_sha256: Digest
    forecast_sha256: Digest | None = None
    stage_history: tuple[str, ...]
    ledger_head_sha256: Digest | None
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"
    certification: Literal["HELD"] = "HELD"


class PhasedIntelligencePacket(_Contract):
    schema_version: Literal[2] = 2
    tenant_id: Identifier
    mission_id: Identifier
    outcome: Outcome
    reason: Annotated[str, Field(min_length=1, max_length=4096)]
    certification: Literal["HELD"] = "HELD"
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"
    synthetic: Literal[True] = True
    adapter_id: Literal["deterministic-local-v1"] = "deterministic-local-v1"
    persistence_backend: Literal["postgresql-laboratory"] = "postgresql-laboratory"
    baseline_id: Identifier
    runtime_id: str
    code_sha256: Digest
    primitive_registry_sha256: Digest
    definition_sha256: Digest
    source_sha256: tuple[Digest, ...]
    forecast_sha256: Digest | None = None
    outcomes_sha256: Digest | None = None
    observations_count: int = Field(ge=0, le=64)
    hypotheses_count: int = Field(ge=0, le=8)
    evaluations: tuple[CandidateResult, ...] = ()
    concerns: tuple[str, ...] = ()
    stage_history: tuple[str, ...]
    ledger_head_sha256: Digest | None


class _PacketBuild(TypedDict):
    runtime_id: str
    code_sha256: str
    primitive_registry_sha256: str


def _packet_build() -> _PacketBuild:
    return {
        "runtime_id": _runtime(),
        "code_sha256": code_digest(),
        "primitive_registry_sha256": registry_digest(),
    }


def _candidate_results(score: LaboratoryScoreReceipt) -> tuple[CandidateResult, ...]:
    return tuple(
        CandidateResult(hypothesis_id=s.candidate_id, summary=s.summary) for s in score.scores
    )


class _SavedSynthesis(_Contract):
    hypotheses: Annotated[tuple[Hypothesis, ...], Field(min_length=1, max_length=8)]
    forecast_at: AwareDatetime

    @field_validator("forecast_at")
    @classmethod
    def canonical_time(cls, value: datetime) -> datetime:
        return _utc(value)


def _forecast_bundle(
    mission: Mission,
    baseline_name: str,
    baseline: tuple[CaseProbability, ...],
    dataset_sha256: str,
    saved: _SavedSynthesis,
) -> FrozenForecastBundle:
    return FrozenForecastBundle(
        tenant_id=mission.tenant_id,
        mission_id=mission.mission_id,
        cutoff=mission.cutoff,
        forecast_at=saved.forecast_at,
        dataset_sha256=dataset_sha256,
        baseline_name=baseline_name,
        baseline=baseline,
        candidates=tuple(
            CandidateForecast(
                candidate_id=h.hypothesis_id,
                predictions=tuple(
                    CaseProbability(case_id=p.case_id, probability=h.probability) for p in baseline
                ),
            )
            for h in saved.hypotheses
        ),
    )


class _SavedExperiment(_Contract):
    forecast_sha256: Digest
    outcomes_sha256: Digest
    baseline_name: Identifier
    results: Annotated[tuple[CandidateResult, ...], Field(min_length=1, max_length=8)]


class _PhaseClock:
    def __init__(self, clock: Callable[[], datetime]):
        self.clock = clock
        self.previous: datetime | None = None

    def now(self) -> datetime:
        current = _utc(self.clock())
        if self.previous is not None and current < self.previous:
            raise PhaseDenied("controller clock moved backwards")
        self.previous = current
        return current


def _utc_now() -> datetime:
    return datetime.now(UTC)


class PhasedController:
    """One prepare/freeze phase and one later resolve/score phase.

    Method calls never wait for outcomes, automatically retry, grant authority,
    or execute model output as code. Caller clocks and dataset provenance remain
    trusted laboratory inputs. Every write goes through the existing owners.
    """

    def __init__(
        self,
        ledger: PostgresLedger,
        book: PostgresForecastBook,
        sandbox: SandboxRunner,
        *,
        submission_authority: SubmissionAuthority,
        resolution_authority: ResolutionAuthority,
        scoring_authority: ScoringAuthority,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        if (
            type(ledger) is not PostgresLedger
            or type(book) is not PostgresForecastBook
            or ledger.config != book.config
            or ledger.schema != book.schema
            or type(submission_authority) is not SubmissionAuthority
            or type(resolution_authority) is not ResolutionAuthority
            or type(scoring_authority) is not ScoringAuthority
            or not isinstance(sandbox, SandboxRunner)
            or not callable(clock)
        ):
            raise PhaseDenied("identical explicit PostgreSQL owners and separated roles required")
        book.validate_authorities(
            submission_authority=submission_authority,
            resolution_authority=resolution_authority,
            scoring_authority=scoring_authority,
        )
        self.ledger = ledger
        self.book = book
        self.sandbox = sandbox
        self.submission = submission_authority
        self.resolution = resolution_authority
        self.scoring = scoring_authority
        self.clock = clock
        self.last_cognitive_input = ""

    @staticmethod
    def _grants(principals: Mapping[Capability, Principal]) -> dict[Capability, Principal]:
        if (
            not isinstance(principals, Mapping)
            or not 1 <= len(principals) <= len(Capability)
            or any(not isinstance(key, Capability) for key in principals)
        ):
            raise PolicyDenied("bounded typed principal mapping required")
        try:
            return {key: _validated(Principal, value) for key, value in principals.items()}
        except PhaseDenied:
            raise PolicyDenied("invalid principal contract") from None

    @staticmethod
    def _authorize(
        grants: Mapping[Capability, Principal],
        request: PreparationRequest,
        capability: Capability,
        clock: _PhaseClock,
    ) -> datetime:
        if capability not in grants:
            raise PolicyDenied("required phase capability missing")
        now = clock.now()
        authorize(grants[capability], request.mission, capability, now)
        return now

    def _history(self, request: PreparationRequest) -> list[Event]:
        return self.ledger.history(request.mission.tenant_id, request.mission.mission_id)

    def _register(self, request: PreparationRequest, definition: str) -> None:
        self.ledger.register(
            request.mission.tenant_id,
            request.mission.mission_id,
            definition,
            max_steps=request.mission.max_steps,
        )

    def _stage(self, request: PreparationRequest, stage: Stage, payload: dict[str, object]) -> None:
        history = self._history(request)
        for event in history:
            if event.stage == stage:
                if event.payload_json != canonical(payload):
                    raise PhaseDenied("stored application stage differs from expected data")
                return
        # A reserved synthesis already owns its charged slot. The canonical
        # append validates and consumes it; ensure_capacity correctly denies any
        # separate work while that reservation is pending.
        if stage != Stage.SYNTHESIZED:
            self.ledger.ensure_capacity(
                request.mission.tenant_id, request.mission.mission_id, stage.value.lower()
            )
        self.ledger.append(
            request.mission.tenant_id,
            request.mission.mission_id,
            stage.value.lower(),
            stage,
            payload,
        )

    @staticmethod
    def _sources(request: PreparationRequest) -> tuple[str, ...]:
        return tuple(sorted({item.source_sha256.lower() for item in request.observations}))

    @staticmethod
    def _start_payload(definition: str) -> dict[str, object]:
        return {
            "profile": "zero-day-phased-public-synthetic-v2-isolated-scout",
            "definition_sha256": definition,
            "adapter_id": "deterministic-local-v1",
        }

    def _scouted_payload(self, request: PreparationRequest) -> dict[str, object]:
        return {"count": len(request.observations), "sources": list(self._sources(request))}

    def _validate_prefix(self, request: PreparationRequest, definition: str) -> None:
        """Validate recorded preparation metadata without invoking Scout."""
        history = self._history(request)
        stages = {event.stage: event for event in history}
        if history and Stage.STARTED not in stages:
            raise PhaseDenied("stored mission prefix is missing")
        for stage, payload in (
            (Stage.STARTED, self._start_payload(definition)),
            (Stage.SCOUTED, self._scouted_payload(request)),
        ):
            if stage in stages and stages[stage].payload_json != canonical(payload):
                raise PhaseDenied("stored preparation prefix differs from current definition")

    @staticmethod
    def _available(request: PreparationRequest, now: datetime) -> None:
        if any(item.observed_at > now for item in request.observations):
            raise PhaseDenied("observations are not available at the trusted controller clock")

    def _prepare_prefix(
        self,
        request: PreparationRequest,
        definition: str,
        scout_sha256: str,
        grants: Mapping[Capability, Principal],
        clock: _PhaseClock,
    ) -> bool:
        self._validate_prefix(request, definition)
        self._stage(
            request,
            Stage.STARTED,
            self._start_payload(definition),
        )
        if any(event.stage == Stage.SCOUTED for event in self._history(request)):
            return True
        self.ledger.ensure_capacity(
            request.mission.tenant_id, request.mission.mission_id, "scouted"
        )
        try:
            now = self._authorize(grants, request, Capability.OBSERVE, clock)
            self._available(request, now)
        except (PolicyDenied, PhaseDenied):
            raise _ScoutAuthorityRejected from None
        if now >= request.mission.cutoff:
            return False
        try:
            selected = IsolatedScout(self.sandbox).select(
                request.mission,
                request.observations,
                dispatch=(grants[Capability.OBSERVE], clock.now),
                expected_worker_sha256=scout_sha256,
            )
        except SpecialistPreflightDenied:
            raise _ScoutPreflightRejected from None
        except PolicyDenied:
            self._failure(request, "dispatch_authority_denied", Outcome.FAILED)
            raise
        except (ValueError, TypeError, OSError):
            raise _ScoutExecutionRejected from None
        if selected != request.observations:
            raise _ScoutExecutionRejected
        try:
            now = self._authorize(grants, request, Capability.OBSERVE, clock)
            self._available(request, now)
        except (PolicyDenied, PhaseDenied):
            raise _ScoutAuthorityRejected from None
        if now >= request.mission.cutoff:
            return False
        try:
            worker_current = scout_worker_sha256()
        except OSError:
            raise _ScoutPreflightRejected from None
        if worker_current != scout_sha256:
            raise _ScoutPreflightRejected
        self._stage(
            request,
            Stage.SCOUTED,
            self._scouted_payload(request),
        )
        return True

    def _saved_synthesis(self, request: PreparationRequest) -> _SavedSynthesis | None:
        for event in self._history(request):
            if event.stage == Stage.SYNTHESIZED:
                saved = _SavedSynthesis.model_validate_json(event.payload_json)
                identifiers = {item.observation_id for item in request.observations}
                if (
                    len(saved.hypotheses) > request.mission.max_candidates
                    or len({h.hypothesis_id for h in saved.hypotheses}) != len(saved.hypotheses)
                    or any(not set(h.observation_ids) <= identifiers for h in saved.hypotheses)
                    or any(item.observed_at > saved.forecast_at for item in request.observations)
                ):
                    raise PhaseDenied("stored synthesis violates mission contract")
                return saved
        return None

    def _validate_saved_experiment(
        self,
        request: CompletionRequest,
        expected: FrozenForecastBundle,
    ) -> None:
        """Bind surviving checkpoint intent before any possible book repair write."""
        for event in self._history(request.preparation):
            if event.stage != Stage.EXPERIMENTED:
                continue
            try:
                saved = _SavedExperiment.model_validate_json(event.payload_json)
            except (ValueError, TypeError):
                raise PhaseDenied("invalid stored experiment payload") from None
            if (
                saved.forecast_sha256 != forecast_digest(expected)
                or saved.outcomes_sha256 != outcome_digest(request.outcomes)
                or saved.baseline_name != expected.baseline_name
                or tuple(item.hypothesis_id for item in saved.results)
                != tuple(candidate.candidate_id for candidate in expected.candidates)
                or any(item.summary.count != len(expected.baseline) for item in saved.results)
            ):
                raise PhaseDenied("stored experiment differs from the supplied resolution")

    @staticmethod
    def _bundle(request: PreparationRequest, saved: _SavedSynthesis) -> FrozenForecastBundle:
        return _forecast_bundle(
            request.mission, request.baseline_name, request.baseline, request.dataset_sha256, saved
        )

    def _frozen(self, request: PreparationRequest, expected: FrozenForecastBundle) -> str | None:
        try:
            stored = self.book.frozen(
                request.mission.tenant_id, request.mission.mission_id, authority=self.submission
            )
        except ForecastBookMissing:
            return None
        if stored != expected or forecast_digest(stored) != forecast_digest(expected):
            raise PhaseDenied("stored forecast differs from prepared candidates")
        return forecast_digest(stored)

    def _failure(self, request: PreparationRequest, reason: str, outcome: Outcome) -> None:
        tenant, identity = request.mission.tenant_id, request.mission.mission_id
        if self.ledger.has_pending(tenant, identity):
            self.ledger.finalize_pending_failure(tenant, identity, reason)
            return
        history = self._history(request)
        if history and history[-1].stage not in {
            Stage.HELD,
            Stage.NO_DISCOVERY,
            Stage.FAILED,
            Stage.UNKNOWN,
        }:
            try:
                self.ledger.append(
                    tenant,
                    identity,
                    "failed",
                    Stage.FAILED,
                    {"reason": reason, "outcome": outcome.value},
                )
            except BudgetExhausted:
                # Exhausted history is retained; no additional work is authorized.
                return

    def _recorded_failure(self, request: PreparationRequest) -> tuple[Outcome, str] | None:
        history = self._history(request)
        if not history or history[-1].stage not in {Stage.FAILED, Stage.UNKNOWN}:
            return None
        payload = json.loads(history[-1].payload_json)
        reason = payload.get("reason")
        default_outcome = (
            "HELD"
            if reason in {"sandbox_unavailable", "startup_proof_failed", "freeze_deadline_missed"}
            else history[-1].stage.value
        )
        outcome = payload.get("outcome", default_outcome)
        if (
            type(reason) is not str
            or not 1 <= len(reason) <= 4096
            or outcome not in {"HELD", "FAILED", "UNKNOWN"}
        ):
            raise PhaseDenied("invalid stored failure disposition")
        return Outcome(outcome), reason

    def _preparation_receipt(
        self,
        request: PreparationRequest,
        definition: str,
        status: Literal["FROZEN", "HELD", "FAILED"],
        reason: str,
        digest: str | None = None,
    ) -> PreparationReceipt:
        history = self._history(request)
        return PreparationReceipt(
            status=status,
            reason=reason,
            tenant_id=request.mission.tenant_id,
            mission_id=request.mission.mission_id,
            definition_sha256=definition,
            forecast_sha256=digest,
            stage_history=tuple(e.stage.value for e in history),
            ledger_head_sha256=history[-1].sha256 if history else None,
        )

    def prepare(
        self, request: PreparationRequest, *, principals: Mapping[Capability, Principal]
    ) -> PreparationReceipt:
        request = _preparation(request)
        grants, clock = self._grants(principals), _PhaseClock(self.clock)
        for capability in (Capability.OBSERVE, Capability.SYNTHESIZE, Capability.EXPERIMENT):
            self._authorize(grants, request, capability, clock)
        self._available(request, clock.now())
        scout_sha256 = scout_worker_sha256()
        definition = _preparation_digest(request, scout_sha256)
        tenant, identity = request.mission.tenant_id, request.mission.mission_id
        with self.ledger.exclusive(tenant, identity):
            self._register(request, definition)
            self._validate_prefix(request, definition)
            if self.ledger.has_pending(tenant, identity):
                self._failure(request, "abandoned_execution", Outcome.FAILED)
            failure = self._recorded_failure(request)
            if failure:
                return self._preparation_receipt(
                    request,
                    definition,
                    "HELD" if failure[0] == Outcome.HELD else "FAILED",
                    failure[1],
                )
            saved = self._saved_synthesis(request)
            if saved is None and clock.now() > request.mission.cutoff:
                if self._history(request):
                    self._failure(request, "freeze_deadline_missed", Outcome.HELD)
                return self._preparation_receipt(
                    request, definition, "HELD", "freeze_deadline_missed"
                )
            try:
                if not self._prepare_prefix(request, definition, scout_sha256, grants, clock):
                    self._failure(request, "freeze_deadline_missed", Outcome.HELD)
                    return self._preparation_receipt(
                        request, definition, "HELD", "freeze_deadline_missed"
                    )
                if saved is None:
                    now = self._authorize(grants, request, Capability.SYNTHESIZE, clock)
                    if now > _utc(request.mission.cutoff):
                        self._failure(request, "freeze_deadline_missed", Outcome.HELD)
                        return self._preparation_receipt(
                            request, definition, "HELD", "freeze_deadline_missed"
                        )
                    self.ledger.reserve_execution(
                        tenant, identity, "synthesized", Stage.SYNTHESIZED
                    )
                    try:
                        now = self._authorize(grants, request, Capability.SYNTHESIZE, clock)
                        self._available(request, now)
                    except (PolicyDenied, PhaseDenied):
                        self._failure(request, "dispatch_authority_denied", Outcome.FAILED)
                        raise
                    if now > request.mission.cutoff:
                        self._failure(request, "freeze_deadline_missed", Outcome.HELD)
                        return self._preparation_receipt(
                            request, definition, "HELD", "freeze_deadline_missed"
                        )
                    service = IsolatedSynthesizer(
                        self.sandbox,
                        dispatch=(grants[Capability.SYNTHESIZE], clock.now),
                    )
                    try:
                        hypotheses = service.synthesize(request.mission, request.observations)
                    except PolicyDenied:
                        self._failure(request, "dispatch_authority_denied", Outcome.FAILED)
                        raise
                    except (ValueError, TypeError):
                        self._failure(request, "execution_rejected", Outcome.FAILED)
                        return self._preparation_receipt(
                            request, definition, "FAILED", "execution_rejected"
                        )
                    finally:
                        self.last_cognitive_input = service.last_input
                    saved = _SavedSynthesis(hypotheses=hypotheses, forecast_at=clock.now())
                    if saved.forecast_at > _utc(request.mission.cutoff):
                        self._failure(request, "freeze_deadline_missed", Outcome.HELD)
                        return self._preparation_receipt(
                            request, definition, "HELD", "freeze_deadline_missed"
                        )
                    self._stage(request, Stage.SYNTHESIZED, saved.model_dump(mode="json"))
                if saved.forecast_at > _utc(request.mission.cutoff):
                    self._failure(request, "freeze_deadline_missed", Outcome.HELD)
                    return self._preparation_receipt(
                        request, definition, "HELD", "freeze_deadline_missed"
                    )
                expected = self._bundle(request, saved)
                digest = self._frozen(request, expected)
                if digest is None:
                    now = self._authorize(grants, request, Capability.EXPERIMENT, clock)
                    if now > expected.cutoff:
                        self._failure(request, "freeze_deadline_missed", Outcome.HELD)
                        return self._preparation_receipt(
                            request, definition, "HELD", "freeze_deadline_missed"
                        )
                    digest = self.book.submit(expected, authority=self.submission, now=now)
                    if self._frozen(request, expected) != digest:
                        raise PhaseDenied("freeze confirmation differs from expected data")
                return self._preparation_receipt(
                    request, definition, "FROZEN", "immutable_forecast_available", digest
                )
            except (ScoutStartupProofFailed, StartupProofFailed):
                self._failure(request, "startup_proof_failed", Outcome.HELD)
                return self._preparation_receipt(
                    request, definition, "HELD", "startup_proof_failed"
                )
            except SandboxUnavailable:
                self._failure(request, "sandbox_unavailable", Outcome.HELD)
                return self._preparation_receipt(request, definition, "HELD", "sandbox_unavailable")
            except SandboxViolation:
                self._failure(request, "execution_rejected", Outcome.FAILED)
                return self._preparation_receipt(
                    request, definition, "FAILED", "execution_rejected"
                )
            except _ScoutPreflightRejected:
                self._failure(request, "scout_preflight_denied", Outcome.FAILED)
                return self._preparation_receipt(
                    request, definition, "FAILED", "scout_preflight_denied"
                )
            except _ScoutExecutionRejected:
                self._failure(request, "execution_rejected", Outcome.FAILED)
                return self._preparation_receipt(
                    request, definition, "FAILED", "execution_rejected"
                )
            except _ScoutAuthorityRejected:
                self._failure(request, "scout_authority_denied", Outcome.FAILED)
                return self._preparation_receipt(
                    request, definition, "FAILED", "scout_authority_denied"
                )
            except BudgetExhausted:
                return self._preparation_receipt(request, definition, "FAILED", "budget_exhausted")

    def _packet(
        self,
        request: PreparationRequest,
        definition: str,
        outcome: Outcome,
        reason: str,
        *,
        receipt: LaboratoryScoreReceipt | None = None,
        results: tuple[CandidateResult, ...] = (),
        concerns: tuple[str, ...] = (),
    ) -> PhasedIntelligencePacket:
        history = self._history(request)
        saved = self._saved_synthesis(request)
        return PhasedIntelligencePacket(
            tenant_id=request.mission.tenant_id,
            mission_id=request.mission.mission_id,
            outcome=outcome,
            reason=reason,
            baseline_id=request.baseline_name,
            **_packet_build(),
            definition_sha256=definition,
            source_sha256=self._sources(request),
            forecast_sha256=receipt.forecast_sha256 if receipt else None,
            outcomes_sha256=receipt.outcomes_sha256 if receipt else None,
            observations_count=len(request.observations)
            if any(e.stage == Stage.SCOUTED for e in history)
            else 0,
            hypotheses_count=len(saved.hypotheses) if saved else 0,
            evaluations=results,
            concerns=concerns,
            stage_history=tuple(e.stage.value for e in history),
            ledger_head_sha256=history[-1].sha256 if history else None,
        )

    def complete(
        self, request: CompletionRequest, *, principals: Mapping[Capability, Principal]
    ) -> PhasedIntelligencePacket:
        request = _validated(CompletionRequest, request)
        preparation = _preparation(request.preparation)
        grants, clock = self._grants(principals), _PhaseClock(self.clock)
        for capability in (Capability.EXPERIMENT, Capability.CHALLENGE, Capability.ARBITRATE):
            self._authorize(grants, preparation, capability, clock)
        definition = preparation_digest(preparation)
        tenant, identity = preparation.mission.tenant_id, preparation.mission.mission_id
        with self.ledger.exclusive(tenant, identity):
            try:
                return self._complete_locked(request, preparation, definition, grants, clock)
            except BudgetExhausted:
                return self._packet(preparation, definition, Outcome.FAILED, "budget_exhausted")

    def _complete_locked(
        self,
        request: CompletionRequest,
        preparation: PreparationRequest,
        definition: str,
        grants: Mapping[Capability, Principal],
        clock: _PhaseClock,
    ) -> PhasedIntelligencePacket:
        tenant, identity = preparation.mission.tenant_id, preparation.mission.mission_id
        self._register(preparation, definition)
        self._validate_prefix(preparation, definition)
        if self.ledger.has_pending(tenant, identity):
            self._failure(preparation, "abandoned_execution", Outcome.FAILED)
        failure = self._recorded_failure(preparation)
        if failure:
            return self._packet(preparation, definition, *failure)
        saved = self._saved_synthesis(preparation)
        if saved is None:
            return self._packet(preparation, definition, Outcome.HELD, "not_prepared")
        if saved.forecast_at > _utc(preparation.mission.cutoff):
            return self._packet(preparation, definition, Outcome.HELD, "freeze_deadline_missed")
        expected = self._bundle(preparation, saved)
        digest = self._frozen(preparation, expected)
        if digest is None:
            return self._packet(preparation, definition, Outcome.HELD, "freeze_missing")
        if (
            request.outcomes.tenant_id != tenant
            or request.outcomes.mission_id != identity
            or request.outcomes.forecast_sha256 != digest
        ):
            # Do not let this controller's retained book authority commit a
            # different mission's otherwise valid resolution before a later
            # receipt check notices the mismatch.
            raise PhaseDenied("resolution scope differs from the prepared mission")
        self._validate_saved_experiment(request, expected)
        # This admission MUST precede cached terminal replay: a changed
        # resolution cannot borrow a prior result's successful disposition.
        self.ledger.ensure_capacity(tenant, identity, "experimented")
        now = self._authorize(grants, preparation, Capability.EXPERIMENT, clock)
        resolved_digest = self.book.resolve(request.outcomes, authority=self.resolution, now=now)
        self._authorize(grants, preparation, Capability.EXPERIMENT, clock)
        receipt = self.book.score(tenant, identity, authority=self.scoring)
        if (
            receipt.forecast_sha256 != digest
            or resolved_digest != outcome_digest(request.outcomes)
            or receipt.outcomes_sha256 != resolved_digest
            or receipt.baseline_name != preparation.baseline_name
            or receipt.tenant_id != tenant
            or receipt.mission_id != identity
        ):
            raise PhaseDenied("score receipt does not bind the current request")
        results = _candidate_results(receipt)
        self._stage(
            preparation,
            Stage.EXPERIMENTED,
            {
                "forecast_sha256": digest,
                "outcomes_sha256": resolved_digest,
                "baseline_name": receipt.baseline_name,
                "results": [r.model_dump(mode="json") for r in results],
            },
        )
        self.ledger.ensure_capacity(tenant, identity, "challenged")
        self._authorize(grants, preparation, Capability.CHALLENGE, clock)
        try:
            challenges = IsolatedAdversary(self.sandbox).challenge(
                preparation.mission,
                results,
                principal=grants[Capability.CHALLENGE],
                clock=clock.now,
            )
        except (SandboxUnavailable, AdversaryStartupProofFailed):
            # The committed resolution and EXPERIMENTED stage remain available
            # for exact retry. No CHALLENGED or terminal stage is fabricated.
            return self._packet(
                preparation, definition, Outcome.HELD, "challenge_sandbox_unavailable",
                receipt=receipt, results=results,
            )
        except (SandboxViolation, PrimitiveError, ValueError, TypeError):
            # An invalid worker result never advances CHALLENGED. Retain the
            # committed score and permit only exact input replay after repair.
            return self._packet(
                preparation, definition, Outcome.HELD, "challenge_execution_rejected",
                receipt=receipt, results=results,
            )
        self._authorize(grants, preparation, Capability.CHALLENGE, clock)
        self._stage(preparation, Stage.CHALLENGED, challenges.model_dump(mode="json"))
        self.ledger.ensure_capacity(tenant, identity, "arbitrated")
        self._authorize(grants, preparation, Capability.ARBITRATE, clock)
        disposition = arbitrate(results, challenges)
        self._stage(preparation, Stage.ARBITRATED, disposition.model_dump(mode="json"))
        self._stage(preparation, Stage(disposition.outcome.value), {"certification": "HELD"})
        return self._packet(
            preparation,
            definition,
            disposition.outcome,
            disposition.reason,
            receipt=receipt,
            results=results,
            concerns=challenges.concerns,
        )
