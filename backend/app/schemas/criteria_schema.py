from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


CriterionType = Literal["INCLUSION", "EXCLUSION", "UNKNOWN"]
ReviewStatus = Literal["AUTO_EXTRACTED", "NEEDS_REVIEW", "REJECTED"]


class CriteriaExtractionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CriterionReviewUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_status: ReviewStatus
    reviewer_note: str | None = Field(default=None, max_length=4000)


class CriterionResponse(BaseModel):
    criterion_id: int
    nct_id: str
    extraction_id: int
    extraction_version: int
    criterion_type: CriterionType
    category: str
    original_text: str
    normalized_text: str
    extracted_value: float | None
    operator: str | None
    unit: str | None
    lower_bound: float | None
    upper_bound: float | None
    clinical_concept: str | None
    logical_relationship: Literal["AND", "OR", "NOT", "UNKNOWN"]
    confidence: float = Field(ge=0, le=1)
    review_status: ReviewStatus
    review_reason: str | None
    reviewer_note: str | None
    extraction_method: str
    created_at: datetime


class ExtractionSummary(BaseModel):
    total_criteria: int
    inclusion_count: int
    exclusion_count: int
    needs_review_count: int


class CriteriaExtractionResponse(BaseModel):
    nct_id: str
    extraction_id: int
    extraction_version: int
    extraction_method: str
    extraction_status: str
    extraction_timestamp: datetime
    summary: ExtractionSummary
    inclusion_criteria: list[CriterionResponse]
    exclusion_criteria: list[CriterionResponse]
    unknown_criteria: list[CriterionResponse]
    original_eligibility_text: str
    original_eligibility_text_preserved: bool = True


class ExtractionHistoryItem(BaseModel):
    extraction_id: int
    extraction_version: int
    extraction_method: str
    extraction_status: str
    extraction_timestamp: datetime
    inclusion_count: int
    exclusion_count: int
    needs_review_count: int
    total_criteria: int


class ExtractionHistoryResponse(BaseModel):
    nct_id: str
    extractions: list[ExtractionHistoryItem]
