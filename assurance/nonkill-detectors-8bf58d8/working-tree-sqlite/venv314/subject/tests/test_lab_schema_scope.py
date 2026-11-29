"""All lab owners share the PostgreSQL ASCII schema identifier boundary."""

import pytest

from zero_day.evidence import EvidenceAuthority
from zero_day.forecast_book import ResolutionAuthority, ScoringAuthority, SubmissionAuthority
from zero_day.job_queue import JobQueue
from zero_day.postgres import PostgresConfig, PostgresLedger, PostgresScopeError, ensure_lab_schema
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.postgres_forecast_book import PostgresForecastBook

PREFIX63 = "genesis_" + "a" * 55


@pytest.mark.parametrize(
    "schema", [PREFIX63 + "x", PREFIX63 + "y", "genesis_é", "genesis_A", "genesis_"]
)
@pytest.mark.parametrize("owner", ["ddl", "ledger", "queue", "evidence", "forecast"])
def test_invalid_schema_precedes_all_owner_io(monkeypatch, schema, owner):
    config = object.__new__(PostgresConfig)

    def unexpected(self):
        pytest.fail("invalid schema reached a connection")

    monkeypatch.setattr(PostgresConfig, "connect", unexpected)
    with pytest.raises(PostgresScopeError):
        if owner == "ddl":
            ensure_lab_schema(config, schema)
        elif owner == "ledger":
            PostgresLedger(config, schema=schema)
        elif owner == "queue":
            JobQueue(config, schema=schema)
        elif owner == "evidence":
            PostgresEvidenceLedger(config, schema=schema, authority=EvidenceAuthority())
        else:
            PostgresForecastBook(
                config,
                schema=schema,
                submission_authority=SubmissionAuthority(),
                resolution_authority=ResolutionAuthority(),
                scoring_authority=ScoringAuthority(),
            )


def test_maximum_valid_schema_is_unchanged():
    from zero_day.postgres import validate_lab_schema

    assert len(PREFIX63.encode("ascii")) == 63
    assert validate_lab_schema(PREFIX63) == PREFIX63
