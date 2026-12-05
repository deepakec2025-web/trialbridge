from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


MODULE5_DISCLAIMER = (
    "TrialBridge is a research-support prototype using synthetic data. "
    "Pre-screening responses and recruitment statuses are simulated. This "
    "system does not establish clinical trial eligibility, provide medical "
    "advice, obtain informed consent or perform actual patient recruitment."
)

ResponseType = Literal[
    "YES_NO_UNKNOWN",
    "NUMERIC",
    "SINGLE_SELECT",
    "MULTI_SELECT",
    "TEXT",
    "DATE",
    "NOT_APPLICABLE",
]
ResponseStatus = Literal[
    "ANSWERED",
    "UNKNOWN",
    "NOT_ANSWERED",
    "NOT_APPLICABLE",
    "NEEDS_CLARIFICATION",
]
AssessmentStatus = Literal[
    "CONSISTENT_WITH_MATCHING",
    "POTENTIAL_DISCREPANCY",
    "INCOMPLETE_INFORMATION",
    "MANUAL_REVIEW_REQUIRED",
    "NOT_ASSESSABLE",
]


class QuestionnaireGenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nct_id: str = Field(pattern=r"^NCT\d{8}$", min_length=11, max_length=11)
    synthetic_patient_id: str = Field(pattern=r"^SYN-PAT-[A-Za-z0-9-]+$")
    matching_run_id: int = Field(gt=0)
    extraction_version: int | None = Field(default=None, ge=1)
    new_version: bool = False

    @field_validator("nct_id", mode="before")
    @classmethod
    def normalize_nct_id(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value


class QuestionResponse(BaseModel):
    question_id: int
    criterion_id: int
    criterion_type: Literal["INCLUSION", "EXCLUSION", "UNKNOWN"]
    category: str
    original_criterion_text: str
    display_question: str
    response_type: ResponseType
    response_options: list[str] | None
    required: bool
    manual_review_required: bool
    review_reason: str | None
    questionnaire_version: int
    extraction_version: int
    created_at: datetime


class QuestionnaireResponse(BaseModel):
    questionnaire_id: int
    nct_id: str
    trial_id: int
    extraction_id: int
    extraction_version: int
    matching_run_id: int
    synthetic_patient_id: str
    questionnaire_version: int
    generation_rules_version: str
    questionnaire_status: Literal["ACTIVE", "ARCHIVED"]
    created_at: datetime
    questions: list[QuestionResponse]
    disclaimer: str = MODULE5_DISCLAIMER


class QuestionnaireListResponse(BaseModel):
    items: list[QuestionnaireResponse]
    page: int
    page_size: int
    total: int
    disclaimer: str = MODULE5_DISCLAIMER


class PrescreeningResponseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_id: int = Field(gt=0)
    response_status: ResponseStatus
    response_value: Any | None = None
    reviewer_note: str | None = Field(default=None, max_length=2000)
    change_reason: str | None = Field(default=None, max_length=500)


class PrescreeningResponseUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    response_status: ResponseStatus
    response_value: Any | None = None
    reviewer_note: str | None = Field(default=None, max_length=2000)
    change_reason: str | None = Field(default=None, max_length=500)


class PrescreeningResponseOutput(BaseModel):
    response_id: int
    questionnaire_id: int
    question_id: int
    synthetic_patient_id: str
    response_value: Any | None
    response_status: ResponseStatus
    reviewer_note: str | None
    response_version: int
    provenance: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    disclaimer: str = MODULE5_DISCLAIMER


class ResponseListOutput(BaseModel):
    items: list[PrescreeningResponseOutput]
    page: int
    page_size: int
    total: int
    disclaimer: str = MODULE5_DISCLAIMER


class ResponseHistoryItem(BaseModel):
    history_id: int
    response_id: int
    response_value: Any | None
    response_status: ResponseStatus
    reviewer_note: str | None
    response_version: int
    provenance: dict[str, Any]
    change_reason: str | None
    changed_at: datetime


class ResponseHistoryOutput(BaseModel):
    response_id: int
    items: list[ResponseHistoryItem]
    disclaimer: str = MODULE5_DISCLAIMER


class AssessmentResultOutput(BaseModel):
    result_id: int
    question_id: int
    criterion_id: int
    original_criterion_text: str
    submitted_response: Any | None
    submitted_response_status: ResponseStatus | None
    matching_status: Literal["MET", "NOT_MET", "UNKNOWN", "NEEDS_REVIEW"]
    assessment_status: AssessmentStatus
    explanation: str
    review_required: bool
    source_extraction_version: int
    matching_run_id: int
    response_version: int | None
    reviewer_note: str | None
    disclaimer: str = MODULE5_DISCLAIMER


class AssessmentOutput(BaseModel):
    assessment_id: int
    questionnaire_id: int
    questionnaire_version: int
    matching_run_id: int
    extraction_id: int
    extraction_version: int
    assessment_version: int
    assessment_rules_version: str
    response_versions: dict[str, int]
    assessed_at: datetime
    results: list[AssessmentResultOutput]
    disclaimer: str = MODULE5_DISCLAIMER


class AssessmentListOutput(BaseModel):
    items: list[AssessmentOutput]
    page: int
    page_size: int
    total: int
    disclaimer: str = MODULE5_DISCLAIMER


class AssessmentResultsOutput(BaseModel):
    assessment_id: int
    items: list[AssessmentResultOutput]
    disclaimer: str = MODULE5_DISCLAIMER


class HealthResponse(BaseModel):
    status: Literal["ok"]
    module: Literal["remote-prescreening"]
    synthetic_only: bool = True
    communications_enabled: bool = False
    disclaimer: str = MODULE5_DISCLAIMER
