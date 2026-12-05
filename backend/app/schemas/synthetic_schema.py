from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


SYNTHETIC_WARNING = (
    "Synthetic data for research and software testing only. "
    "Not real patient information."
)

Scenario = Literal["T2DM", "CKD", "HYPERTENSION", "GENERAL_COHORT"]
ProfileType = Literal[
    "BASIC",
    "COMPLETE",
    "INCOMPLETE",
    "MULTIPLE_COMORBIDITY",
    "BOUNDARY_VALUE",
    "COMPLEX",
]
ProvenanceState = Literal["GENERATED", "DERIVED", "CONFIGURED", "MISSING"]
YesNoUnknown = Literal["YES", "NO", "UNKNOWN", "NOT_APPLICABLE"]


class Provenance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    method: Literal["synthetic_random_generator", "synthetic_rule", "missing_value"]
    scenario: Scenario
    random_seed: int
    generator_version: str
    generated_at: datetime
    provenance: ProvenanceState
    source_field: str | None = None


class DiagnosisRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    category: str
    is_primary: bool
    status: Literal[
        "SYNTHETIC_CONFIRMED", "SYNTHETIC_HISTORICAL", "UNKNOWN"
    ]
    duration_months: int | None = Field(default=None, ge=0)
    severity_or_stage: str | None = None
    provenance: Provenance


class LaboratoryMeasurement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    parameter: str
    value: float | None
    unit: str
    measurement_time: str | None = None
    reference_range: dict[str, float | str] | None = None
    is_missing: bool
    provenance: Provenance


class MedicationRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    category: str
    status: Literal["SYNTHETIC_CURRENT", "SYNTHETIC_HISTORICAL", "UNKNOWN", "MISSING"]
    duration_months: int | None = Field(default=None, ge=0)
    start_time: str | None = None
    end_time: str | None = None
    is_missing: bool = False
    provenance: Provenance


class SyntheticPatientProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patient_id: str
    cohort_id: str
    profile_type: ProfileType
    age: int = Field(ge=0, le=120)
    sex_recorded: str | None
    gender_identity: str | None
    broad_region: str | None
    is_synthetic: Literal[True] = True
    generated_at: datetime
    generator_version: str
    generation_configuration_version: str
    random_seed: int
    diagnoses: list[DiagnosisRecord]
    laboratory_measurements: list[LaboratoryMeasurement]
    medications: list[MedicationRecord]
    anthropometrics: dict[str, Any]
    medical_history: dict[str, Any]
    field_provenance: dict[str, Provenance]
    data_completeness: Literal["BASIC", "COMPLETE", "INCOMPLETE"]
    synthetic_warning: str = SYNTHETIC_WARNING


class CohortGenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: Scenario
    profile_type: ProfileType = "COMPLETE"
    patient_count: int = Field(ge=1, le=500)
    random_seed: int | None = Field(default=None, ge=0, le=2_147_483_647)
    include_missing_values: bool = True


class ValidationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_valid: bool
    errors: list[str]
    warnings: list[str]
    validation_version: str


class CohortGenerationResponse(BaseModel):
    cohort_id: str
    scenario: Scenario
    profile_type: ProfileType
    requested_patient_count: int
    generated_patient_count: int
    validation: ValidationResult
    random_seed: int
    generator_version: str
    created_at: datetime
    synthetic_warning: str = SYNTHETIC_WARNING


class CohortSummary(BaseModel):
    cohort_id: str
    scenario: Scenario
    profile_type: ProfileType
    requested_patient_count: int
    generated_patient_count: int
    random_seed: int
    generator_version: str
    is_synthetic: Literal[True] = True
    validation: ValidationResult
    created_at: datetime
    synthetic_warning: str = SYNTHETIC_WARNING


class CohortListResponse(BaseModel):
    items: list[CohortSummary]
    page: int
    page_size: int
    total: int


class CohortDetailResponse(CohortSummary):
    generation_configuration: dict[str, Any]


class PatientListResponse(BaseModel):
    items: list[SyntheticPatientProfile]
    page: int
    page_size: int
    total: int
    synthetic_warning: str = SYNTHETIC_WARNING


class PatientValidationResponse(BaseModel):
    patient_id: str
    validation: ValidationResult
    synthetic_warning: str = SYNTHETIC_WARNING


class CohortValidationResponse(BaseModel):
    cohort_id: str
    patient_count: int
    valid_patient_count: int
    validation: ValidationResult
    synthetic_warning: str = SYNTHETIC_WARNING
