from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class DateStructure(BaseModel):
    date: str | None = None
    type: str | None = None


class Intervention(BaseModel):
    type: str | None = None
    name: str | None = None
    description: str | None = None


class StudyLocation(BaseModel):
    facility: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    postal_code: str | None = Field(default=None, alias="zip")

    model_config = ConfigDict(populate_by_name=True)


class Sponsor(BaseModel):
    name: str | None = None
    class_name: str | None = Field(default=None, alias="class")

    model_config = ConfigDict(populate_by_name=True)


class Trial(BaseModel):
    nct_id: str
    brief_title: str | None = None
    official_title: str | None = None
    brief_summary: str | None = None
    study_type: str | None = None
    study_phase: list[str] = Field(default_factory=list)
    recruitment_status: str | None = None
    study_design: dict[str, Any] | None = None
    start_date: DateStructure | None = None
    completion_date: DateStructure | None = None
    last_update: DateStructure | None = None
    eligibility_text: str | None = None
    cleaned_eligibility_text: str | None = None
    conditions: list[str] = Field(default_factory=list)
    interventions: list[Intervention] = Field(default_factory=list)
    locations: list[StudyLocation] = Field(default_factory=list)
    lead_sponsor: Sponsor | None = None
    collaborators: list[Sponsor] = Field(default_factory=list)
    raw_api_response: dict[str, Any]


class ExclusionRecord(BaseModel):
    nct_id: str | None = None
    reason: Literal["unknown_status", "stale_update", "missing_update_date", "invalid_update_date"]
    detail: str


class FilterMetadata(BaseModel):
    received_count: int
    returned_count: int
    excluded_count: int
    exclusions: list[ExclusionRecord]
    freshness_enabled: bool
    freshness_cutoff_date: date | None = None
    exclude_unknown_status: bool


class TrialSearchResponse(BaseModel):
    studies: list[Trial]
    next_page_token: str | None = None
    has_next_page: bool = False
    filters: FilterMetadata


class EligibilityResponse(BaseModel):
    nct_id: str
    original_eligibility_text: str | None
    cleaned_eligibility_text: str | None
    last_update: DateStructure | None = None
    source: str = "ClinicalTrials.gov API v2"
