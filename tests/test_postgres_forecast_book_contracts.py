from datetime import UTC, datetime

import pytest

from zero_day.forecast_book import (
    ForecastBookDenied,
    ResolutionAuthority,
    ScoringAuthority,
    SubmissionAuthority,
)
from zero_day.postgres import PostgresScopeError
from zero_day.postgres_forecast_book import MAX_BUNDLE_BYTES, PostgresForecastBook


def retained_book():
    class NoDatabase:
        def connect(self):
            pytest.fail("unauthorized request reached database")

    book = PostgresForecastBook.__new__(PostgresForecastBook)
    book._PostgresForecastBook__submission = SubmissionAuthority()
    book._PostgresForecastBook__resolution = ResolutionAuthority()
    book._PostgresForecastBook__scoring = ScoringAuthority()
    book.config = NoDatabase()
    return book


def test_wrong_roles_fail_before_database_or_payload_validation():
    book = retained_book()
    now = datetime(2026, 1, 1, tzinfo=UTC)
    for authority in (SubmissionAuthority(), ResolutionAuthority(), ScoringAuthority(), object()):
        with pytest.raises(ForecastBookDenied):
            book.submit(object(), authority=authority, now=now)
        with pytest.raises(ForecastBookDenied):
            book.resolve(object(), authority=authority, now=now)
        with pytest.raises(ForecastBookDenied):
            book.score("tenant", "mission", authority=authority)
        with pytest.raises(ForecastBookDenied):
            book.frozen("tenant", "mission", authority=authority)


def test_constructor_requires_all_exact_role_instances_before_database():
    with pytest.raises(ForecastBookDenied):
        PostgresForecastBook(
            object(),
            schema="genesis_test",
            submission_authority=object(),
            resolution_authority=ResolutionAuthority(),
            scoring_authority=ScoringAuthority(),
        )


def test_scope_error_is_preserved():
    class RejectedDatabase:
        def connect(self):
            raise PostgresScopeError("invalid owned laboratory scope")

    book = retained_book()
    book.config = RejectedDatabase()
    with pytest.raises(PostgresScopeError):
        book.frozen("tenant", "mission", authority=book._PostgresForecastBook__submission)
    with pytest.raises(PostgresScopeError):
        book.score("tenant", "mission", authority=book._PostgresForecastBook__scoring)


def test_invalid_identifiers_fail_before_database():
    book = retained_book()
    with pytest.raises(ForecastBookDenied):
        book.frozen("", "mission", authority=book._PostgresForecastBook__submission)
    with pytest.raises(ForecastBookDenied):
        book.score("tenant", "", authority=book._PostgresForecastBook__scoring)


@pytest.mark.parametrize(
    "metadata",
    [
        (MAX_BUNDLE_BYTES + 1, 64, None, None),
        (10, 65, None, None),
        (10, 64, 10, None),
        (10, 64, MAX_BUNDLE_BYTES + 1, 64),
    ],
)
def test_bad_metadata_rejected_before_body_transfer(metadata):
    from contextlib import contextmanager

    from psycopg import sql

    class MetadataOnlyDatabase:
        calls = 0

        def execute(self, statement, parameters):
            self.calls += 1
            if self.calls > 2:
                pytest.fail("invalid metadata allowed body transfer")
            return self

        def fetchone(self):
            return metadata

    db = MetadataOnlyDatabase()

    class Config:
        @contextmanager
        def connect(self):
            yield db

    book = retained_book()
    book.config = Config()
    book.schema = "genesis_unit"
    book.table = sql.Identifier(book.schema, "forecast_books")
    with pytest.raises(ForecastBookDenied):
        book.score("tenant", "mission", authority=book._PostgresForecastBook__scoring)
    assert db.calls == 2
