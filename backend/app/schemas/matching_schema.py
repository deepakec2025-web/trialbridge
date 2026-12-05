from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


MATCHING_DISCLAIMER = (
    "TrialBridge provides experimental, rule-based research support using "
    "synthetic patient data. Matching results are not final eligibility "
    "decisions and must not be used for actual patient recruitment or clinical "
    "decision-making."
)

CriterionStatus = Literal["MET", "NOT_MET", "UNKNOWN", "NEEDS_REVIEW"]
OverallClassification = Literal[
    "POTENTIAL_MATCH",
    "NEEDS_REVIEW",
    "NOT_MATCHED",
]


class MatchingRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nct_id: str = Field(pattern=r"^NCT\d{8}$", min_length=11, max_length=11)
    extraction_version: int = Field(ge=1)
    patient_ids: list[str] = Field(min_length=1, max_length=500)

    @field_validator("nct_id", mode="before")
    @classmethod
    def normalize_nct_id(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @field_validator("patient_ids")
    @classmethod
    def validate_unique_patient_ids(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("patient_ids must not contain duplicates")
        if any(not value.startswith("SYN-PAT-") for value in values):
            raise ValueError("patient_ids must identify synthetic patients")
        return values


class StatusCounts(BaseModel):
    met: int
    not_met: int
    unknown: int
    needs_review: int


class CriterionMatchingResponse(BaseModel):
    criterion_result_id: int
    criterion_id: int
    original_text: str
    normalized_text: str
    criterion_type: Literal["INCLUSION", "EXCLUSION", "UNKNOWN"]
    clinical_category: str
    status: CriterionStatus
    patient_value: str | None
    patient_unit: str | None
    criterion_threshold: str | None
    comparison_operator: str | None
    explanation: str
    review_reason: str | None
    evaluation_method: str
    matching_engine_version: str
    source_extraction_version: int
    provenance: dict[str, object]
    evaluated_at: datetime


class PatientMatchingResponse(BaseModel):
    patient_result_id: int
    patient_id: str
    overall_classification: OverallClassification
    overall_reason: str
    counts: StatusCounts
    evaluation_timestamp: datetime
    criterion_results: list[CriterionMatchingResponse]
    disclaimer: str = MATCHING_DISCLAIMER


class MatchingRunResponse(BaseModel):
    matching_run_id: int
    nct_id: str
    trial_id: int
    extraction_id: int
    extraction_version: int
    matching_engine_version: str
    run_timestamp: datetime
    patient_count: int
    criteria_count: int
    overall_counts: dict[OverallClassification, int]
    patient_results: list[PatientMatchingResponse]
    disclaimer: str = MATCHING_DISCLAIMER


class MatchingRunListItem(BaseModel):
    matching_run_id: int
    nct_id: str
    extraction_id: int
    extraction_version: int
    matching_engine_version: str
    run_timestamp: datetime
    patient_count: int
    criteria_count: int
    overall_counts: dict[OverallClassification, int]


class MatchingRunListResponse(BaseModel):
    items: list[MatchingRunListItem]
    page: int
    page_size: int
    total: int
    disclaimer: str = MATCHING_DISCLAIMER


class PatientHistoryResponse(BaseModel):
    patient_id: str
    items: list[MatchingRunListItem]
    page: int
    page_size: int
    total: int
    disclaimer: str = MATCHING_DISCLAIMER


class TrialMatchingSummaryResponse(BaseModel):
    nct_id: str
    synthetic_patients_assessed: int
    overall_counts: dict[OverallClassification, int]
    criterion_status_totals: dict[CriterionStatus, int]
    extraction_versions: list[int]
    matching_run_count: int
    disclaimer: str = MATCHING_DISCLAIMER
