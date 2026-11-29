from uuid import uuid4

import pytest
from psycopg import sql
from integration.postgres.test_forecast_book import book, forecast, outcomes, rows, CUTOFF, RESOLVED_AT
from zero_day.forecast_book import ForecastBookDenied
from zero_day.postgres import PostgresUnavailable

@pytest.mark.parametrize("operation",["submit","resolve"])
def test_zero_affected_rows_cannot_report_success(book,operation):
    store,submit,resolve,score=book
    frozen=forecast()
    if operation=="resolve":
        store.submit(frozen,authority=submit,now=CUTOFF)
    before=rows(store)
    with store.config.connect() as db:
        name=sql.Identifier(store.schema,"skip_this_write")
        table=sql.Identifier(store.schema,"forecast_books")
        db.execute(sql.SQL("CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RETURN NULL; END $$").format(name))
        event=sql.SQL("INSERT" if operation=="submit" else "UPDATE")
        db.execute(sql.SQL("CREATE TRIGGER review_skip BEFORE {} ON {} FOR EACH ROW EXECUTE FUNCTION {}()").format(event,table,name))
    receipt=None
    try:
        if operation=="submit":
            receipt=store.submit(frozen,authority=submit,now=CUTOFF)
        else:
            receipt=store.resolve(outcomes(frozen),authority=resolve,now=RESOLVED_AT)
    except (ForecastBookDenied,PostgresUnavailable):
        pass
    assert rows(store)==before
    assert receipt is None, f"returned success digest {receipt} despite zero rows written"
