from __future__ import annotations

from dataclasses import dataclass
import hashlib
import random
import secrets
from datetime import datetime, timezone
from typing import Any

from app.schemas.synthetic_schema import (
    CohortGenerationRequest,
    DiagnosisRecord,
    LaboratoryMeasurement,
    MedicationRecord,
    Provenance,
    SyntheticPatientProfile,
)


GENERATOR_VERSION = "1.0"
GENERATION_CONFIGURATION_VERSION = "1.0"

DIAGNOSIS_TERMS: dict[str, tuple[str, str]] = {
    "TYPE_2_DIABETES": ("Type 2 diabetes mellitus", "ENDOCRINE"),
    "TYPE_1_DIABETES": ("Type 1 diabetes mellitus", "ENDOCRINE"),
    "HYPERTENSION": ("Hypertension", "CARDIOVASCULAR"),
    "CKD": ("Chronic kidney disease", "RENAL"),
    "HEART_FAILURE": ("Heart failure", "CARDIOVASCULAR"),
    "ASTHMA": ("Asthma", "RESPIRATORY"),
    "COPD": ("COPD", "RESPIRATORY"),
    "OBESITY": ("Obesity", "METABOLIC"),
    "CAD": ("Coronary artery disease", "CARDIOVASCULAR"),
    "DYSLIPIDEMIA": ("Dyslipidemia", "METABOLIC"),
}

LAB_UNITS = {
    "HbA1c": "%",
    "Fasting blood glucose": "mg/dL",
    "Serum creatinine": "mg/dL",
    "Creatinine clearance": "mL/min",
    "eGFR": "mL/min/1.73m2",
    "Hemoglobin": "g/dL",
    "ALT": "U/L",
    "AST": "U/L",
    "Total bilirubin": "mg/dL",
    "Platelet count": "10^3/uL",
    "Total cholesterol": "mg/dL",
    "LDL cholesterol": "mg/dL",
    "HDL cholesterol": "mg/dL",
    "Triglycerides": "mg/dL",
    "Potassium": "mmol/L",
    "Systolic blood pressure": "mmHg",
    "Diastolic blood pressure": "mmHg",
}

SCENARIO_PRIMARY = {
    "T2DM": "TYPE_2_DIABETES",
    "CKD": "CKD",
    "HYPERTENSION": "HYPERTENSION",
    "GENERAL_COHORT": None,
}

SCENARIO_LABS: dict[str, tuple[tuple[str, float, float], ...]] = {
    "T2DM": (
        ("HbA1c", 6.2, 11.2),
        ("Fasting blood glucose", 95.0, 280.0),
        ("Serum creatinine", 0.6, 2.2),
        ("eGFR", 28.0, 120.0),
        ("Creatinine clearance", 35.0, 130.0),
    ),
    "CKD": (
        ("eGFR", 18.0, 88.0),
        ("Serum creatinine", 0.9, 4.8),
        ("Hemoglobin", 8.5, 15.5),
        ("Potassium", 3.5, 5.7),
    ),
    "HYPERTENSION": (
        ("Systolic blood pressure", 108.0, 178.0),
        ("Diastolic blood pressure", 68.0, 112.0),
    ),
    "GENERAL_COHORT": (
        ("HbA1c", 5.0, 11.2),
        ("Fasting blood glucose", 75.0, 280.0),
        ("Serum creatinine", 0.5, 4.8),
        ("eGFR", 18.0, 125.0),
        ("Hemoglobin", 8.5, 17.0),
        ("ALT", 10.0, 90.0),
        ("AST", 10.0, 80.0),
        ("Total bilirubin", 0.2, 2.0),
        ("Platelet count", 90.0, 420.0),
        ("LDL cholesterol", 65.0, 190.0),
    ),
}

SCENARIO_MEDICATIONS = {
    "T2DM": (("Metformin", "ANTIDIABETIC"), ("Insulin", "ANTIDIABETIC")),
    "CKD": (("Losartan", "ANTIHYPERTENSIVE"), ("Furosemide", "DIURETIC")),
    "HYPERTENSION": (
        ("Amlodipine", "ANTIHYPERTENSIVE"),
        ("Losartan", "ANTIHYPERTENSIVE"),
    ),
    "GENERAL_COHORT": (
        ("Atorvastatin", "LIPID_LOWERING"),
        ("Aspirin", "ANTIPLATELET"),
        ("Salbutamol", "BRONCHODILATOR"),
    ),
}


@dataclass(frozen=True)
class GenerationConfiguration:
    age_range: tuple[int, int] = (18, 85)
    height_cm_range: tuple[float, float] = (145.0, 195.0)
    weight_kg_range: tuple[float, float] = (45.0, 140.0)
    version: str = GENERATION_CONFIGURATION_VERSION


class SyntheticProfileGenerator:
    def __init__(self, configuration: GenerationConfiguration | None = None):
        self.configuration = configuration or GenerationConfiguration()

    def generate_cohort(
        self,
        request: CohortGenerationRequest,
        *,
        generated_at: datetime | None = None,
        cohort_token: str | None = None,
    ) -> tuple[str, int, list[SyntheticPatientProfile], dict[str, Any]]:
        seed = request.random_seed if request.random_seed is not None else secrets.randbelow(
            2_147_483_648
        )
        timestamp = generated_at or datetime.now(timezone.utc)
        token = cohort_token or hashlib.sha256(
            f"{request.scenario}:{request.profile_type}:{seed}:{timestamp.isoformat()}".encode()
        ).hexdigest()[:12].upper()
        cohort_id = f"SYN-COHORT-{token}"
        randomizer = random.Random(seed)
        profiles = [
            self._generate_patient(
                request,
                index,
                cohort_id,
                seed,
                timestamp,
                randomizer,
            )
            for index in range(1, request.patient_count + 1)
        ]
        configuration = {
            "version": self.configuration.version,
            "age_range": list(self.configuration.age_range),
            "height_cm_range": list(self.configuration.height_cm_range),
            "weight_kg_range": list(self.configuration.weight_kg_range),
            "include_missing_values": request.include_missing_values,
            "distribution_note": (
                "Illustrative discrete and uniform synthetic testing distributions; "
                "not epidemiological estimates."
            ),
        }
        return cohort_id, seed, profiles, configuration

    def _provenance(
        self,
        request: CohortGenerationRequest,
        seed: int,
        timestamp: datetime,
        state: str = "GENERATED",
        source_field: str | None = None,
    ) -> Provenance:
        method = "synthetic_rule" if state == "DERIVED" else "synthetic_random_generator"
        if state == "MISSING":
            method = "missing_value"
        return Provenance(
            method=method,
            scenario=request.scenario,
            random_seed=seed,
            generator_version=GENERATOR_VERSION,
            generated_at=timestamp,
            provenance=state,
            source_field=source_field,
        )

    def _diagnosis(
        self,
        category: str,
        request: CohortGenerationRequest,
        seed: int,
        timestamp: datetime,
        randomizer: random.Random,
        *,
        primary: bool,
    ) -> DiagnosisRecord:
        name, diagnosis_category = DIAGNOSIS_TERMS[category]
        duration = randomizer.randint(0, 240)
        severity = None
        return DiagnosisRecord(
            name=name,
            category=diagnosis_category,
            is_primary=primary,
            status="SYNTHETIC_CONFIRMED",
            duration_months=duration,
            severity_or_stage=severity,
            provenance=self._provenance(request, seed, timestamp),
        )

    def _generate_patient(
        self,
        request: CohortGenerationRequest,
        index: int,
        cohort_id: str,
        seed: int,
        timestamp: datetime,
        randomizer: random.Random,
    ) -> SyntheticPatientProfile:
        patient_id = f"SYN-PAT-{hashlib.sha256(f'{cohort_id}:{index}'.encode()).hexdigest()[:10].upper()}"
        primary_category = SCENARIO_PRIMARY[request.scenario]
        if primary_category is None:
            primary_category = randomizer.choice(tuple(DIAGNOSIS_TERMS))
        diagnoses = [
            self._diagnosis(
                primary_category,
                request,
                seed,
                timestamp,
                randomizer,
                primary=True,
            )
        ]

        has_complexity = request.profile_type in {
            "MULTIPLE_COMORBIDITY",
            "COMPLEX",
            "GENERAL_COHORT",
        }
        if request.profile_type in {"COMPLETE", "MULTIPLE_COMORBIDITY", "COMPLEX"}:
            excluded = {primary_category}
            if primary_category in {"TYPE_1_DIABETES", "TYPE_2_DIABETES"}:
                excluded.update({"TYPE_1_DIABETES", "TYPE_2_DIABETES"})
            candidate_categories = [item for item in DIAGNOSIS_TERMS if item not in excluded]
            count = 2 if has_complexity else randomizer.randint(0, 1)
            for category in randomizer.sample(candidate_categories, k=count):
                diagnoses.append(
                    self._diagnosis(
                        category,
                        request,
                        seed,
                        timestamp,
                        randomizer,
                        primary=False,
                    )
                )

        age = randomizer.randint(*self.configuration.age_range)
        sex = randomizer.choice(["FEMALE", "MALE", "UNSPECIFIED"])
        gender_identity = (
            randomizer.choice(["WOMAN", "MAN", "NON_BINARY", "UNSPECIFIED"])
            if request.profile_type != "BASIC"
            else None
        )
        broad_region = randomizer.choice(["NORTH_AMERICA", "EUROPE", "ASIA", None])

        anthropometrics: dict[str, Any] = {
            "height_cm": None,
            "height_provenance": self._provenance(
                request, seed, timestamp, "MISSING"
            ).model_dump(mode="json"),
            "weight_kg": None,
            "weight_provenance": self._provenance(
                request, seed, timestamp, "MISSING"
            ).model_dump(mode="json"),
            "bmi": None,
            "bmi_provenance": self._provenance(
                request, seed, timestamp, "MISSING"
            ).model_dump(mode="json"),
        }
        if request.profile_type != "BASIC":
            height = round(randomizer.uniform(*self.configuration.height_cm_range), 1)
            weight = round(randomizer.uniform(*self.configuration.weight_kg_range), 1)
            anthropometrics.update(
                {
                    "height_cm": height,
                    "height_provenance": self._provenance(
                        request, seed, timestamp
                    ).model_dump(mode="json"),
                    "weight_kg": weight,
                    "weight_provenance": self._provenance(
                        request, seed, timestamp
                    ).model_dump(mode="json"),
                    "bmi": round(weight / ((height / 100) ** 2), 1),
                    "bmi_provenance": self._provenance(
                        request,
                        seed,
                        timestamp,
                        "DERIVED",
                        "height_cm,weight_kg",
                    ).model_dump(mode="json"),
                }
            )

        labs = self._generate_labs(request, seed, timestamp, randomizer)
        medications = (
            self._generate_medications(request, seed, timestamp, randomizer)
            if request.profile_type != "BASIC"
            else []
        )
        smoking = randomizer.choice(["YES", "NO", "UNKNOWN"])
        generated_categories = {
            item.category: item.name for item in diagnoses
        }
        condition_status = lambda category: (
            "YES" if category in generated_categories.values() else "UNKNOWN"
        )
        medical_history = {
            "comorbidities": [item.name for item in diagnoses if not item.is_primary],
            "previous_treatments": [],
            "previous_surgeries_or_procedures": [],
            "relevant_medical_history": [],
            "smoking_status": smoking,
            "alcohol_use_status": randomizer.choice(["YES", "NO", "UNKNOWN"]),
            "type_2_diabetes_status": condition_status("Type 2 diabetes mellitus"),
            "chronic_kidney_disease_status": condition_status(
                "Chronic kidney disease"
            ),
            "hypertension_status": condition_status("Hypertension"),
            "dyslipidemia_status": condition_status("Dyslipidemia"),
            "pregnancy_status": (
                randomizer.choice(["YES", "NO", "UNKNOWN"])
                if sex == "FEMALE" and age <= 50
                else "NOT_APPLICABLE"
            ),
            "breastfeeding_status": (
                randomizer.choice(["YES", "NO", "UNKNOWN"])
                if sex == "FEMALE" and age <= 50
                else "NOT_APPLICABLE"
            ),
            "history_provenance": self._provenance(
                request, seed, timestamp
            ).model_dump(mode="json"),
        }
        field_provenance = {
            field: self._provenance(request, seed, timestamp)
            for field in (
                "age",
                "sex_recorded",
                "gender_identity",
                "broad_region",
                "is_synthetic",
                "anthropometrics",
                "medical_history",
            )
        }
        if gender_identity is None:
            field_provenance["gender_identity"] = self._provenance(
                request, seed, timestamp, "MISSING"
            )
        completeness = (
            "BASIC"
            if request.profile_type == "BASIC"
            else "INCOMPLETE"
            if request.profile_type in {"INCOMPLETE", "COMPLEX"}
            or any(lab.is_missing for lab in labs)
            else "COMPLETE"
        )
        return SyntheticPatientProfile(
            patient_id=patient_id,
            cohort_id=cohort_id,
            profile_type=request.profile_type,
            age=age,
            sex_recorded=sex,
            gender_identity=gender_identity,
            broad_region=broad_region,
            generated_at=timestamp,
            generator_version=GENERATOR_VERSION,
            generation_configuration_version=self.configuration.version,
            random_seed=seed,
            diagnoses=diagnoses,
            laboratory_measurements=labs,
            medications=medications,
            anthropometrics=anthropometrics,
            medical_history=medical_history,
            field_provenance=field_provenance,
            data_completeness=completeness,
        )

    def _generate_labs(
        self,
        request: CohortGenerationRequest,
        seed: int,
        timestamp: datetime,
        randomizer: random.Random,
    ) -> list[LaboratoryMeasurement]:
        if request.profile_type == "BASIC":
            return []
        measurements: list[LaboratoryMeasurement] = []
        for parameter, lower, upper in SCENARIO_LABS[request.scenario]:
            value = round(randomizer.uniform(lower, upper), 2)
            if request.profile_type == "BOUNDARY_VALUE":
                value = lower if randomizer.choice([True, False]) else upper
            force_missing = request.profile_type == "INCOMPLETE" and randomizer.random() < 0.5
            optional_missing = request.include_missing_values and randomizer.random() < 0.08
            is_missing = force_missing or optional_missing
            measurements.append(
                LaboratoryMeasurement(
                    parameter=parameter,
                    value=None if is_missing else value,
                    unit=LAB_UNITS[parameter],
                    measurement_time="-7 to 0 days",
                    reference_range=None,
                    is_missing=is_missing,
                    provenance=self._provenance(
                        request,
                        seed,
                        timestamp,
                        "MISSING" if is_missing else "GENERATED",
                    ),
                )
            )
        return measurements

    def _generate_medications(
        self,
        request: CohortGenerationRequest,
        seed: int,
        timestamp: datetime,
        randomizer: random.Random,
    ) -> list[MedicationRecord]:
        name, category = randomizer.choice(SCENARIO_MEDICATIONS[request.scenario])
        status = randomizer.choice(["SYNTHETIC_CURRENT", "SYNTHETIC_HISTORICAL"])
        duration = randomizer.randint(1, 84)
        return [
            MedicationRecord(
                name=name,
                category=category,
                status=status,
                duration_months=duration,
                start_time=f"-{duration} months",
                end_time=None if status == "SYNTHETIC_CURRENT" else "0 months",
                provenance=self._provenance(request, seed, timestamp),
            )
        ]
