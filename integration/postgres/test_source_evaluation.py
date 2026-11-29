"""Guarded evaluation on fresh fixture-owned synthetic sources and outcomes."""

import hashlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql

from zero_day.durable_source_gate import AdmissionMissing, DurableSourceGate
from zero_day.evidence import EvidenceAuthority, EvidenceDenied
from zero_day.forecast_book import (
    CandidateForecast,
    CaseProbability,
    ForecastBookConflict,
    ForecastBookDenied,
    FrozenForecastBundle,
    OutcomeBundle,
    ResolutionAuthority,
    ResolvedOutcome,
    ScoringAuthority,
    SubmissionAuthority,
    forecast_digest,
    outcome_digest,
    score_frozen,
)
from zero_day.postgres import PostgresUnavailable
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.source_evaluation import SourceEvaluator
from zero_day.source_gate import ObservationRef, SourceGateDenied, SourceManifest
from zero_day.source_import import SourceImporter

NOW = datetime(2026, 11, 29, 15, 0, 0, 789123, tzinfo=UTC)
RAW = (
    b'{"format_version":1,"synthetic":true,"statement":"x","value":0.8,"baseline_probability":0.5}'
)


@pytest.fixture
def lab(pg_config):
    schema = "genesis_" + uuid4().hex
    ea, sa, ra, sc = (
        EvidenceAuthority(),
        SubmissionAuthority(),
        ResolutionAuthority(),
        ScoringAuthority(),
    )
    evidence = PostgresEvidenceLedger(pg_config, schema=schema, authority=ea)
    book = PostgresForecastBook(
        pg_config,
        schema=schema,
        submission_authority=sa,
        resolution_authority=ra,
        scoring_authority=sc,
    )
    clock = [NOW]
    admissions = DurableSourceGate(
        evidence, book, evidence_authority=ea, submission_authority=sa, clock=lambda: clock[0]
    )
    binding = SourceImporter(evidence, clock=lambda: NOW).import_bound_bytes(
        "source", "t", "obs", RAW, hashlib.sha256(RAW).hexdigest(), authority=ea
    )
    manifest = SourceManifest(refs=(ObservationRef.from_binding(admissions.scope, binding),))
    sample = (
        CaseProbability(case_id="a", probability=0.5),
        CaseProbability(case_id="b", probability=0.3),
    )
    frozen = FrozenForecastBundle(
        tenant_id="t",
        mission_id="m",
        forecast_at=NOW,
        cutoff=NOW + timedelta(seconds=1),
        baseline_name="half",
        baseline=sample,
        candidates=(
            CandidateForecast(
                candidate_id="h",
                predictions=(
                    CaseProbability(case_id="a", probability=0.8),
                    CaseProbability(case_id="b", probability=0.4),
                ),
            ),
            CandidateForecast(candidate_id="comparison", predictions=sample),
        ),
        dataset_sha256=manifest.sha256(),
    )
    admission = admissions.submit(frozen, manifest)
    clock[0] = frozen.cutoff + timedelta(microseconds=1)
    outcomes = OutcomeBundle(
        tenant_id="t",
        mission_id="m",
        forecast_sha256=forecast_digest(frozen),
        outcomes=tuple(
            ResolvedOutcome(case_id=case.case_id, outcome=i, resolved_at=clock[0])
            for i, case in enumerate(sample)
        ),
    )
    evaluator = SourceEvaluator(admissions, resolution_authority=ra, scoring_authority=sc)
    return SimpleNamespace(
        schema=schema,
        config=pg_config,
        evidence=evidence,
        book=book,
        ea=ea,
        sa=sa,
        ra=ra,
        sc=sc,
        clock=clock,
        admissions=admissions,
        admission=admission,
        manifest=manifest,
        frozen=frozen,
        outcomes=outcomes,
        evaluator=evaluator,
    )


def unresolved(lab):
    with lab.config.connect() as db:
        assert lab.book._unresolved(db, "t", "m")
    assert lab.admissions.historical("t", "m") == lab.admission


def test_exact_score_under_one_snapshot_and_connection(lab, monkeypatch):
    lab.evidence.add_raw("other", "t", b"unrelated", authority=lab.ea)
    calls = []

    def trace(obj, name):
        original = getattr(obj, name)

        def watched(*args, **kw):
            connection = kw.get("connection", args[0] if args else None)
            calls.append((name, getattr(getattr(connection, "info", None), "backend_pid", None)))
            return original(*args, **kw)

        monkeypatch.setattr(obj, name, watched)

    for obj, name in [
        (lab.evidence, "_verified_rows"),
        (lab.evidence, "_replay"),
        (lab.book, "_unresolved"),
        (lab.admissions._gate, "_now"),
        (lab.book, "_resolve"),
        (lab.book, "_score"),
    ]:
        trace(obj, name)
    received = lab.evaluator.evaluate(lab.outcomes)
    assert [name for name, _ in calls] == [
        "_verified_rows",
        "_replay",
        "_unresolved",
        "_now",
        "_resolve",
        "_score",
        "_verified_rows",
    ]
    assert len({pid for _, pid in calls if pid is not None}) == 1
    assert (
        received.score
        == score_frozen(lab.frozen, lab.outcomes)
        == lab.book.score("t", "m", authority=lab.sc)
    )
    assert received.evaluation_head_seq == received.admission_head_seq + 1
    assert (
        received.evaluated_at == lab.clock[0]
        and received.admission_sha256 == lab.admission.admission_sha256
    )
    assert received.manifest_sha256 == lab.manifest.sha256()
    assert received.evaluation_head_sha256 != received.admission_head_sha256


@pytest.mark.parametrize(
    "field", ["tenant_id", "mission_id", "forecast_sha256", "sample", "future", "cutoff", "clock"]
)
def test_foreign_incomplete_or_mistimed_outcomes_refused(lab, field):
    outcomes = lab.outcomes
    if field == "clock":
        lab.clock[0] = lab.frozen.cutoff
    elif field == "sample":
        outcomes = outcomes.model_copy(update={"outcomes": outcomes.outcomes[:1]})
    elif field in ("future", "cutoff"):
        at = lab.frozen.cutoff if field == "cutoff" else lab.clock[0] + timedelta(microseconds=1)
        outcomes = outcomes.model_copy(
            update={
                "outcomes": tuple(
                    o.model_copy(update={"resolved_at": at}) for o in outcomes.outcomes
                )
            }
        )
    else:
        outcomes = outcomes.model_copy(
            update={field: "f" * 64 if field == "forecast_sha256" else "other"}
        )
    with pytest.raises((AdmissionMissing, ForecastBookDenied)):
        lab.evaluator.evaluate(outcomes)
    unresolved(lab)


def test_missing_admission_for_plain_forecast(lab):
    frozen = lab.frozen.model_copy(update={"mission_id": "plain"})
    digest = lab.book.submit(frozen, authority=lab.sa, now=NOW)
    with pytest.raises(AdmissionMissing):
        lab.evaluator.evaluate(
            lab.outcomes.model_copy(update={"mission_id": "plain", "forecast_sha256": digest})
        )


def test_lost_reply_and_plain_resolution_are_indistinguishable_for_recovery(lab, monkeypatch):
    original = type(lab.config).connect

    @contextmanager
    def lost(config):
        with original(config) as db:
            yield db
        raise psycopg.OperationalError("reply unavailable after commit")

    with monkeypatch.context() as patch:
        patch.setattr(type(lab.config), "connect", lost)
        with pytest.raises(PostgresUnavailable):
            lab.evaluator.evaluate(lab.outcomes)
    assert lab.book.resolve(lab.outcomes, authority=lab.ra, now=lab.clock[0]) == outcome_digest(
        lab.outcomes
    )
    with pytest.raises(ForecastBookConflict):
        lab.evaluator.evaluate(lab.outcomes)
    lab.evidence.retract("source", "t", authority=lab.ea)
    assert lab.book.score("t", "m", authority=lab.sc) == score_frozen(lab.frozen, lab.outcomes)
    with pytest.raises(EvidenceDenied):
        lab.evaluator.evaluate(lab.outcomes)


@pytest.mark.parametrize("when", ["already", "final_lookup"])
def test_existing_identical_plain_resolution_conflicts_even_at_final_lookup(lab, monkeypatch, when):
    original = lab.book._resolve
    if when == "already":
        lab.book.resolve(lab.outcomes, authority=lab.ra, now=lab.clock[0])
    else:

        def also_resolved(value, **kw):
            original(value, **(kw | {"require_fresh": False}))
            return original(value, **kw)

        monkeypatch.setattr(lab.book, "_resolve", also_resolved)
    with pytest.raises(ForecastBookConflict):
        lab.evaluator.evaluate(lab.outcomes)
    if when == "final_lookup":
        unresolved(lab)
    else:
        assert lab.book.score("t", "m", authority=lab.sc) == score_frozen(lab.frozen, lab.outcomes)


@pytest.mark.parametrize(
    "fault",
    [
        "suppress",
        "source",
        "score",
        "wrong_metrics_binding",
        "wrong_count",
        "wrong_baseline",
        "ack",
        "admission",
    ],
)
def test_fault_after_resolution_decision_rolls_back_outcome(lab, monkeypatch, fault):
    if fault in ("suppress", "source"):
        with lab.config.connect() as db:
            fn = sql.Identifier(lab.schema, "evaluation_test_effect")
            if fault == "suppress":
                body = "BEGIN RETURN NULL; END;"
                trigger = sql.SQL(
                    "CREATE TRIGGER effect BEFORE UPDATE ON {} FOR EACH ROW EXECUTE FUNCTION {}()"
                )
            else:
                body = (
                    sql.SQL(
                        "BEGIN UPDATE {} SET result=replace(result,'source','sourcx') "
                        "WHERE tenant=NEW.tenant AND seq=1; RETURN NEW; END;"
                    )
                    .format(lab.evidence.table)
                    .as_string(db)
                )
                trigger = sql.SQL(
                    "CREATE CONSTRAINT TRIGGER effect AFTER UPDATE ON {} DEFERRABLE "
                    "INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION {}()"
                )
            db.execute(
                sql.SQL("CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql AS {}").format(
                    fn, sql.Literal(body)
                )
            )
            db.execute(trigger.format(lab.book.table, fn))
    elif fault == "ack":
        original = lab.book._resolve

        def incorrect(*args, **kw):
            original(*args, **kw)
            return "0" * 64

        monkeypatch.setattr(lab.book, "_resolve", incorrect)
    elif fault == "admission":
        saved = lab.admissions._read_pair

        def substituted(db, tenant, mission):
            result = saved(db, tenant, mission)
            if lab.book._unresolved(db, tenant, mission):
                return result
            return result.model_copy(update={"admission_sha256": "0" * 64})

        monkeypatch.setattr(lab.admissions, "_read_pair", substituted)
    else:
        score = lab.book._score

        def bad_score(*args, **kw):
            if fault == "score":
                raise ForecastBookDenied("synthetic scoring fault")
            result = score(*args, **kw)
            if fault == "wrong_count":
                item = result.scores[0]
                wrong = item.model_copy(
                    update={"summary": item.summary.model_copy(update={"count": 9})}
                )
                return result.model_copy(update={"scores": (wrong, *result.scores[1:])})
            if fault == "wrong_baseline":
                first, second = result.scores
                summary = second.summary.model_copy(
                    update={"baseline_log_loss": second.summary.baseline_log_loss + 1.0}
                )
                return result.model_copy(
                    update={"scores": (first, second.model_copy(update={"summary": summary}))}
                )
            return result.model_copy(update={"baseline_name": "different"})

        monkeypatch.setattr(lab.book, "_score", bad_score)
    with pytest.raises((SourceGateDenied, ForecastBookDenied, EvidenceDenied)):
        lab.evaluator.evaluate(lab.outcomes)
    unresolved(lab)
    assert lab.evidence.get("source", "t").version == 3


def test_two_evaluators_admit_exactly_one_fresh_resolution(lab):
    def attempt(_):
        try:
            return lab.evaluator.evaluate(lab.outcomes)
        except ForecastBookConflict:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, range(2)))
    assert results.count(None) == 1
    assert next(r for r in results if r is not None).score == lab.book.score(
        "t", "m", authority=lab.sc
    )


@pytest.mark.parametrize("first", ["evaluate", "retract"])
def test_retraction_and_evaluation_both_lock_orders(lab, monkeypatch, first):
    ea = EvidenceAuthority()
    other = PostgresEvidenceLedger(lab.config, schema=lab.schema, authority=ea)
    first_locked, second_attempt, release = threading.Event(), threading.Event(), threading.Event()
    pids = {}

    def observe(name, ledger):
        original = ledger._lock_tenant

        def lock(db, tenant):
            initial = name not in pids
            if initial:
                pids[name] = db.info.backend_pid
                if name != first:
                    second_attempt.set()
            original(db, tenant)
            if initial and name == first:
                first_locked.set()
                assert release.wait(5)

        monkeypatch.setattr(ledger, "_lock_tenant", lock)

    observe("evaluate", lab.evidence)
    observe("retract", other)
    calls = {
        "evaluate": lambda: lab.evaluator.evaluate(lab.outcomes),
        "retract": lambda: other.retract("source", "t", authority=ea),
    }
    second = "evaluate" if first == "retract" else "retract"
    with lab.config.connect() as observer, ThreadPoolExecutor(max_workers=2) as pool:
        try:
            leading = pool.submit(calls[first])
            assert first_locked.wait(3)
            following = pool.submit(calls[second])
            assert second_attempt.wait(3)
            until = time.monotonic() + 0.8
            while time.monotonic() < until:
                if (
                    pids[first]
                    in observer.execute("SELECT pg_blocking_pids(%s)", (pids[second],)).fetchone()[
                        0
                    ]
                ):
                    break
                time.sleep(0.005)
            else:
                pytest.fail("second backend did not wait on first")
        finally:
            release.set()
        result = leading.result(timeout=5)
        if first == "evaluate":
            following.result(timeout=5)
            assert result.score == lab.book.score("t", "m", authority=lab.sc)
            with pytest.raises(EvidenceDenied):
                lab.admissions.verify_current("t", "m")
        else:
            with pytest.raises(EvidenceDenied):
                following.result(timeout=5)
            unresolved(lab)


def test_after_resolution_valid_different_stored_labels_cannot_receive_score(lab, monkeypatch):
    alternate = lab.outcomes.model_copy(
        update={
            "outcomes": tuple(
                o.model_copy(update={"outcome": 1 - o.outcome}) for o in lab.outcomes.outcomes
            )
        }
    )
    original = lab.book._resolve

    def substituted(outcomes, **kw):
        digest = original(outcomes, **kw)
        kw["connection"].execute(
            sql.SQL(
                "UPDATE {} SET outcomes=%s,outcomes_sha256=%s WHERE tenant=%s AND mission=%s"
            ).format(lab.book.table),
            (lab.book._encoded(alternate), outcome_digest(alternate), "t", "m"),
        )
        return digest

    monkeypatch.setattr(lab.book, "_resolve", substituted)
    with pytest.raises(ForecastBookDenied):
        lab.evaluator.evaluate(lab.outcomes)
    unresolved(lab)
