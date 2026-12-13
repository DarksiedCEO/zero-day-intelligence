"""Transaction-scoped durable sports mapping remains held and owner-backed."""

from __future__ import annotations

import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event
from uuid import uuid4

import pytest
from pydantic import ValidationError

import zero_day.durable_domain_manifest as durable
from zero_day.durable_domain_manifest import (
    DurableDomainManifestDenied,
    DurableSportsManifestSnapshot,
    snapshot_current_sports_manifest,
)
from zero_day.evidence import EvidenceAuthority
from zero_day.ledger import canonical
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.source_import import SourceImporter
from zero_day.sports import sports_sample_from_sources

FORECAST = datetime(2026, 12, 1, 12, tzinfo=UTC)
CUTOFF = FORECAST + timedelta(hours=1)
IMPORTED = FORECAST + timedelta(days=10)


def _source(case_id: str, probability: float) -> bytes:
    return canonical({
        "format_version": 1,
        "synthetic": True,
        "case_id": case_id,
        "quote_at": (FORECAST - timedelta(minutes=10)).isoformat(),
        "event_start": (CUTOFF + timedelta(days=1)).isoformat(),
        "baseline_probability": probability,
    }).encode()


@pytest.fixture
def owned(pg_config):
    authority = EvidenceAuthority()
    owner = PostgresEvidenceLedger(
        pg_config, schema="genesis_" + uuid4().hex, authority=authority
    )
    sources = (_source("a", 0.4), _source("b", 0.6))
    sample = sports_sample_from_sources(
        sources, tenant_id="tenant", mission_id="mission",
        forecast_at=FORECAST, cutoff=CUTOFF,
    )
    importer = SourceImporter(owner, clock=lambda: IMPORTED)
    bindings = tuple(
        importer.import_bound_domain_bytes(
            f"record_{index}", "tenant", "sports", source,
            hashlib.sha256(source).hexdigest(), authority=authority,
        )
        for index, source in enumerate(sources)
    )
    return owner, authority, sample, bindings


def test_snapshot_replays_one_head_and_retains_distinct_digests(owned, monkeypatch):
    owner, authority, sample, bindings = owned
    original = owner._load
    calls = 0

    def counted(db, tenant):
        nonlocal calls
        calls += 1
        return original(db, tenant)

    monkeypatch.setattr(owner, "_load", counted)
    result = snapshot_current_sports_manifest(sample, bindings, owner, authority=authority)
    assert calls == 1
    assert result.evidence_head_seq == 8
    assert result.evidence_head_sha256 != "0" * 64
    assert result.sample_sha256 == sample.sha256()
    assert result.manifest_sha256 == result.manifest.sha256()
    assert result.sample_sha256 != result.manifest_sha256
    assert result.scope.lab_id == owner.config.lab_id
    assert result.scope.database == owner.config.database
    assert result.scope.schema_name == owner.schema
    assert result.certification == "HELD"
    assert result.qualification == "UNQUALIFIED_LABORATORY"
    assert DurableSportsManifestSnapshot.model_validate_json(result.model_dump_json()) == result


@pytest.mark.parametrize(
    "change", ["missing", "reordered", "duplicate", "forged_tenant", "forged_case"]
)
def test_full_ordered_current_receipts_required(owned, change):
    owner, authority, sample, bindings = owned
    altered = {
        "missing": bindings[:1],
        "reordered": bindings[::-1],
        "duplicate": (bindings[0], bindings[0]),
        "forged_tenant": (bindings[0].model_copy(update={"tenant_id": "other"}), bindings[1]),
        "forged_case": (bindings[0].model_copy(update={"case_sha256": "0" * 64}), bindings[1]),
    }[change]
    with pytest.raises(DurableDomainManifestDenied):
        snapshot_current_sports_manifest(sample, altered, owner, authority=authority)


def test_retraction_invalidates_later_snapshot_without_rewriting_earlier_value(owned):
    owner, authority, sample, bindings = owned
    earlier = snapshot_current_sports_manifest(sample, bindings, owner, authority=authority)
    owner.retract("record_1", "tenant", authority=authority)
    with pytest.raises(DurableDomainManifestDenied):
        snapshot_current_sports_manifest(sample, bindings, owner, authority=authority)
    assert earlier.certification == "HELD"


def test_retraction_waits_for_snapshot_replay_and_full_mapping(owned, monkeypatch):
    owner, authority, sample, bindings = owned
    mapping_entered = Event()
    allow_mapping = Event()
    retraction_entered = Event()
    retraction_done = Event()
    original = durable.assemble_sports_manifest

    def held_mapping(*args, **kwargs):
        mapping_entered.set()
        if not allow_mapping.wait(4):
            raise AssertionError("snapshot mapping release timed out")
        return original(*args, **kwargs)

    monkeypatch.setattr(durable, "assemble_sports_manifest", held_mapping)

    def retract_after_snapshot_starts():
        retraction_entered.set()
        try:
            owner.retract("record_1", "tenant", authority=authority)
        finally:
            retraction_done.set()

    with ThreadPoolExecutor(max_workers=2) as pool:
        snapshot_future = pool.submit(
            snapshot_current_sports_manifest, sample, bindings, owner, authority=authority
        )
        try:
            assert mapping_entered.wait(4)
            retraction_future = pool.submit(retract_after_snapshot_starts)
            assert retraction_entered.wait(4)
            # The same tenant advisory transaction lock is already held by the
            # snapshot. A second connection cannot acquire it while mapping runs.
            with owner.config.connect() as db:
                assert db.execute(
                    "SELECT pg_try_advisory_xact_lock(%s)",
                    (owner._lock_key("tenant"),),
                ).fetchone() == (False,)
            assert not retraction_done.wait(0.1)
        finally:
            allow_mapping.set()
        snapshot = snapshot_future.result(timeout=4)
        retraction_future.result(timeout=4)
    assert snapshot.evidence_head_seq == 8
    assert snapshot.certification == "HELD"
    with pytest.raises(DurableDomainManifestDenied):
        snapshot_current_sports_manifest(sample, bindings, owner, authority=authority)


def test_wrong_authority_denied_before_connection(owned, monkeypatch):
    owner, _, sample, bindings = owned

    def forbidden(_self):
        pytest.fail("wrong authority reached database")

    monkeypatch.setattr(owner.config.__class__, "connect", forbidden)
    with pytest.raises(DurableDomainManifestDenied):
        snapshot_current_sports_manifest(
            sample, bindings, owner, authority=EvidenceAuthority()
        )


def test_relabelled_mission_remains_held_without_mission_authority(owned):
    owner, authority, sample, bindings = owned
    relabelled = sample.model_copy(update={"mission_id": "other_mission"})
    result = snapshot_current_sports_manifest(relabelled, bindings, owner, authority=authority)
    assert result.manifest.mission_id == "other_mission"
    assert result.certification == "HELD"
    assert result.manifest_sha256 != snapshot_current_sports_manifest(
        sample, bindings, owner, authority=authority
    ).manifest_sha256
    with pytest.raises(ValidationError):
        DurableSportsManifestSnapshot.model_validate(
            result.model_dump() | {"evidence_head_seq": True}
        )
