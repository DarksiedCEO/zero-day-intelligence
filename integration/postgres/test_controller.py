"""The discovery packet must identify its actual persistence backend."""

import uuid

from zero_day.contracts import Outcome
from zero_day.controller import Controller, laboratory_principals
from zero_day.fixtures import synthetic_fixture
from zero_day.isolation import SandboxRunner
from zero_day.postgres import PostgresLedger


def test_real_postgres_discovery_and_replay(pg_config):
    mission, observations, cases = synthetic_fixture("positive")
    ledger = PostgresLedger(pg_config, schema="genesis_" + uuid.uuid4().hex)
    controller = Controller(ledger, SandboxRunner())
    principals = laboratory_principals(mission, now=mission.cutoff)
    packet = controller.run(mission, observations, cases, principals=principals, now=mission.cutoff)
    assert packet.persistence_backend == "postgresql-laboratory"
    assert packet.outcome == Outcome.HELD
    assert packet.certification == "HELD"
    replay = controller.run(mission, observations, cases, principals=principals, now=mission.cutoff)
    assert packet == replay
    assert len(ledger.history(mission.tenant_id, mission.mission_id)) == 7


def test_real_postgres_negative_control(pg_config):
    mission, observations, cases = synthetic_fixture("negative")
    ledger = PostgresLedger(pg_config, schema="genesis_" + uuid.uuid4().hex)
    packet = Controller(ledger, SandboxRunner()).run(
        mission,
        observations,
        cases,
        principals=laboratory_principals(mission, now=mission.cutoff),
        now=mission.cutoff,
    )
    assert packet.persistence_backend == "postgresql-laboratory"
    assert packet.outcome == Outcome.NO_DISCOVERY
    assert packet.certification == "HELD"
