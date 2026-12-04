from __future__ import annotations

from datetime import date
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.schemas.trial_schema import (
    DateStructure,
    ExclusionRecord,
    FilterMetadata,
    Intervention,
    Sponsor,
    StudyLocation,
    Trial,
    TrialSearchResponse,
)
from app.services.text_cleaning_service import clean_eligibility_text


STUDY_FIELDS = (
    "NCTId",
    "BriefTitle",
    "OfficialTitle",
    "BriefSummary",
    "StudyType",
    "Phase",
    "DesignAllocation",
    "DesignInterventionModel",
    "DesignPrimaryPurpose",
    "DesignMasking",
    "OverallStatus",
    "StartDate",
    "CompletionDate",
    "LastUpdatePostDate",
    "EligibilityCriteria",
    "Condition",
    "InterventionType",
    "InterventionName",
    "InterventionDescription",
    "LocationFacility",
    "LocationCity",
    "LocationState",
    "LocationCountry",
    "LocationZip",
    "LeadSponsorName",
    "LeadSponsorClass",
    "CollaboratorName",
    "CollaboratorClass",
)


class ClinicalTrialsError(Exception):
    status_code = 502
    error_code = "clinicaltrials_error"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class ClinicalTrialsTimeoutError(ClinicalTrialsError):
    status_code = 504
    error_code = "clinicaltrials_timeout"


class TrialNotFoundError(ClinicalTrialsError):
    status_code = 404
    error_code = "trial_not_found"


class InvalidPageTokenError(ClinicalTrialsError):
    status_code = 400
    error_code = "invalid_page_token"


class MalformedApiResponseError(ClinicalTrialsError):
    error_code = "malformed_api_response"


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _date_structure(value: Any) -> DateStructure | None:
    value = _as_dict(value)
    return DateStructure(**value) if value else None


def transform_study(raw: dict[str, Any]) -> Trial:
    protocol = _as_dict(raw.get("protocolSection"))
    identification = _as_dict(protocol.get("identificationModule"))
    status = _as_dict(protocol.get("statusModule"))
    description = _as_dict(protocol.get("descriptionModule"))
    design = _as_dict(protocol.get("designModule"))
    eligibility = _as_dict(protocol.get("eligibilityModule"))
    conditions = _as_dict(protocol.get("conditionsModule"))
    interventions_module = _as_dict(protocol.get("armsInterventionsModule"))
    locations_module = _as_dict(protocol.get("contactsLocationsModule"))
    sponsors_module = _as_dict(protocol.get("sponsorCollaboratorsModule"))

    nct_id = identification.get("nctId")
    if not isinstance(nct_id, str) or not nct_id:
        raise MalformedApiResponseError("The upstream study response is missing NCTId.")

    original_eligibility = eligibility.get("eligibilityCriteria")
    if original_eligibility is not None and not isinstance(original_eligibility, str):
        original_eligibility = str(original_eligibility)

    interventions = [
        Intervention(
            type=item.get("type"),
            name=item.get("name"),
            description=item.get("description"),
        )
        for item in _as_list(interventions_module.get("interventions"))
        if isinstance(item, dict)
    ]
    locations = [
        StudyLocation(
            facility=item.get("facility"),
            city=item.get("city"),
            state=item.get("state"),
            country=item.get("country"),
            zip=item.get("zip"),
        )
        for item in _as_list(locations_module.get("locations"))
        if isinstance(item, dict)
    ]

    lead_sponsor_data = _as_dict(sponsors_module.get("leadSponsor"))
    lead_sponsor = (
        Sponsor(
            name=lead_sponsor_data.get("name"),
            **{"class": lead_sponsor_data.get("class")},
        )
        if lead_sponsor_data
        else None
    )
    collaborators = [
        Sponsor(name=item.get("name"), **{"class": item.get("class")})
        for item in _as_list(sponsors_module.get("collaborators"))
        if isinstance(item, dict)
    ]

    return Trial(
        nct_id=nct_id,
        brief_title=identification.get("briefTitle"),
        official_title=identification.get("officialTitle"),
        brief_summary=description.get("briefSummary"),
        study_type=design.get("studyType"),
        study_phase=[
            phase for phase in _as_list(design.get("phases")) if isinstance(phase, str)
        ],
        recruitment_status=status.get("overallStatus"),
        study_design=_as_dict(design.get("designInfo")) or None,
        start_date=_date_structure(status.get("startDateStruct")),
        completion_date=_date_structure(status.get("completionDateStruct")),
        last_update=_date_structure(status.get("lastUpdatePostDateStruct")),
        eligibility_text=original_eligibility,
        cleaned_eligibility_text=clean_eligibility_text(original_eligibility),
        conditions=[
            condition
            for condition in _as_list(conditions.get("conditions"))
            if isinstance(condition, str)
        ],
        interventions=interventions,
        locations=locations,
        lead_sponsor=lead_sponsor,
        collaborators=collaborators,
        raw_api_response=raw,
    )


def subtract_years(value: date, years: int) -> date:
    try:
        return value.replace(year=value.year - years)
    except ValueError:
        return value.replace(year=value.year - years, day=28)


def filter_trials(
    studies: list[Trial],
    *,
    exclude_unknown: bool,
    freshness_filter: bool,
    freshness_years: int,
    today: date | None = None,
) -> tuple[list[Trial], FilterMetadata]:
    current_date = today or date.today()
    cutoff = subtract_years(current_date, freshness_years)
    accepted: list[Trial] = []
    exclusions: list[ExclusionRecord] = []

    for trial in studies:
        if exclude_unknown and trial.recruitment_status == "UNKNOWN":
            exclusions.append(
                ExclusionRecord(
                    nct_id=trial.nct_id,
                    reason="unknown_status",
                    detail="Recruitment status is UNKNOWN.",
                )
            )
            continue

        if freshness_filter:
            raw_update = trial.last_update.date if trial.last_update else None
            if not raw_update:
                exclusions.append(
                    ExclusionRecord(
                        nct_id=trial.nct_id,
                        reason="missing_update_date",
                        detail="LastUpdatePostDate is missing.",
                    )
                )
                continue
            try:
                update_date = date.fromisoformat(raw_update)
            except ValueError:
                exclusions.append(
                    ExclusionRecord(
                        nct_id=trial.nct_id,
                        reason="invalid_update_date",
                        detail=f"LastUpdatePostDate is invalid: {raw_update}.",
                    )
                )
                continue
            if update_date < cutoff:
                exclusions.append(
                    ExclusionRecord(
                        nct_id=trial.nct_id,
                        reason="stale_update",
                        detail=f"LastUpdatePostDate {update_date} is older than {cutoff}.",
                    )
                )
                continue

        accepted.append(trial)

    metadata = FilterMetadata(
        received_count=len(studies),
        returned_count=len(accepted),
        excluded_count=len(exclusions),
        exclusions=exclusions,
        freshness_enabled=freshness_filter,
        freshness_cutoff_date=cutoff if freshness_filter else None,
        exclude_unknown_status=exclude_unknown,
    )
    return accepted, metadata


class ClinicalTrialsService:
    def __init__(
        self,
        settings: Settings | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.client = client

    async def _get(
        self, path: str, params: dict[str, str | int]
    ) -> dict[str, Any]:
        try:
            if self.client is not None:
                response = await self.client.get(path, params=params)
            else:
                async with httpx.AsyncClient(
                    base_url=self.settings.clinicaltrials_api_base_url.rstrip("/"),
                    timeout=self.settings.clinicaltrials_timeout_seconds,
                ) as client:
                    response = await client.get(path, params=params)
        except httpx.TimeoutException as exc:
            raise ClinicalTrialsTimeoutError(
                "ClinicalTrials.gov did not respond before the configured timeout."
            ) from exc
        except httpx.RequestError as exc:
            raise ClinicalTrialsError(
                "ClinicalTrials.gov is currently unavailable."
            ) from exc

        if response.status_code == 404:
            raise TrialNotFoundError("The requested trial was not found.")
        if response.status_code == 400:
            raise InvalidPageTokenError(
                "ClinicalTrials.gov rejected the request; check the page token."
            )
        if response.is_error:
            raise ClinicalTrialsError(
                f"ClinicalTrials.gov returned HTTP {response.status_code}."
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise MalformedApiResponseError(
                "ClinicalTrials.gov returned invalid JSON."
            ) from exc
        if not isinstance(payload, dict):
            raise MalformedApiResponseError(
                "ClinicalTrials.gov returned an unexpected response shape."
            )
        return payload

    async def search_trials(
        self,
        *,
        condition: str | None = None,
        intervention: str | None = None,
        page_size: int | None = None,
        page_token: str | None = None,
        exclude_unknown: bool | None = None,
        freshness_filter: bool = True,
    ) -> TrialSearchResponse:
        effective_page_size = page_size or self.settings.clinicaltrials_page_size
        params: dict[str, str | int] = {
            "format": "json",
            "pageSize": effective_page_size,
            "fields": ",".join(STUDY_FIELDS),
        }
        if condition:
            params["query.cond"] = condition
        if intervention:
            params["query.intr"] = intervention
        if page_token:
            params["pageToken"] = page_token

        payload = await self._get("/studies", params)
        raw_studies = payload.get("studies")
        if not isinstance(raw_studies, list):
            raise MalformedApiResponseError(
                "The upstream search response is missing a studies collection."
            )
        studies = [transform_study(study) for study in raw_studies if isinstance(study, dict)]
        if len(studies) != len(raw_studies):
            raise MalformedApiResponseError(
                "The upstream search response contains a malformed study."
            )

        accepted, metadata = filter_trials(
            studies,
            exclude_unknown=(
                self.settings.exclude_unknown_by_default
                if exclude_unknown is None
                else exclude_unknown
            ),
            freshness_filter=freshness_filter,
            freshness_years=self.settings.clinicaltrials_freshness_years,
        )
        next_token = payload.get("nextPageToken")
        if next_token is not None and not isinstance(next_token, str):
            raise MalformedApiResponseError(
                "The upstream response returned an invalid nextPageToken."
            )
        return TrialSearchResponse(
            studies=accepted,
            next_page_token=next_token,
            has_next_page=bool(next_token),
            filters=metadata,
        )

    async def get_trial(self, nct_id: str) -> Trial:
        payload = await self._get(
            f"/studies/{nct_id}",
            {"format": "json", "fields": ",".join(STUDY_FIELDS)},
        )
        return transform_study(payload)

    async def health(self) -> bool:
        payload = await self._get("/version", {})
        return bool(payload)
