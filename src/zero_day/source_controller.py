"""Prepare-only, recoverable source-bound missions in an explicitly owned laboratory."""

import hashlib
from collections.abc import Mapping
from typing import Annotated, Literal, Self

import psycopg
from pydantic import Field, field_validator, model_validator

from zero_day.contracts import Identifier, Mission, StrictModel
from zero_day.durable_source_gate import AdmissionMissing, DurableAdmission, DurableSourceGate
from zero_day.evidence import Digest
from zero_day.forecast_book import MAX_CASES, CaseProbability, FrozenForecastBundle, forecast_digest
from zero_day.isolated_scout import IsolatedScout, scout_worker_sha256
from zero_day.isolated_synthesis import IsolatedSynthesizer
from zero_day.isolation import SandboxRunner
from zero_day.ledger import (
    MAX_PAYLOAD_BYTES,
    Event,
    LedgerConnection,
    Stage,
    _identifier,
    canonical,
)
from zero_day.phased_controller import (
    MAX_PREPARATION_BYTES,
    PhasedController,
    PhaseDenied,
    _forecast_bundle,
    _packet_build,
    _PacketBuild,
    _PhaseClock,
    _SavedSynthesis,
    _utc,
    _validated,
)
from zero_day.policy import Capability, PolicyDenied, Principal, authorize
from zero_day.postgres import PostgresLedger, PostgresUnavailable, _LedgerSQL
from zero_day.source_gate import SourceManifest


class _Version3(StrictModel):
    format_version: Literal[3] = 3

    @field_validator("format_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int or value != 3:
            raise ValueError("source preparation requires format version 3")
        return value


class SourcePreparationRequest(_Version3):
    format_version: Literal[3]
    mission: Mission
    manifest: SourceManifest
    baseline_name: Identifier
    baseline: Annotated[tuple[CaseProbability, ...], Field(min_length=1, max_length=MAX_CASES)]
    synthetic: Literal[True] = True

    @field_validator("mission")
    @classmethod
    def normalize_mission(cls, value: Mission) -> Mission:
        mission = _validated(Mission, value)
        return mission.model_copy(update={"cutoff": _utc(mission.cutoff)})

    @field_validator("synthetic", mode="before")
    @classmethod
    def public_synthetic(cls, value: object) -> object:
        if value is not True:
            raise ValueError("exact public synthetic marker required")
        return value

    @model_validator(mode="after")
    def source_sample(self) -> Self:
        ids = tuple(p.case_id for p in self.baseline)
        if (
            ids != tuple(sorted(set(ids)))
            or self.manifest.refs[0].tenant_id != self.mission.tenant_id
        ):
            raise ValueError("ordered unique baseline and matching source tenant required")
        return self


def source_preparation_digest(request: SourcePreparationRequest) -> str:
    return _definition(_validated(SourcePreparationRequest, request), _packet_build())


def _definition(
    value: SourcePreparationRequest, build: _PacketBuild, scout_sha256: str | None = None,
    *, legacy: bool = False,
) -> str:
    payload = value.model_dump(mode="json")
    if len(canonical(payload).encode()) > MAX_PREPARATION_BYTES:
        raise PhaseDenied("source preparation exceeds capacity")
    data = {
        "profile": "zero-day-phased-public-synthetic-v3",
        "adapter": "deterministic-local-v1",
        "backend": "postgresql-laboratory",
        "runtime": build["runtime_id"],
        "code_sha256": build["code_sha256"],
        "primitive_registry_sha256": build["primitive_registry_sha256"],
        "preparation": payload,
    }
    if not legacy:
        data["source_scout_worker_sha256"] = (
            scout_worker_sha256() if scout_sha256 is None else scout_sha256
        )
    return hashlib.sha256(canonical(data).encode()).hexdigest()


class _Checkpoint(_Version3):
    definition_sha256: Digest
    manifest_sha256: Digest
    forecast_sha256: Digest
    admission_sha256: Digest
    synthesis: _SavedSynthesis


class SourcePreparationReceipt(_Version3):
    status: Literal["FROZEN"] = "FROZEN"
    definition_sha256: Digest
    checkpoint_sha256: Digest
    admission: DurableAdmission
    certification: Literal["HELD"] = "HELD"
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"


def _prefix_payloads(
    request: SourcePreparationRequest, definition: str
) -> tuple[dict[str, object], dict[str, object]]:
    return (
        {"format_version": 3, "definition_sha256": definition},
        {
            "format_version": 3,
            "manifest_sha256": request.manifest.sha256(),
            "observations": [r.observation_sha256 for r in request.manifest.refs],
        },
    )


def _forecast(request: SourcePreparationRequest, saved: _SavedSynthesis) -> FrozenForecastBundle:
    allowed = {r.observation_id for r in request.manifest.refs}
    ids = [h.hypothesis_id for h in saved.hypotheses]
    if (
        len(ids) > request.mission.max_candidates
        or len(ids) != len(set(ids))
        or any(not set(h.observation_ids) <= allowed for h in saved.hypotheses)
    ):
        raise PhaseDenied("synthesis exceeds the mission budget or source identity set")
    return _forecast_bundle(
        request.mission, request.baseline_name, request.baseline, request.manifest.sha256(), saved
    )


def _validate_checkpoint(
    request: SourcePreparationRequest, definition: str, event: Event, admission: DurableAdmission
) -> None:
    saved = _Checkpoint.model_validate_json(event.payload_json)
    expected = _forecast(request, saved.synthesis)
    if (
        event.event_id != "synthesized"
        or canonical(saved.model_dump(mode="json")) != event.payload_json
        or saved.definition_sha256 != definition
        or saved.manifest_sha256 != request.manifest.sha256()
        or saved.admission_sha256 != admission.admission_sha256
        or saved.forecast_sha256 != forecast_digest(expected)
        or expected.model_dump_json() != admission.forecast.model_dump_json()
        or admission.receipt.manifest.model_dump_json()
        != request.manifest.model_dump_json()
    ):
        raise PhaseDenied("durable source preparation differs from the mission checkpoint")


class SourceController:
    def __init__(
        self, ledger: PostgresLedger, admissions: DurableSourceGate, sandbox: SandboxRunner
    ):
        if (
            type(ledger) is not PostgresLedger
            or type(admissions) is not DurableSourceGate
            or type(sandbox) is not SandboxRunner
            or ledger.config != admissions._evidence.config
            or ledger.schema != admissions.scope.schema_name
        ):
            raise PhaseDenied("one owned PostgreSQL scope and the real sandbox are required")
        admissions._gate._authorize()
        self._ledger, self._admissions, self._sandbox = ledger, admissions, sandbox

    def _inputs(
        self,
        request: SourcePreparationRequest,
        principals: Mapping[Capability, Principal],
        *,
        historical: bool,
    ) -> tuple[SourcePreparationRequest, str, dict[Capability, Principal], _PhaseClock, str]:
        self._admissions._gate._authorize()
        request = _validated(SourcePreparationRequest, request)
        if request.manifest.refs[0].scope != self._admissions.scope:
            raise PhaseDenied("source manifest belongs to a different evidence owner")
        grants = PhasedController._grants(principals)
        clock = _PhaseClock(self._admissions._gate._now)
        needed = (
            (Capability.OBSERVE,)
            if historical
            else (Capability.OBSERVE, Capability.SYNTHESIZE, Capability.EXPERIMENT)
        )
        for cap in needed:
            if cap not in grants:
                raise PolicyDenied("required preparation capability missing")
            authorize(grants[cap], request.mission, cap, clock.now())
        scout_sha256 = scout_worker_sha256()
        definition = _definition(request, _packet_build(), scout_sha256)
        return request, definition, grants, clock, scout_sha256

    def _state(
        self, db: LedgerConnection, request: SourcePreparationRequest, definition: str
    ) -> tuple[list[Event], list[tuple[str, Stage]]]:
        t, m = request.mission.tenant_id, request.mission.mission_id
        header = self._ledger._header(db, t, m)
        if header is None or header[:2] != (definition, request.mission.max_steps):
            raise PhaseDenied("source mission definition missing or different")
        events = self._ledger._history(db, t, m)
        pending = self._ledger._pending(db, t, m)
        stages = [e.stage for e in events]
        prefix = [Stage.STARTED, Stage.SCOUTED, Stage.SYNTHESIZED]
        if stages == [Stage.STARTED, Stage.SCOUTED, Stage.FAILED]:
            raise PhaseDenied("source synthesis attempt already failed")
        terminal = len(stages) == 7 and stages[3:] in (
            [Stage.EXPERIMENTED, Stage.CHALLENGED, Stage.ARBITRATED, Stage.HELD],
            [Stage.EXPERIMENTED, Stage.CHALLENGED, Stage.ARBITRATED, Stage.NO_DISCOVERY],
        )
        if stages[:3] != prefix[: len(stages)] or (len(events) > 3 and not terminal):
            raise PhaseDenied("invalid source preparation checkpoint order")
        for event, payload in zip(events[:2], _prefix_payloads(request, definition), strict=False):
            if (
                event.payload_json != canonical(payload)
                or event.event_id != event.stage.value.lower()
            ):
                raise PhaseDenied("stored source preparation prefix differs")
        if pending and (len(events) != 2 or pending != [("synthesized", Stage.SYNTHESIZED)]):
            raise PhaseDenied("invalid source synthesis reservation")
        return events, pending

    def _recover(
        self,
        request: SourcePreparationRequest,
        definition: str,
        *,
        current: bool,
        grants: dict[Capability, Principal],
        clock: _PhaseClock,
    ) -> tuple[list[Event], bool, SourcePreparationReceipt | None]:
        gate = self._admissions
        t, m = request.mission.tenant_id, request.mission.mission_id
        with self._ledger.config.connect() as db:
            gate._evidence._lock_tenant(db, t)
            try:
                admission = gate._read_pair(db, t, m)
            except AdmissionMissing:
                if gate._book._load(db, t, m, include_outcomes=False) is not None:
                    raise PhaseDenied("occupied forecast has no source mission admission") from None
                admission = None
            events, pending = self._state(_LedgerSQL(db, self._ledger.schema), request, definition)
            if len(events) < 3:
                if admission is not None:
                    raise PhaseDenied("standalone admission has no source mission checkpoint")
                return events, bool(pending), None
            if admission is None:
                raise PhaseDenied("source checkpoint has no durable forecast and admission")
            cap = Capability.EXPERIMENT if current else Capability.OBSERVE
            event = events[2]
            _validate_checkpoint(request, definition, event, admission)
            if len(events) == 7:
                from zero_day.source_completion import _read_tail

                authorize(grants[cap], request.mission, cap, clock.now())
                _read_tail(events, definition, admission)
            if current:
                live, _ = gate._current_locked(db, t, m)
                if live.admission.model_dump_json() != admission.model_dump_json():
                    raise PhaseDenied("current source admission differs")
            authorize(grants[cap], request.mission, cap, clock.now())
            return (
                events,
                False,
                SourcePreparationReceipt(
                    definition_sha256=definition,
                    checkpoint_sha256=event.sha256,
                    admission=admission,
                ),
            )

    def historical(
        self, request: SourcePreparationRequest, *, principals: Mapping[Capability, Principal]
    ) -> SourcePreparationReceipt:
        """Read the original joint decision with a fresh read grant, including after retraction."""
        request, definition, grants, clock, _ = self._inputs(
            request, principals, historical=True
        )
        with self._ledger.exclusive(request.mission.tenant_id, request.mission.mission_id):
            _, _, receipt = self._recover(
                request, definition, current=False, grants=grants, clock=clock
            )
            if receipt is None:
                raise PhaseDenied("source preparation has not committed")
            return receipt

    def prepare(
        self, request: SourcePreparationRequest, *, principals: Mapping[Capability, Principal]
    ) -> SourcePreparationReceipt:
        request, definition, grants, clock, scout_sha256 = self._inputs(
            request, principals, historical=False
        )
        mission = request.mission
        t, m = mission.tenant_id, mission.mission_id
        gate = self._admissions
        with self._ledger.exclusive(t, m):
            self._ledger.register(t, m, definition, max_steps=mission.max_steps)
            events, pending, receipt = self._recover(
                request, definition, current=True, grants=grants, clock=clock
            )
            if receipt is not None:
                return receipt
            if pending:
                self._ledger.finalize_pending_failure(t, m, "abandoned_source_synthesis")
                raise PhaseDenied("abandoned source synthesis cannot be dispatched again")
            now = clock.now()
            authorize(grants[Capability.OBSERVE], mission, Capability.OBSERVE, now)
            if now > mission.cutoff:
                raise PhaseDenied("source freeze deadline expired")
            start, scouted = _prefix_payloads(request, definition)
            if not events:
                self._ledger.append(t, m, "started", Stage.STARTED, start)
            self._ledger.ensure_capacity(t, m, "scouted")
            with self._ledger.config.connect() as db:
                memory, _, _, _ = gate._evidence._load(db, t)
                observations = gate._gate._observations(memory, request.manifest, t)
            now = clock.now()
            authorize(grants[Capability.OBSERVE], mission, Capability.OBSERVE, now)
            if now > mission.cutoff or any(o.observed_at > now for o in observations):
                raise PhaseDenied("source observations unavailable at Scout decision")
            if len(events) < 2:
                selected = IsolatedScout(self._sandbox).select(
                    mission, observations,
                    dispatch=(grants[Capability.OBSERVE], clock.now),
                    expected_worker_sha256=scout_sha256,
                )
                if selected != observations:
                    raise PhaseDenied("Scout changed the declared source sample")
                now = clock.now()
                authorize(grants[Capability.OBSERVE], mission, Capability.OBSERVE, now)
                if now >= mission.cutoff or any(o.observed_at > now for o in observations):
                    raise PhaseDenied("source observations unavailable after Scout dispatch")
                # The evidence load holds the tenant's transaction lock. Retraction
                # must serialize with the stage write, rather than slipping between
                # a freshness check and a second ledger transaction.
                with self._ledger.config.connect() as db:
                    memory, _, _, _ = gate._evidence._load(db, t)
                    current = gate._gate._observations(memory, request.manifest, t)
                    if current != observations or scout_worker_sha256() != scout_sha256:
                        raise PhaseDenied("Scout source or worker changed before stage append")
                    now = clock.now()
                    authorize(grants[Capability.OBSERVE], mission, Capability.OBSERVE, now)
                    if now >= mission.cutoff or any(o.observed_at > now for o in observations):
                        raise PhaseDenied(
                            "source observations unavailable before Scout stage append"
                        )
                    _identifier("scouted")
                    encoded = canonical(scouted)
                    if len(encoded.encode()) > MAX_PAYLOAD_BYTES:
                        raise ValueError("event payload exceeds 1 MiB")
                    self._ledger._append(
                        _LedgerSQL(db, self._ledger.schema), t, m,
                        "scouted", Stage.SCOUTED, encoded,
                    )
            now = clock.now()
            authorize(grants[Capability.SYNTHESIZE], mission, Capability.SYNTHESIZE, now)
            if now > mission.cutoff:
                raise PhaseDenied("source synthesis deadline expired")
            self._ledger.reserve_execution(t, m, "synthesized", Stage.SYNTHESIZED)
            grant = grants[Capability.SYNTHESIZE]
            now = clock.now()
            authorize(grant, mission, Capability.SYNTHESIZE, now)
            if now > mission.cutoff:
                raise PhaseDenied("source synthesis deadline expired before startup")
            hypotheses = IsolatedSynthesizer(self._sandbox)._synthesize(
                mission, observations, dispatch=(grant, clock.now)
            )
            saved = _validated(
                _SavedSynthesis, _SavedSynthesis(hypotheses=hypotheses, forecast_at=clock.now())
            )
            return self._commit(request, definition, saved, grants[Capability.EXPERIMENT], clock)

    def _commit(
        self,
        request: SourcePreparationRequest,
        definition: str,
        saved: _SavedSynthesis,
        grant: Principal,
        clock: _PhaseClock,
    ) -> SourcePreparationReceipt:
        gate = self._admissions
        frozen, manifest = gate._gate._request(_forecast(request, saved), request.manifest)
        t, m = frozen.tenant_id, frozen.mission_id
        try:
            with self._ledger.config.connect() as db:
                snapshot = gate._eligible_locked(db, frozen, manifest)
                gate._lock_inventory(db, t)
                adapter = _LedgerSQL(db, self._ledger.schema)
                prefix, pending = self._state(adapter, request, definition)
                if len(prefix) != 2 or pending != [("synthesized", Stage.SYNTHESIZED)]:
                    raise PhaseDenied("source synthesis lost its charged reservation")
                plan = gate._plan_locked(db, frozen, manifest, snapshot)
                if clock.previous is not None and plan.receipt.admitted_at < clock.previous:
                    raise PhaseDenied("source admission clock moved backwards")
                authorize(grant, request.mission, Capability.EXPERIMENT, plan.receipt.admitted_at)
                checkpoint = _Checkpoint(
                    definition_sha256=definition,
                    manifest_sha256=manifest.sha256(),
                    forecast_sha256=plan.receipt.forecast_sha256,
                    admission_sha256=plan.digest,
                    synthesis=saved,
                )
                encoded = canonical(checkpoint.model_dump(mode="json"))
                if len(encoded.encode()) > 1_048_576:
                    raise PhaseDenied("source checkpoint exceeds ledger payload capacity")
                gate._write_locked(db, plan)
                if self._state(adapter, request, definition) != (prefix, pending):
                    raise PhaseDenied("source mission changed during forecast admission")
                event = self._ledger._append(
                    adapter, t, m, "synthesized", Stage.SYNTHESIZED, encoded
                )
                admission = gate._confirm_locked(db, plan)
                final, pending = self._state(adapter, request, definition)
                if final != [*prefix, event] or event.payload_json != encoded or pending:
                    raise PhaseDenied("source mission checkpoint was not confirmed")
                receipt = SourcePreparationReceipt(
                    definition_sha256=definition,
                    checkpoint_sha256=event.sha256,
                    admission=admission,
                )
            return receipt
        except psycopg.Error as exc:
            raise PostgresUnavailable("source preparation unavailable or uncertain") from exc
