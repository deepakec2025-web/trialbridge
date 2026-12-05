from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


MODULE7_DISCLAIMER = (
    "Deterministic recruitment operations research support for fictional synthetic "
    "profiles and simulated workflows only. Results are not clinical eligibility "
    "decisions, medical advice, real-world recruitment evidence, or patient contact."
)
Priority = Literal["LOW", "MEDIUM", "HIGH"]
ReviewStatus = Literal["OPEN", "REVIEWED", "FURTHER_INVESTIGATION"]
ActionStatus = Literal["OPEN", "IN_PROGRESS", "COMPLETED", "CANCELLED"]


class BottleneckAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    unknown_min_count: int = Field(default=1, ge=1)
    needs_review_min_count: int = Field(default=1, ge=1)
    not_matched_min_count: int = Field(default=3, ge=1)
    high_workload_min_count: int = Field(default=3, ge=1)
    incomplete_questionnaire_min_count: int = Field(default=1, ge=1)
    missing_site_readiness_min_count: int = Field(default=1, ge=1)


class ReviewQueueStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ReviewStatus
    note: str | None = Field(default=None, max_length=2000)


class ReviewQueueNoteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str = Field(min_length=1, max_length=2000)


class RecruitmentActionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nct_id: str = Field(pattern=r"^NCT\d{8}$")
    bottleneck_result_id: int | None = Field(default=None, gt=0)
    queue_item_id: int | None = Field(default=None, gt=0)
    title: str = Field(min_length=1, max_length=256)
    description: str = Field(min_length=1, max_length=5000)
    priority: Priority
    assigned_reviewer: str | None = Field(default=None, max_length=64)
    due_date: datetime | None = None
    evidence_references: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("nct_id", mode="before")
    @classmethod
    def normalize_nct(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value


class RecruitmentActionStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ActionStatus
    note: str | None = Field(default=None, max_length=2000)


class SnapshotCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str | None = Field(default=None, max_length=128)


class SnapshotCompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    previous_snapshot_id: int = Field(gt=0)
    current_snapshot_id: int = Field(gt=0)

    @model_validator(mode="after")
    def distinct_snapshots(self) -> "SnapshotCompareRequest":
        if self.previous_snapshot_id == self.current_snapshot_id:
            raise ValueError("Snapshot comparison requires two different snapshots.")
        return self


class RecruitmentOperationsOutput(BaseModel):
    data: Any
    disclaimer: str = MODULE7_DISCLAIMER


class RecruitmentOperationsList(BaseModel):
    items: list[dict[str, Any]]
    page: int
    page_size: int
    total: int
    disclaimer: str = MODULE7_DISCLAIMER


class RecruitmentOperationsHealth(BaseModel):
    status: Literal["ok"] = "ok"
    module: Literal["recruitment-operations"] = "recruitment-operations"
    rule_version: str
    deterministic: bool = True
    synthetic_patient_data_only: bool = True
    demo_actor: str = "SYSTEM_DEMO_REVIEWER"
    disclaimer: str = MODULE7_DISCLAIMER
