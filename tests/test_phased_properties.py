"""Broader regression for equivalent-instant request and definition binding."""

from datetime import UTC, datetime, timedelta, timezone

from hypothesis import given, settings
from hypothesis import strategies as st

from zero_day.contracts import Mission, Observation
from zero_day.forecast_book import CaseProbability
from zero_day.phased_controller import PreparationRequest, preparation_digest


@settings(max_examples=80, derandomize=True, deadline=None)
@given(
    instant=st.datetimes(
        min_value=datetime(1990, 1, 1),
        max_value=datetime(2030, 1, 1),
        timezones=st.just(UTC),
    ),
    minutes=st.integers(min_value=-1439, max_value=1439),
)
def test_equivalent_instants_have_one_request_and_definition(instant, minutes):
    zone = timezone(timedelta(minutes=minutes))

    def request(local_zone):
        return PreparationRequest(
            mission=Mission(
                tenant_id="public-tenant",
                mission_id="public-property",
                cutoff=(instant + timedelta(hours=1)).astimezone(local_zone),
            ),
            observations=(
                Observation(
                    observation_id="public-observation",
                    source_sha256="a" * 64,
                    observed_at=instant.astimezone(local_zone),
                    statement="Public synthetic timestamp property, not skill evidence.",
                    value=0.5,
                    baseline_probability=0.5,
                ),
            ),
            dataset_sha256="b" * 64,
            baseline_name="public-half",
            baseline=(CaseProbability(case_id="public-case", probability=0.5),),
        )

    original, represented = request(UTC), request(zone)
    assert original.model_dump(mode="json") == represented.model_dump(mode="json")
    assert preparation_digest(original) == preparation_digest(represented)
