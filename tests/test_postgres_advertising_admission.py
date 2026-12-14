"""Admission storage rejects unowned calls and oversized historical rows."""

from __future__ import annotations

import pytest
from psycopg import sql

from zero_day.postgres_advertising_admission import (
    MAX_ADMISSION_BYTES,
    AdvertisingAdmissionWriteAuthority,
    AdvertisingRecordDenied,
    PostgresAdvertisingAdmissionLedger,
)


def test_advertising_admission_requires_owned_config_before_io() -> None:
    with pytest.raises(AdvertisingRecordDenied):
        PostgresAdvertisingAdmissionLedger(
            object(), schema="genesis_test",
            write_authority=AdvertisingAdmissionWriteAuthority(),
        )  # type: ignore[arg-type]


def test_advertising_admission_write_authority_is_exact() -> None:
    ledger = object.__new__(PostgresAdvertisingAdmissionLedger)
    retained = AdvertisingAdmissionWriteAuthority()
    ledger._PostgresAdvertisingAdmissionLedger__write_authority = retained
    ledger._validate_write_authority(retained)
    with pytest.raises(AdvertisingRecordDenied):
        ledger._validate_write_authority(AdvertisingAdmissionWriteAuthority())
    with pytest.raises(AdvertisingRecordDenied):
        ledger._validate_write_authority(object())  # type: ignore[arg-type]


class _BoundedRead:
    def __init__(self, metadata: tuple[int, int]) -> None:
        self.metadata = metadata
        self.calls = 0

    def execute(self, statement: object, parameters: object) -> _BoundedRead:
        self.calls += 1
        if self.calls > 2:
            pytest.fail("oversized row body was requested")
        return self

    def fetchone(self) -> tuple[int, int]:
        return self.metadata


@pytest.mark.parametrize(
    "metadata", [(0, 64), (MAX_ADMISSION_BYTES + 1, 64), (20, 63)]
)
def test_advertising_admission_rejects_bad_bounds_before_body(
    metadata: tuple[int, int],
) -> None:
    ledger = object.__new__(PostgresAdvertisingAdmissionLedger)
    ledger.schema = "genesis_test"
    ledger.table = sql.Identifier("genesis_test", "advertising_admissions_v1")
    db = _BoundedRead(metadata)
    with pytest.raises(AdvertisingRecordDenied):
        ledger._load_locked(db, "tenant", "mission")
    assert db.calls == 2
