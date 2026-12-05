from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


STUDY_INTELLIGENCE_DISCLAIMER = (
    "Deterministic research support using public trial information and synthetic "
    "simulation records only. It is not clinically validated and must not be used "
    "for clinical decisions or predictions of recruitment success."
)
DemographicDimension = Literal[
    "AGE_GROUP",
    "SEX_RECORDED",
    "GENDER_IDENTITY",
    "BROAD_REGION",
]
SiteProvenance = Literal[
    "PUBLIC_SOURCE",
    "SYNTHETIC_CONFIGURED",
    "MANUALLY_REVIEWED",
]
CapabilityValue = Literal["AVAILABLE", "NOT_AVAILABLE", "UNKNOWN"]


class DiversityAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nct_id: str = Field(pattern=r"^NCT\d{8}$")
    cohort_id: str = Field(min_length=1, max_length=32)
    matching_run_id: int = Field(gt=0)
    dimensions: list[DemographicDimension] | None = None
    age_bands: list[dict[str, Any]] | None = None

    @field_validator("nct_id", mode="before")
    @classmethod
    def normalize_nct(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value


class FeasibilityAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nct_id: str = Field(pattern=r"^NCT\d{8}$")
    cohort_id: str = Field(min_length=1, max_length=32)
    matching_run_id: int = Field(gt=0)

    @field_validator("nct_id", mode="before")
    @classmethod
    def normalize_nct(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value


class SiteCapabilities(BaseModel):
    model_config = ConfigDict(extra="forbid")

    research_coordinator_availability: CapabilityValue = "UNKNOWN"
    research_staff_availability: CapabilityValue = "UNKNOWN"
    laboratory_capability: CapabilityValue = "UNKNOWN"
    imaging_capability: CapabilityValue = "UNKNOWN"
    required_equipment_availability: CapabilityValue = "UNKNOWN"
    regulatory_documentation_readiness: CapabilityValue = "UNKNOWN"
    ethics_committee_approval_status: CapabilityValue = "UNKNOWN"


class SiteProfileCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nct_id: str = Field(pattern=r"^NCT\d{8}$")
    facility_name: str = Field(min_length=1, max_length=256)
    city: str | None = Field(default=None, max_length=128)
    region: str | None = Field(default=None, max_length=128)
    country: str | None = Field(default=None, max_length=128)
    source_recruitment_status: str | None = Field(default=None, max_length=64)
    capabilities: SiteCapabilities = Field(default_factory=SiteCapabilities)
    participant_access_information: CapabilityValue = "UNKNOWN"
    provenance: SiteProvenance = "SYNTHETIC_CONFIGURED"
    review_notes: str | None = Field(default=None, max_length=2000)
    source_site_index: int | None = Field(default=None, ge=0)

    @field_validator("nct_id", mode="before")
    @classmethod
    def normalize_nct(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value


class SiteProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    facility_name: str | None = Field(default=None, min_length=1, max_length=256)
    city: str | None = None
    region: str | None = None
    country: str | None = None
    source_recruitment_status: str | None = None
    capabilities: SiteCapabilities | None = None
    participant_access_information: CapabilityValue | None = None
    provenance: SiteProvenance | None = None
    review_notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def require_change(self) -> "SiteProfileUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one site profile field must be updated.")
        non_nullable = {
            "facility_name",
            "capabilities",
            "participant_access_information",
            "provenance",
        }
        if any(
            field in self.model_fields_set and getattr(self, field) is None
            for field in non_nullable
        ):
            raise ValueError("Required site profile fields cannot be set to null.")
        return self


class ProtocolAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nct_id: str = Field(pattern=r"^NCT\d{8}$")
    extraction_version: int = Field(ge=1)
    matching_run_id: int | None = Field(default=None, gt=0)
    thresholds: dict[str, int] | None = None

    @field_validator("nct_id", mode="before")
    @classmethod
    def normalize_nct(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @field_validator("thresholds")
    @classmethod
    def validate_thresholds(cls, value: dict[str, int] | None) -> dict[str, int] | None:
        if value is None:
            return None
        allowed = {
            "moderate_criteria",
            "high_criteria",
            "moderate_review_percentage",
            "high_review_percentage",
        }
        if unknown := sorted(set(value) - allowed):
            raise ValueError(f"Unsupported complexity thresholds: {', '.join(unknown)}.")
        if any(item < 0 for item in value.values()):
            raise ValueError("Complexity thresholds must be non-negative.")
        return value


class InsightGenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    diversity_analysis_id: int | None = Field(default=None, gt=0)
    feasibility_analysis_id: int | None = Field(default=None, gt=0)
    protocol_analysis_id: int | None = Field(default=None, gt=0)
    site_assessment_ids: list[int] | None = None

    @field_validator("site_assessment_ids")
    @classmethod
    def unique_site_ids(cls, value: list[int] | None) -> list[int] | None:
        if value is not None and len(value) != len(set(value)):
            raise ValueError("site_assessment_ids must not contain duplicates.")
        return value


class StudyIntelligenceRecord(BaseModel):
    record: dict[str, Any]
    disclaimer: str = STUDY_INTELLIGENCE_DISCLAIMER


class StudyIntelligenceList(BaseModel):
    items: list[dict[str, Any]]
    page: int
    page_size: int
    total: int
    disclaimer: str = STUDY_INTELLIGENCE_DISCLAIMER


class StudyIntelligenceItems(BaseModel):
    items: list[dict[str, Any]]
    disclaimer: str = STUDY_INTELLIGENCE_DISCLAIMER


class StudyIntelligenceDashboard(BaseModel):
    nct_id: str
    trial: dict[str, Any]
    diversity_analysis: dict[str, Any] | None
    recruitment_feasibility: dict[str, Any] | None
    site_readiness: list[dict[str, Any]]
    protocol_complexity: dict[str, Any] | None
    protocol_stress_test: list[dict[str, Any]]
    research_insights: list[dict[str, Any]]
    data_quality_warnings: list[str]
    disclaimer: str = STUDY_INTELLIGENCE_DISCLAIMER


class HealthOutput(BaseModel):
    status: Literal["ok"] = "ok"
    module: Literal["study-intelligence"] = "study-intelligence"
    analysis_rules_version: str
    deterministic: bool = True
    synthetic_patient_data_only: bool = True
    disclaimer: str = STUDY_INTELLIGENCE_DISCLAIMER
