from collections import Counter
import math
from typing import Any

from app.schemas.synthetic_schema import (
    SyntheticPatientProfile,
    ValidationResult,
)
from app.services.synthetic_generation_service import DIAGNOSIS_TERMS, LAB_UNITS


VALIDATION_VERSION = "1.0"
MEDICATION_STATUSES = {
    "SYNTHETIC_CURRENT",
    "SYNTHETIC_HISTORICAL",
    "UNKNOWN",
    "MISSING",
}
PII_FIELDS = {
    "name",
    "full_name",
    "phone",
    "email",
    "address",
    "postal_address",
    "government_id",
    "medical_record_number",
}


class SyntheticProfileValidator:
    def validate_profile(
        self,
        profile: SyntheticPatientProfile | dict[str, Any],
        *,
        age_range: tuple[int, int] = (18, 85),
    ) -> ValidationResult:
        errors: list[str] = []
        warnings: list[str] = []
        data = profile.model_dump() if isinstance(profile, SyntheticPatientProfile) else profile

        if data.get("is_synthetic") is not True:
            errors.append("is_synthetic must be true.")
        age = data.get("age")
        if not isinstance(age, int) or isinstance(age, bool) or not (
            age_range[0] <= age <= age_range[1]
        ):
            errors.append("Age is outside the configured generation range.")
        patient_id = data.get("patient_id")
        if not isinstance(patient_id, str) or not patient_id.startswith("SYN-PAT-"):
            errors.append("patient_id must use the SYN-PAT- prefix.")
        if PII_FIELDS.intersection(data):
            errors.append("Personal or contact identifier fields are not permitted.")
        if not data.get("field_provenance"):
            errors.append("Profile field provenance is required.")

        categories = {value[1] for value in DIAGNOSIS_TERMS.values()}
        for diagnosis in data.get("diagnoses", []):
            if diagnosis.get("category") not in categories:
                errors.append(
                    f"Diagnosis category '{diagnosis.get('category')}' is not supported."
                )
            if not diagnosis.get("provenance"):
                errors.append("Every diagnosis requires provenance.")

        for lab in data.get("laboratory_measurements", []):
            parameter = lab.get("parameter")
            value = lab.get("value")
            is_missing = lab.get("is_missing")
            if parameter not in LAB_UNITS:
                errors.append(f"Laboratory parameter '{parameter}' is not supported.")
            elif lab.get("unit") != LAB_UNITS[parameter]:
                errors.append(f"Unit for {parameter} is incompatible with the configured unit.")
            if is_missing and value is not None:
                errors.append(f"Missing laboratory value {parameter} must remain null.")
            if not is_missing and (
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or not math.isfinite(value)
            ):
                errors.append(f"Present laboratory value {parameter} must be numeric.")
            if not lab.get("provenance"):
                errors.append(f"Laboratory value {parameter} requires provenance.")

        for medication in data.get("medications", []):
            if medication.get("status") not in MEDICATION_STATUSES:
                errors.append(
                    f"Medication status '{medication.get('status')}' is not allowed."
                )
            if not medication.get("provenance"):
                errors.append("Every medication requires provenance.")

        anthropometrics = data.get("anthropometrics", {})
        height = anthropometrics.get("height_cm")
        weight = anthropometrics.get("weight_kg")
        bmi = anthropometrics.get("bmi")
        for field, value in (("height_cm", height), ("weight_kg", weight)):
            if value is not None and (
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or value <= 0
            ):
                errors.append(f"{field} must be positive when present.")
        if bmi is not None and (
            not isinstance(bmi, (int, float))
            or isinstance(bmi, bool)
            or bmi <= 0
        ):
            errors.append("BMI must be positive when present.")
        bmi_provenance = anthropometrics.get("bmi_provenance", {})
        if bmi_provenance.get("provenance") == "DERIVED":
            if height is None or weight is None:
                errors.append("Derived BMI requires height and weight.")
            elif bmi is not None:
                expected = weight / ((height / 100) ** 2)
                if not math.isclose(bmi, expected, abs_tol=0.11):
                    errors.append("Derived BMI is inconsistent with height and weight.")
        if bmi is None:
            warnings.append("BMI is explicitly missing.")
        medical_history = data.get("medical_history", {})
        for field in (
            "smoking_status",
            "alcohol_use_status",
            "pregnancy_status",
            "breastfeeding_status",
        ):
            if field in medical_history and medical_history[field] == "UNKNOWN":
                warnings.append(f"{field} is explicitly unknown.")

        return ValidationResult(
            is_valid=not errors,
            errors=errors,
            warnings=warnings,
            validation_version=VALIDATION_VERSION,
        )

    def validate_cohort(
        self,
        profiles: list[SyntheticPatientProfile | dict[str, Any]],
    ) -> ValidationResult:
        errors: list[str] = []
        warnings: list[str] = []
        patient_results = [self.validate_profile(profile) for profile in profiles]
        for result in patient_results:
            errors.extend(result.errors)
            warnings.extend(result.warnings)
        ids = [
            (
                profile.patient_id
                if isinstance(profile, SyntheticPatientProfile)
                else profile.get("patient_id")
            )
            for profile in profiles
        ]
        duplicate_ids = [item for item, count in Counter(ids).items() if count > 1]
        if duplicate_ids:
            errors.append("Patient IDs must be unique within a cohort.")
        return ValidationResult(
            is_valid=not errors,
            errors=sorted(set(errors)),
            warnings=sorted(set(warnings)),
            validation_version=VALIDATION_VERSION,
        )
