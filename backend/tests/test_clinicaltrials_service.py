from datetime import date

import httpx
import pytest

from app.schemas.trial_schema import Trial
from app.services.clinicaltrials_service import (
    ClinicalTrialsService,
    ClinicalTrialsTimeoutError,
    ClinicalTrialsError,
    InvalidPageTokenError,
    MalformedApiResponseError,
    STUDY_FIELDS,
    TrialNotFoundError,
    filter_trials,
    transform_study,
)


@pytest.mark.asyncio
async def test_search_by_condition_sends_official_query_and_explicit_page_size(
    service_factory, current_study
):
    async def handler(request: httpx.Request):
        assert request.url.path == "/api/v2/studies"
        assert request.url.params["query.cond"] == "psoriasis"
        assert request.url.params["pageSize"] == "25"
        assert request.url.params["format"] == "json"
        assert request.url.params["fields"].split(",") == list(STUDY_FIELDS)
        return httpx.Response(200, json={"studies": [current_study]})

    result = await service_factory(handler).search_trials(condition="psoriasis")
    assert [trial.nct_id for trial in result.studies] == ["NCT12345678"]


@pytest.mark.asyncio
async def test_search_by_intervention(service_factory, current_study):
    async def handler(request: httpx.Request):
        assert request.url.params["query.intr"] == "adalimumab"
        assert "query.cond" not in request.url.params
        return httpx.Response(200, json={"studies": [current_study]})

    await service_factory(handler).search_trials(intervention="adalimumab")


@pytest.mark.asyncio
async def test_search_by_condition_and_intervention(service_factory, current_study):
    async def handler(request: httpx.Request):
        assert request.url.params["query.cond"] == "cancer"
        assert request.url.params["query.intr"] == "vaccine"
        return httpx.Response(200, json={"studies": [current_study]})

    await service_factory(handler).search_trials(
        condition="cancer", intervention="vaccine"
    )


@pytest.mark.asyncio
async def test_nct_detail_retrieval_and_mapping(service_factory, current_study):
    async def handler(request: httpx.Request):
        assert request.url.path == "/api/v2/studies/NCT12345678"
        return httpx.Response(200, json=current_study)

    trial = await service_factory(handler).get_trial("NCT12345678")
    assert trial.brief_title == "Example clinical trial"
    assert trial.study_phase == ["PHASE2"]
    assert trial.recruitment_status == "RECRUITING"
    assert trial.locations[0].facility == "Example Site"
    assert trial.raw_api_response == current_study


@pytest.mark.asyncio
async def test_pagination_token_is_sent_and_next_token_preserved(
    service_factory, current_study
):
    async def handler(request: httpx.Request):
        assert request.url.params["pageToken"] == "incoming-token"
        return httpx.Response(
            200,
            json={"studies": [current_study], "nextPageToken": "outgoing-token"},
        )

    result = await service_factory(handler).search_trials(
        condition="cancer", page_token="incoming-token"
    )
    assert result.next_page_token == "outgoing-token"
    assert result.has_next_page is True


@pytest.mark.asyncio
async def test_search_without_next_page_token_has_no_more_pages(
    service_factory, current_study
):
    async def handler(request: httpx.Request):
        return httpx.Response(200, json={"studies": [current_study]})

    result = await service_factory(handler).search_trials(condition="cancer")
    assert result.next_page_token is None
    assert result.has_next_page is False


def test_filters_unknown_status_without_reclassifying(current_study):
    trial = transform_study(current_study)
    trial.recruitment_status = "UNKNOWN"
    accepted, metadata = filter_trials(
        [trial],
        exclude_unknown=True,
        freshness_filter=False,
        freshness_years=2,
        today=date(2026, 12, 4),
    )
    assert accepted == []
    assert metadata.exclusions[0].reason == "unknown_status"


def test_unknown_filter_is_configurable(current_study):
    trial = transform_study(current_study)
    trial.recruitment_status = "UNKNOWN"
    accepted, _ = filter_trials(
        [trial],
        exclude_unknown=False,
        freshness_filter=False,
        freshness_years=2,
    )
    assert accepted == [trial]


def test_filters_updates_older_than_two_year_cutoff(current_study):
    trial = transform_study(current_study)
    trial.last_update.date = "2024-12-03"
    accepted, metadata = filter_trials(
        [trial],
        exclude_unknown=False,
        freshness_filter=True,
        freshness_years=2,
        today=date(2026, 12, 4),
    )
    assert accepted == []
    assert metadata.exclusions[0].reason == "stale_update"


@pytest.mark.parametrize("value, reason", [(None, "missing_update_date"), ("bad", "invalid_update_date")])
def test_excludes_missing_or_invalid_update_dates(current_study, value, reason):
    trial = transform_study(current_study)
    trial.last_update.date = value
    accepted, metadata = filter_trials(
        [trial],
        exclude_unknown=False,
        freshness_filter=True,
        freshness_years=2,
        today=date(2026, 12, 4),
    )
    assert accepted == []
    assert metadata.exclusions[0].reason == reason


def test_missing_eligibility_is_mapped_to_none(current_study):
    current_study["protocolSection"]["eligibilityModule"] = {}
    trial = transform_study(current_study)
    assert trial.eligibility_text is None
    assert trial.cleaned_eligibility_text is None


def test_transformed_original_and_cleaned_eligibility_are_separate(current_study):
    trial = transform_study(current_study)
    assert trial.eligibility_text == "Inclusion Criteria:\nAge \\>= 18"
    assert trial.cleaned_eligibility_text == "Inclusion Criteria:\nAge >= 18"


@pytest.mark.asyncio
async def test_timeout_has_specific_error(service_factory):
    async def handler(request: httpx.Request):
        raise httpx.ReadTimeout("timed out", request=request)

    with pytest.raises(ClinicalTrialsTimeoutError):
        await service_factory(handler).get_trial("NCT12345678")


@pytest.mark.asyncio
async def test_upstream_unavailable_has_service_error(service_factory):
    async def handler(request: httpx.Request):
        raise httpx.ConnectError("offline", request=request)

    with pytest.raises(ClinicalTrialsError):
        await service_factory(handler).get_trial("NCT12345678")


@pytest.mark.asyncio
async def test_trial_not_found_has_specific_error(service_factory):
    async def handler(request: httpx.Request):
        return httpx.Response(404, json={})

    with pytest.raises(TrialNotFoundError):
        await service_factory(handler).get_trial("NCT00000000")


@pytest.mark.asyncio
async def test_invalid_pagination_token_has_specific_error(service_factory):
    async def handler(request: httpx.Request):
        assert request.url.params["pageToken"] == "invalid-token"
        return httpx.Response(400, json={"message": "Invalid pagination token"})

    with pytest.raises(InvalidPageTokenError, match="page token"):
        await service_factory(handler).search_trials(
            condition="cancer", page_token="invalid-token"
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, content=b"not-json", request=httpx.Request("GET", "https://example.test")),
        httpx.Response(200, json={}, request=httpx.Request("GET", "https://example.test")),
        httpx.Response(200, json={"studies": "not-a-list"}, request=httpx.Request("GET", "https://example.test")),
        httpx.Response(200, json={"studies": [{}]}, request=httpx.Request("GET", "https://example.test")),
    ],
)
async def test_malformed_upstream_search_response_has_safe_error(
    service_factory, response
):
    async def handler(request: httpx.Request):
        return response

    with pytest.raises(MalformedApiResponseError):
        await service_factory(handler).search_trials(condition="cancer")
