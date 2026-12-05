from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.prescreening_schema import MODULE5_DISCLAIMER, AssessmentStatus


WorkflowStatus = Literal[
    "IDENTIFIED",
    "INVITED_SIMULATED",
    "PRE_SCREENING_PENDING",
    "PRE_SCREENING_COMPLETED",
    "RESEARCH_REVIEW_PENDING",
    "RESEARCH_REVIEW_COMPLETED",
    "NOT_PROCEEDING",
    "WITHDRAWN_FROM_SIMULATION",
]


class RecruitmentRecordCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    questionnaire_id: int = Field(gt=0)
    assessment_id: int = Field(gt=0)
    reviewer_note: str | None = Field(default=None, max_length=2000)


class RecruitmentStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: WorkflowStatus
    reviewer_note: str | None = Field(default=None, max_length=2000)
    transition_reason: str | None = Field(default=None, max_length=500)


class ReviewerNoteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note_text: str = Field(min_length=1, max_length=2000)


class ReviewerNoteOutput(BaseModel):
    note_id: int
    resource_type: Literal["RESPONSE", "ASSESSMENT", "RECRUITMENT_RECORD"]
    resource_id: int
    note_version: int
    note_text: str
    actor: str
    created_at: datetime
    disclaimer: str = MODULE5_DISCLAIMER


class RecruitmentHistoryOutput(BaseModel):
    history_id: int
    previous_status: WorkflowStatus | None
    new_status: WorkflowStatus
    reviewer_note: str | None
    actor: str
    transition_reason: str | None
    changed_at: datetime


class RecruitmentRecordOutput(BaseModel):
    recruitment_record_id: int
    trial_id: int
    nct_id: str
    synthetic_patient_id: str
    cohort_id: str
    matching_run_id: int
    questionnaire_id: int
    assessment_id: int
    current_status: WorkflowStatus
    previous_status: WorkflowStatus | None
    status_changed_at: datetime
    reviewer_note: str | None
    consent_readiness: str
    created_at: datetime
    updated_at: datetime
    disclaimer: str = MODULE5_DISCLAIMER


class RecruitmentListOutput(BaseModel):
    items: list[RecruitmentRecordOutput]
    page: int
    page_size: int
    total: int
    disclaimer: str = MODULE5_DISCLAIMER


class RecruitmentHistoryListOutput(BaseModel):
    recruitment_record_id: int
    items: list[RecruitmentHistoryOutput]
    disclaimer: str = MODULE5_DISCLAIMER


class ReviewerNoteListOutput(BaseModel):
    recruitment_record_id: int
    items: list[ReviewerNoteOutput]
    disclaimer: str = MODULE5_DISCLAIMER


class RecruitmentDashboardOutput(BaseModel):
    identified: int
    invitations_simulated: int
    questionnaires_pending: int
    questionnaires_completed: int
    assessments_requiring_review: int
    potential_discrepancies: int
    not_proceeding: int
    withdrawn_from_simulation: int
    filters: dict[str, str | None]
    disclaimer: str = MODULE5_DISCLAIMER
