"""Two admitted synthetic rounds must bind the unchanged integration mechanism."""

import hashlib
import json
import sys
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import verify_durable_admission_packet_v3 as verifier_v3  # noqa: E402
import verify_durable_admission_packet_v4 as verifier_v4  # noqa: E402
import verify_durable_admission_packet_v5 as verifier_v5  # noqa: E402
import verify_durable_admission_packet_v6 as verifier_v6  # noqa: E402
from run_durable_admission_lab import (  # noqa: E402
    DemoDenied,
    _admit_synthetic_round,
    _bind_ad_target,
    _bind_integrated_v2,
    _bind_integrated_v3,
    _v2_owners,
    exercise_integrated_v2,
    exercise_integrated_v3,
    exercise_integrated_v4,
    exercise_integrated_v5,
    exercise_integrated_v6,
)
from run_integrated_lab import _fixture, _round  # noqa: E402
from verify_integrated_lab_packet import PacketDenied  # noqa: E402

from zero_day.advertising_lab import AdvertisingLabReceipt  # noqa: E402
from zero_day.durable_advertising_admission import (  # noqa: E402
    AdvertisingAdmissionDenied,
    DurableAdvertisingGate,
    HeldAdvertisingSubmission,
)
from zero_day.durable_sports_resolution import (  # noqa: E402
    DurableSportsResolutionGate,
    HeldSportsResolution,
    SportsResolutionDenied,
)
from zero_day.evidence import BoundDomainCaseReceipt  # noqa: E402
from zero_day.integrated_lab import (  # noqa: E402
    IntegratedLabPlan,
    IntegratedLabReceipt,
    integrated_plan_digest,
)
from zero_day.ledger import canonical  # noqa: E402
from zero_day.postgres_advertising_admission import (  # noqa: E402
    HeldAdvertisingAdmissionReceipt,
)
from zero_day.postgres_domain_admission import HeldDomainAdmissionReceipt  # noqa: E402
from zero_day.postgres_forecast_book import PostgresForecastBook  # noqa: E402


def test_v2_binds_two_distinct_held_admissions_to_integrated_result(pg_config):
    identity = ("a" * 40, "b" * 40)
    payload = exercise_integrated_v2(
        pg_config, identity, schema="genesis_" + uuid4().hex
    )
    assert payload["format_version"] == 2
    assert payload["source_commit"] == identity[0]
    assert payload["source_tree"] == identity[1]
    assert payload["disposition"] == "NO_DISCOVERY"
    assert payload["qualification"] == "UNQUALIFIED_LABORATORY"
    assert payload["certification"] == "HELD"
    assert payload["current_use_checked_in_live_session"] is True
    admitted = payload["sports_admissions"]
    assert len(admitted) == 2
    plan = IntegratedLabPlan.model_validate_json(json.dumps(payload["integrated_plan"]))
    result = IntegratedLabReceipt.model_validate_json(json.dumps(payload["integrated_receipt"]))
    assert result.plan == plan
    assert payload["integrated_plan_sha256"] == integrated_plan_digest(plan)
    assert [item["round_index"] for item in admitted] == [0, 1]
    assert len({item["mission_id"] for item in admitted}) == 2
    for index, item in enumerate(admitted):
        receipt = HeldDomainAdmissionReceipt.model_validate_json(json.dumps(item["receipt"]))
        assert item["admission_sha256"] == receipt.sha256()
        assert receipt.plan.snapshot.manifest.sample == plan.source_series.rounds[index].sample
        assert receipt.plan.forecast == plan.source_series.rounds[index].frozen
        assert item["forecast_sha256"] == receipt.plan.forecast_sha256
    assert result.disposition == "NO_DISCOVERY"


def test_v2_refuses_missing_swapped_duplicate_or_stale_second_admission(pg_config):
    identity = ("a" * 40, "b" * 40)
    schema = "genesis_" + uuid4().hex
    owners = _v2_owners(pg_config, schema)
    first = _admit_synthetic_round(0, owners)
    with pytest.raises(DemoDenied, match="two ordered"):
        _bind_integrated_v2(pg_config, identity, schema, owners, (first,))
    second = _admit_synthetic_round(1, owners)
    wrong_forecast = replace(
        second,
        receipt=second.receipt.model_copy(update={
            "plan": second.receipt.plan.model_copy(update={
                "forecast": first.round.frozen,
            }),
        }),
    )
    wrong_scope = replace(
        second,
        receipt=second.receipt.model_copy(update={
            "plan": second.receipt.plan.model_copy(update={
                "snapshot": second.receipt.plan.snapshot.model_copy(update={
                    "manifest": second.receipt.plan.snapshot.manifest.model_copy(update={
                        "sample": second.round.sample.model_copy(update={"mission_id": "other"}),
                    }),
                }),
            }),
        }),
    )
    for altered in (
        (second, first),
        (first, first),
        (first, replace(second, digest="0" * 64)),
        (first, replace(second, round=_round(1, 0))),
        (first, wrong_forecast),
        (first, wrong_scope),
    ):
        with pytest.raises(DemoDenied):
            _bind_integrated_v2(pg_config, identity, schema, owners, altered)
    valid = _bind_integrated_v2(pg_config, identity, schema, owners, (first, second))
    assert valid["sports_admissions"][1]["admission_sha256"] == second.digest


def test_v2_refuses_retracted_first_source_after_both_admissions(pg_config):
    identity = ("a" * 40, "b" * 40)
    schema = "genesis_" + uuid4().hex
    owners = _v2_owners(pg_config, schema)
    first = _admit_synthetic_round(0, owners)
    second = _admit_synthetic_round(1, owners)
    assert owners.admissions.historical(
        first.round.sample.tenant_id, first.round.sample.mission_id
    ) == (first.receipt, first.digest)
    owners.evidence.retract(
        "synthetic_sports_0", first.round.sample.tenant_id,
        authority=owners.evidence_authority,
    )
    with pytest.raises(DemoDenied, match="no longer current"):
        _bind_integrated_v2(pg_config, identity, schema, owners, (first, second))


def test_v3_binds_current_owner_advertising_target_without_outcome_admission(pg_config):
    identity = ("a" * 40, "b" * 40)
    payload = exercise_integrated_v3(pg_config, identity, schema="genesis_" + uuid4().hex)
    assert payload["format_version"] == 3
    assert payload["disposition"] == "NO_DISCOVERY"
    assert payload["certification"] == "HELD"
    assert payload["advertising_current_binding_checked_in_live_session"] is True
    target = payload["advertising_target_binding"]
    receipt = BoundDomainCaseReceipt.model_validate_json(json.dumps(target["receipt"]))
    plan = IntegratedLabPlan.model_validate_json(json.dumps(payload["integrated_plan"]))
    assert receipt.domain == "advertising"
    assert receipt.case == plan.transfer.target_sample.cases[0]
    assert target["source_sha256"] == receipt.source_sha256
    verified = verifier_v3.verify_payload(payload, identity)
    assert verified["advertising_binding_sha256"] == target["binding_sha256"]


def test_v3_verifier_rejects_target_and_canonical_packet_tampering(
    pg_config, tmp_path, monkeypatch
):
    identity = ("a" * 40, "b" * 40)
    payload = exercise_integrated_v3(pg_config, identity, schema="genesis_" + uuid4().hex)
    for key, replacement in (
        ("source_sha256", "0" * 64),
        ("binding_sha256", "0" * 64),
    ):
        altered = json.loads(json.dumps(payload))
        altered["advertising_target_binding"][key] = replacement
        with pytest.raises(PacketDenied):
            verifier_v3.verify_payload(altered, identity)
    altered = json.loads(json.dumps(payload))
    altered["advertising_target_binding"]["receipt"]["record_id"] = "other"
    with pytest.raises(PacketDenied):
        verifier_v3.verify_payload(altered, identity)
    altered = json.loads(json.dumps(payload))
    altered["advertising_target_binding"]["receipt"]["case"]["case_id"] = "other"
    with pytest.raises(PacketDenied):
        verifier_v3.verify_payload(altered, identity)
    altered = json.loads(json.dumps(payload))
    altered["unexpected"] = True
    with pytest.raises(PacketDenied):
        verifier_v3.verify_payload(altered, identity)
    altered = json.loads(json.dumps(payload))
    del altered["advertising_target_binding"]
    del altered["advertising_current_binding_checked_in_live_session"]
    with pytest.raises(PacketDenied):
        verifier_v3.verify_payload(altered, identity)
    altered = json.loads(json.dumps(payload))
    altered["format_version"] = 2
    with pytest.raises(PacketDenied):
        verifier_v3.verify_payload(altered, identity)
    monkeypatch.setattr(verifier_v3.demo, "_source_identity", lambda: identity)
    monkeypatch.setattr(verifier_v3.demo, "_installed", lambda: None)
    monkeypatch.setattr(verifier_v3, "_read_packet", lambda path: path.read_bytes())
    packet = tmp_path / "packet.json"
    body = (canonical(payload) + "\n").encode()
    packet.write_bytes(body)
    digest = hashlib.sha256(body).hexdigest()
    assert verifier_v3.verify(packet, digest)["packet_sha256"] == digest
    packet.write_bytes(json.dumps(payload, indent=2).encode() + b"\n")
    with pytest.raises(PacketDenied, match="canonical"):
        verifier_v3.verify(packet, hashlib.sha256(packet.read_bytes()).hexdigest())


def test_v3_rejects_retracted_or_altered_target_before_payload(pg_config):
    identity = ("a" * 40, "b" * 40)
    schema = "genesis_" + uuid4().hex
    owners = _v2_owners(pg_config, schema)
    admitted = (_admit_synthetic_round(0, owners), _admit_synthetic_round(1, owners))
    target = _bind_ad_target(owners)
    for altered in (
        target.__class__(target.receipt.model_copy(update={"tenant_id": "other"}), target.digest),
        target.__class__(target.receipt.model_copy(update={"record_id": "other"}), target.digest),
        target.__class__(
            target.receipt.model_copy(update={"case": admitted[0].round.sample.cases[0]}),
            target.digest,
        ),
        target.__class__(
            target.receipt.model_copy(update={"source_sha256": "0" * 64}),
            target.digest,
        ),
        target.__class__(target.receipt, "0" * 64),
    ):
        with pytest.raises(DemoDenied, match="advertising target binding"):
            _bind_integrated_v3(pg_config, identity, schema, owners, admitted, altered)
    owners.evidence.retract(
        "synthetic_ad_0", target.receipt.tenant_id, authority=owners.evidence_authority
    )
    with pytest.raises(DemoDenied, match="advertising target binding"):
        _bind_integrated_v3(pg_config, identity, schema, owners, admitted, target)


def test_v4_binds_owner_written_advertising_inputs_to_integrated_fixture(pg_config):
    identity = ("a" * 40, "b" * 40)
    payload = exercise_integrated_v4(pg_config, identity, schema="genesis_" + uuid4().hex)
    assert payload["format_version"] == 4
    assert payload["disposition"] == "NO_DISCOVERY"
    assert payload["certification"] == "HELD"
    assert payload["advertising_book_inputs_checked_in_live_session"] is True
    submitted = HeldAdvertisingSubmission.model_validate_json(
        json.dumps(payload["advertising_submission"]["receipt"])
    )
    resolved = AdvertisingLabReceipt.model_validate_json(
        json.dumps(payload["advertising_resolution"]["receipt"])
    )
    assert submitted.forecast == resolved.forecast
    assert resolved.score.baseline_name == "synthetic-ad-baseline-v1"
    verified = verifier_v4.verify_payload(payload, identity)
    assert verified["advertising_submission_sha256"] == submitted.sha256()


def test_v4_verifier_rejects_relabelled_v3_and_owner_receipt_tampering(
    pg_config, tmp_path, monkeypatch
):
    identity = ("a" * 40, "b" * 40)
    payload = exercise_integrated_v4(pg_config, identity, schema="genesis_" + uuid4().hex)
    for tamper in (
        lambda value: value["advertising_submission"].update(receipt_sha256="0" * 64),
        lambda value: value["advertising_resolution"].update(receipt_sha256="0" * 64),
        lambda value: value["advertising_submission"]["receipt"].update(forecast_sha256="0" * 64),
        lambda value: value.update(format_version=3),
    ):
        altered = json.loads(json.dumps(payload))
        tamper(altered)
        with pytest.raises(PacketDenied):
            verifier_v4.verify_payload(altered, identity)
    altered = json.loads(json.dumps(payload))
    del altered["advertising_resolution"]
    with pytest.raises(PacketDenied):
        verifier_v4.verify_payload(altered, identity)
    monkeypatch.setattr(verifier_v4.demo, "_source_identity", lambda: identity)
    monkeypatch.setattr(verifier_v4.demo, "_installed", lambda: None)
    monkeypatch.setattr(verifier_v4, "_read_packet", lambda path: path.read_bytes())
    packet = tmp_path / "packet.json"
    body = (canonical(payload) + "\n").encode()
    packet.write_bytes(body)
    digest = hashlib.sha256(body).hexdigest()
    assert verifier_v4.verify(packet, digest)["packet_sha256"] == digest
    packet.write_bytes(json.dumps(payload, indent=2).encode() + b"\n")
    with pytest.raises(PacketDenied, match="canonical"):
        verifier_v4.verify(packet, hashlib.sha256(packet.read_bytes()).hexdigest())


def test_v4_retracted_ad_target_after_submission_denies_resolution(pg_config, monkeypatch):
    identity = ("a" * 40, "b" * 40)
    original = DurableAdvertisingGate.resolve

    def retract_then_resolve(self, submitted, results):
        self._evidence.retract(
            submitted.bindings[0].record_id, submitted.sample.tenant_id,
            authority=self._evidence_authority,
        )
        return original(self, submitted, results)

    monkeypatch.setattr(DurableAdvertisingGate, "resolve", retract_then_resolve)
    with pytest.raises(AdvertisingAdmissionDenied):
        exercise_integrated_v4(pg_config, identity, schema="genesis_" + uuid4().hex)


def test_v4_owner_readback_database_failure_is_held(pg_config, monkeypatch):
    identity = ("a" * 40, "b" * 40)
    original = PostgresForecastBook._score
    calls = 0

    def fail_second_score(self, *args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise psycopg.OperationalError("injected final readback failure")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(PostgresForecastBook, "_score", fail_second_score)
    with pytest.raises(DemoDenied, match="advertising owner readback unavailable"):
        exercise_integrated_v4(pg_config, identity, schema="genesis_" + uuid4().hex)
    assert calls == 2


def test_v5_binds_ordered_owner_written_sports_and_advertising_inputs(pg_config):
    identity = ("a" * 40, "b" * 40)
    payload = exercise_integrated_v5(pg_config, identity, schema="genesis_" + uuid4().hex)
    assert payload["format_version"] == 5
    assert payload["disposition"] == "NO_DISCOVERY"
    assert payload["certification"] == "HELD"
    assert payload["sports_book_inputs_checked_in_live_session"] is True
    assert [entry["round_index"] for entry in payload["sports_resolutions"]] == [0, 1]
    plan = IntegratedLabPlan.model_validate_json(json.dumps(payload["integrated_plan"]))
    for index, entry in enumerate(payload["sports_resolutions"]):
        receipt = HeldSportsResolution.model_validate_json(json.dumps(entry["receipt"]))
        assert receipt.admission_sha256 == payload["sports_admissions"][index]["admission_sha256"]
        assert receipt.results == plan.source_series.rounds[index].results
        assert receipt.outcomes_sha256 == plan.source_series.inputs[index].outcomes_sha256
        assert entry["receipt_sha256"] == receipt.sha256()
    assert verifier_v5.verify_payload(payload, identity)["sports_resolution_sha256"] == [
        item["receipt_sha256"] for item in payload["sports_resolutions"]
    ]


def test_v5_verifier_rejects_relabelled_v4_and_sports_tampering(
    pg_config, tmp_path, monkeypatch
):
    identity = ("a" * 40, "b" * 40)
    payload = exercise_integrated_v5(pg_config, identity, schema="genesis_" + uuid4().hex)
    for tamper in (
        lambda value: value.update(format_version=4),
        lambda value: value["sports_resolutions"][0].update(receipt_sha256="0" * 64),
        lambda value: value["sports_resolutions"][0].update(admission_sha256="0" * 64),
        lambda value: value["sports_resolutions"][0]["receipt"].update(outcomes_sha256="0" * 64),
        lambda value: value["sports_resolutions"].reverse(),
    ):
        altered = json.loads(json.dumps(payload))
        tamper(altered)
        with pytest.raises(PacketDenied):
            verifier_v5.verify_payload(altered, identity)
    altered = json.loads(json.dumps(payload))
    plan = IntegratedLabPlan.model_validate_json(json.dumps(payload["integrated_plan"]))
    first = altered["sports_resolutions"][0]
    first["receipt"]["checked_at"] = (
        plan.source_series.rounds[1].sample.forecast_at.isoformat()
    )
    typed = HeldSportsResolution.model_validate_json(json.dumps(first["receipt"]))
    first["receipt_sha256"] = typed.sha256()
    with pytest.raises(PacketDenied, match="sports resolution"):
        verifier_v5.verify_payload(altered, identity)
    monkeypatch.setattr(verifier_v5.demo, "_source_identity", lambda: identity)
    monkeypatch.setattr(verifier_v5.demo, "_installed", lambda: None)
    monkeypatch.setattr(verifier_v5, "_read_packet", lambda path: path.read_bytes())
    packet = tmp_path / "packet.json"
    body = (canonical(payload) + "\n").encode()
    packet.write_bytes(body)
    digest = hashlib.sha256(body).hexdigest()
    assert verifier_v5.verify(packet, digest)["packet_sha256"] == digest
    packet.write_bytes(json.dumps(payload, indent=2).encode() + b"\n")
    with pytest.raises(PacketDenied, match="canonical"):
        verifier_v5.verify(packet, hashlib.sha256(packet.read_bytes()).hexdigest())


def test_v5_retracted_first_sports_source_prevents_later_publication(pg_config, monkeypatch):
    identity = ("a" * 40, "b" * 40)
    original = DurableSportsResolutionGate.resolve
    calls = 0

    def retract_before_resolution(self, admission, digest, results):
        nonlocal calls
        calls += 1
        if calls == 1:
            ref = admission.plan.snapshot.manifest.refs[0]
            self._evidence.retract(
                ref.record_id, admission.plan.snapshot.manifest.sample.tenant_id,
                authority=self._evidence_authority,
            )
        return original(self, admission, digest, results)

    monkeypatch.setattr(DurableSportsResolutionGate, "resolve", retract_before_resolution)
    with pytest.raises(SportsResolutionDenied):
        exercise_integrated_v5(pg_config, identity, schema="genesis_" + uuid4().hex)
    assert calls == 1


def test_v5_swapped_sports_resolution_receipt_denies_packet(pg_config, monkeypatch):
    identity = ("a" * 40, "b" * 40)
    original = DurableSportsResolutionGate.resolve
    first = None
    calls = 0

    def swap_second_receipt(self, admission, digest, results):
        nonlocal first, calls
        calls += 1
        current = original(self, admission, digest, results)
        if first is None:
            first = current
            return current
        return first

    monkeypatch.setattr(DurableSportsResolutionGate, "resolve", swap_second_receipt)
    with pytest.raises(DemoDenied, match="sports resolution differs"):
        exercise_integrated_v5(pg_config, identity, schema="genesis_" + uuid4().hex)
    assert calls == 2


def test_v5_late_sports_resolution_receipt_denies_packet(pg_config, monkeypatch):
    identity = ("a" * 40, "b" * 40)
    original = DurableSportsResolutionGate.resolve
    plan, _ = _fixture()
    calls = 0

    def delay_first_receipt(self, admission, digest, results):
        nonlocal calls
        calls += 1
        receipt = original(self, admission, digest, results)
        if calls == 1:
            return HeldSportsResolution.model_validate(receipt.model_copy(update={
                "checked_at": plan.source_series.rounds[1].sample.forecast_at,
            }))
        return receipt

    monkeypatch.setattr(DurableSportsResolutionGate, "resolve", delay_first_receipt)
    with pytest.raises(DemoDenied, match="sports resolution differs"):
        exercise_integrated_v5(pg_config, identity, schema="genesis_" + uuid4().hex)
    assert calls == 2


def test_v6_binds_owner_stored_advertising_admission(pg_config):
    identity = ("a" * 40, "b" * 40)
    payload = exercise_integrated_v6(pg_config, identity, schema="genesis_" + uuid4().hex)
    assert payload["format_version"] == 6
    assert payload["advertising_admission_checked_in_live_session"] is True
    assert payload["certification"] == "HELD"
    entry = payload["advertising_admission"]
    receipt = HeldAdvertisingAdmissionReceipt.model_validate_json(canonical(entry["receipt"]))
    submission = HeldAdvertisingSubmission.model_validate_json(
        canonical(payload["advertising_submission"]["receipt"])
    )
    assert receipt.submission == submission
    assert entry["admission_sha256"] == receipt.sha256()
    assert verifier_v6.verify_payload(payload, identity)["advertising_admission_sha256"] == (
        receipt.sha256()
    )


def test_v6_rejects_rehashed_admission_time_or_source_tamper(pg_config):
    identity = ("a" * 40, "b" * 40)
    payload = exercise_integrated_v6(pg_config, identity, schema="genesis_" + uuid4().hex)
    for edit in ("time", "source", "digest", "flag"):
        altered = json.loads(json.dumps(payload))
        entry = altered["advertising_admission"]
        if edit == "time":
            entry["receipt"]["recorded_at"] = (
                HeldAdvertisingAdmissionReceipt.model_validate_json(
                    canonical(entry["receipt"])
                ).recorded_at
                + timedelta(seconds=1)
            ).isoformat()
            entry["admission_sha256"] = HeldAdvertisingAdmissionReceipt.model_validate_json(
                canonical(entry["receipt"])
            ).sha256()
        elif edit == "source":
            entry["receipt"]["submission"]["bindings"][0]["record_id"] = "forged"
            try:
                entry["admission_sha256"] = HeldAdvertisingAdmissionReceipt.model_validate_json(
                    canonical(entry["receipt"])
                ).sha256()
            except ValueError:
                pass
        elif edit == "digest":
            entry["admission_sha256"] = "0" * 64
        else:
            altered["advertising_admission_checked_in_live_session"] = False
        with pytest.raises(PacketDenied):
            verifier_v6.verify_payload(altered, identity)
