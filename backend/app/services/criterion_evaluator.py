from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Literal, Protocol


CriterionStatus = Literal["MET", "NOT_MET", "UNKNOWN", "NEEDS_REVIEW"]


class CriterionLike(Protocol):
    id: int
    criterion_type: str
    category: str
    original_text: str
    normalized_text: str
    extracted_value: float | None
    operator: str | None
    unit: str | None
    lower_bound: float | None
    upper_bound: float | None
    clinical_concept: str | None
    logical_relationship: str
    review_status: str
    review_reason: str | None


@dataclass(frozen=True)
class CriterionEvaluation:
    status: CriterionStatus
    criterion_type: str
    patient_value: str | None
    patient_unit: str | None
    criterion_threshold: str | None
    comparison_operator: str | None
    review_reason: str | None
    evaluation_method: str


_LAB_PARAMETER_ALIASES = (
    (("hba1c", "glycated hemoglobin", "a1c"), "HbA1c"),
    (("blood glucose", "glucose"), "Fasting blood glucose"),
    (("creatinine clearance",), "Creatinine clearance"),
    (("serum creatinine", "creatinine"), "Serum creatinine"),
    (("egfr", "estimated glomerular filtration rate"), "eGFR"),
    (("hemoglobin", "haemoglobin"), "Hemoglobin"),
    (("alt", "alanine aminotransferase"), "ALT"),
    (("ast", "aspartate aminotransferase"), "AST"),
    (("bilirubin",), "Total bilirubin"),
    (("platelet", "platelets"), "Platelet count"),
    (("total cholesterol",), "Total cholesterol"),
    (("ldl",), "LDL cholesterol"),
    (("hdl",), "HDL cholesterol"),
    (("triglyceride",), "Triglycerides"),
    (("potassium",), "Potassium"),
    (("systolic blood pressure",), "Systolic blood pressure"),
    (("diastolic blood pressure",), "Diastolic blood pressure"),
)

_DIAGNOSIS_ALIASES = (
    (
        ("type 2 diabetes", "type ii diabetes", "t2dm"),
        "Type 2 diabetes mellitus",
    ),
    (("type 1 diabetes", "type i diabetes", "t1dm"), "Type 1 diabetes mellitus"),
    (("chronic kidney disease", "ckd"), "Chronic kidney disease"),
    (("hypertension", "high blood pressure"), "Hypertension"),
    (("heart failure",), "Heart failure"),
    (("asthma",), "Asthma"),
    (("chronic obstructive pulmonary", "copd"), "COPD"),
    (("obesity",), "Obesity"),
    (("coronary artery disease", "coronary heart disease", "cad"), "Coronary artery disease"),
    (("dyslipidemia",), "Dyslipidemia"),
)

_HISTORY_CONDITIONS = (
    (("type 2 diabetes", "type ii diabetes", "t2dm"), "type_2_diabetes_status"),
    (("chronic kidney disease", "ckd"), "chronic_kidney_disease_status"),
    (("hypertension", "high blood pressure"), "hypertension_status"),
    (("dyslipidemia",), "dyslipidemia_status"),
)

_SENSITIVE_CONDITIONS = (
    (("pregnancy", "pregnant"), "pregnancy_status"),
    (("breastfeeding", "lactating", "nursing"), "breastfeeding_status"),
)


class CriterionEvaluator:
    def evaluate(self, criterion: CriterionLike, patient: Any) -> CriterionEvaluation:
        if criterion.review_status in {"NEEDS_REVIEW", "REJECTED"}:
            reason = criterion.review_reason
            if criterion.review_status == "REJECTED":
                reason = "The source extraction marked this criterion as rejected."
            return self._review(
                criterion,
                reason or "The source extraction requires human review.",
            )
        if criterion.criterion_type not in {"INCLUSION", "EXCLUSION"}:
            return self._review(
                criterion, "The criterion is not clearly classified as inclusion or exclusion."
            )
        if self._is_family_history(criterion.normalized_text):
            return self._review(
                criterion,
                "The criterion refers to family history, but the synthetic profile "
                "records only the synthetic patient's own medical history.",
            )
        if self._has_temporal_requirement(criterion.normalized_text):
            return self._review(
                criterion,
                "The criterion includes a temporal requirement that cannot be "
                "verified from the available synthetic measurement-time "
                "representation.",
            )
        if self._has_unhandled_combined_logic(criterion):
            return self._review(
                criterion,
                "The criterion contains combined clinical conditions that are "
                "not represented by a safe logical expression tree.",
            )
        if criterion.logical_relationship in {"AND", "OR"}:
            return self._review(
                criterion,
                "Combined logical conditions cannot be safely evaluated with this criterion representation.",
            )
        if criterion.logical_relationship == "NOT":
            if not self._has_simple_negation(criterion):
                return self._review(
                    criterion, "The NOT relationship is not explicit enough for safe evaluation."
                )

        if self._has_stage_requirement(criterion.normalized_text):
            if self._match_parameter(criterion) is not None:
                return self._review(
                    criterion,
                    "The criterion combines a laboratory comparison with a "
                    "disease-stage condition. The stage cannot be inferred from "
                    "the laboratory value.",
                )
            return self._severity_evaluation(criterion, patient)

        category = criterion.category
        if category == "AGE":
            return self._numeric_evaluation(
                criterion, patient, "age", float(patient.age), "years"
            )
        if category in {"LABORATORY", "ORGAN_FUNCTION"}:
            return self._laboratory_evaluation(criterion, patient)
        if category == "BODY_MEASUREMENTS":
            return self._body_measurement_evaluation(criterion, patient)
        if category == "DIAGNOSIS":
            return self._diagnosis_evaluation(criterion, patient)
        if category == "DISEASE_SEVERITY":
            return self._severity_evaluation(criterion, patient)
        if category == "MEDICATION":
            return self._medication_evaluation(criterion, patient)
        if category in {"MEDICAL_HISTORY", "COMORBIDITY"}:
            return self._medical_history_evaluation(criterion, patient)
        if category in {"PREGNANCY", "BREASTFEEDING"}:
            return self._sensitive_evaluation(criterion, patient)
        if category == "DEMOGRAPHIC":
            return self._demographic_evaluation(criterion, patient)
        return self._review(
            criterion,
            f"The clinical category {category} is not supported by the deterministic matching rules.",
        )

    def classify_overall(
        self, evaluations: list[CriterionEvaluation]
    ) -> Literal["POTENTIAL_MATCH", "NEEDS_REVIEW", "NOT_MATCHED"]:
        statuses = [item.status for item in evaluations]
        if not statuses:
            return "NEEDS_REVIEW"
        if "NOT_MET" in statuses:
            return "NOT_MATCHED"
        if "UNKNOWN" in statuses or "NEEDS_REVIEW" in statuses:
            return "NEEDS_REVIEW"
        return "POTENTIAL_MATCH"

    def _review(
        self, criterion: CriterionLike, reason: str
    ) -> CriterionEvaluation:
        return CriterionEvaluation(
            status="NEEDS_REVIEW",
            criterion_type=criterion.criterion_type,
            patient_value=None,
            patient_unit=None,
            criterion_threshold=self._threshold(criterion),
            comparison_operator=criterion.operator,
            review_reason=reason,
            evaluation_method="human_review_required",
        )

    def _numeric_evaluation(
        self,
        criterion: CriterionLike,
        patient: Any,
        field_name: str,
        value: float | None,
        unit: str,
    ) -> CriterionEvaluation:
        del patient
        if value is None:
            return self._unknown(
                criterion,
                f"The synthetic patient profile does not record {field_name}.",
                evaluation_method=f"{field_name}_comparison",
            )
        if not self._units_compatible(criterion.unit, unit):
            return self._review(
                criterion,
                self._unit_reason(criterion.unit, unit),
            )
        comparison = self._compare(value, criterion)
        if comparison is None:
            return self._review(
                criterion,
                "The numerical operator or threshold is incomplete or unsupported.",
            )
        return CriterionEvaluation(
            status=self._apply_criterion_type(criterion, comparison),
            criterion_type=criterion.criterion_type,
            patient_value=self._format_number(value),
            patient_unit=unit,
            criterion_threshold=self._threshold(criterion),
            comparison_operator=criterion.operator,
            review_reason=None,
            evaluation_method=f"{field_name}_numeric_comparison",
        )

    def _laboratory_evaluation(
        self, criterion: CriterionLike, patient: Any
    ) -> CriterionEvaluation:
        parameter = self._match_parameter(criterion)
        if parameter is None:
            return self._review(
                criterion,
                "The laboratory or organ-function concept is not in the supported parameter dictionary.",
            )
        measurement = next(
            (
                item
                for item in patient.laboratory_measurements
                if item.parameter.casefold() == parameter.casefold()
            ),
            None,
        )
        if measurement is None or measurement.is_missing or measurement.value is None:
            return self._unknown(
                criterion,
                f"The synthetic profile has no available {parameter} measurement.",
                evaluation_method="laboratory_numeric_comparison",
            )
        if not measurement.unit:
            return self._review(
                criterion,
                f"The recorded {parameter} value has no unit and cannot be compared safely.",
            )
        if not criterion.unit:
            return self._review(
                criterion,
                f"The criterion has no recognized unit for {parameter}.",
            )
        if not self._units_compatible(criterion.unit, measurement.unit):
            return self._review(
                criterion,
                self._unit_reason(criterion.unit, measurement.unit),
            )
        comparison = self._compare(measurement.value, criterion)
        if comparison is None:
            return self._review(
                criterion,
                "The laboratory criterion has an incomplete or unsupported comparison operator.",
            )
        return CriterionEvaluation(
            status=self._apply_criterion_type(criterion, comparison),
            criterion_type=criterion.criterion_type,
            patient_value=self._format_number(measurement.value),
            patient_unit=measurement.unit,
            criterion_threshold=self._threshold(criterion),
            comparison_operator=criterion.operator,
            review_reason=None,
            evaluation_method="laboratory_numeric_comparison",
        )

    def _body_measurement_evaluation(
        self, criterion: CriterionLike, patient: Any
    ) -> CriterionEvaluation:
        text = self._search_text(criterion)
        fields = (
            (("body mass index", "bmi"), "bmi", "kg/m2"),
            (("body weight", "weight"), "weight_kg", "kg"),
            (("height",), "height_cm", "cm"),
        )
        for aliases, field, unit in fields:
            if any(alias in text for alias in aliases):
                value = patient.anthropometrics.get(field)
                return self._numeric_evaluation(
                    criterion, patient, field, float(value) if value is not None else None, unit
                )
        return self._review(
            criterion,
            "The body measurement concept is not explicitly supported by the patient profile.",
        )

    def _diagnosis_evaluation(
        self, criterion: CriterionLike, patient: Any
    ) -> CriterionEvaluation:
        diagnosis = self._match_alias(self._search_text(criterion), _DIAGNOSIS_ALIASES)
        if diagnosis is None:
            return self._review(
                criterion,
                "The diagnosis does not have an approved, unambiguous synthetic-data mapping.",
            )
        matching = next(
            (
                item
                for item in patient.diagnoses
                if item.name.casefold() == diagnosis.casefold()
            ),
            None,
        )
        if matching is None:
            return self._unknown(
                criterion,
                f"The synthetic profile does not explicitly record {diagnosis}.",
                evaluation_method="diagnosis_concept_match",
            )
        if matching.status == "UNKNOWN":
            return self._unknown(
                criterion,
                f"The synthetic profile marks the status of {diagnosis} as UNKNOWN.",
                evaluation_method="diagnosis_concept_match",
            )
        present = matching.status in {"SYNTHETIC_CONFIRMED", "SYNTHETIC_HISTORICAL"}
        return CriterionEvaluation(
            status=self._apply_criterion_type(criterion, present),
            criterion_type=criterion.criterion_type,
            patient_value=f"{matching.name} ({matching.status})",
            patient_unit=None,
            criterion_threshold=diagnosis,
            comparison_operator=None,
            review_reason=None,
            evaluation_method="diagnosis_concept_match",
        )

    def _severity_evaluation(
        self, criterion: CriterionLike, patient: Any
    ) -> CriterionEvaluation:
        diagnosis = self._match_alias(self._search_text(criterion), _DIAGNOSIS_ALIASES)
        stage_match = re.search(
            r"\b(?:stage|severity)\s*[:=-]?\s*([a-z0-9-]+)\b",
            self._search_text(criterion),
            re.IGNORECASE,
        )
        if diagnosis is None or stage_match is None:
            return self._review(
                criterion,
                "The severity or stage criterion is ambiguous or lacks an explicitly supported diagnosis and stage.",
            )
        patient_diagnosis = next(
            (
                item
                for item in patient.diagnoses
                if item.name.casefold() == diagnosis.casefold()
            ),
            None,
        )
        if (
            patient_diagnosis is None
            or not patient_diagnosis.severity_or_stage
        ):
            return self._unknown(
                criterion,
                f"The synthetic profile does not explicitly record a stage or severity for {diagnosis}.",
                evaluation_method="explicit_stage_match",
            )
        if patient_diagnosis.status == "UNKNOWN":
            return self._unknown(
                criterion,
                f"The synthetic profile marks the status of {diagnosis} as "
                "UNKNOWN, so its recorded stage cannot establish the criterion.",
                evaluation_method="explicit_stage_match",
            )
        required = self._normalize_stage(stage_match.group(1))
        recorded = self._normalize_stage(patient_diagnosis.severity_or_stage)
        matches = required == recorded
        return CriterionEvaluation(
            status=self._apply_criterion_type(criterion, matches),
            criterion_type=criterion.criterion_type,
            patient_value=patient_diagnosis.severity_or_stage,
            patient_unit=None,
            criterion_threshold=f"{diagnosis} {stage_match.group(0)}",
            comparison_operator="=",
            review_reason=None,
            evaluation_method="explicit_stage_match",
        )

    def _medication_evaluation(
        self, criterion: CriterionLike, patient: Any
    ) -> CriterionEvaluation:
        text = self._search_text(criterion)
        if re.search(
            r"\b(twice|once|daily|weekly|hourly|dose|dosage|route|tablet|capsule|"
            r"washout|for at least|for at most|duration|prior|previous|history|"
            r"every|days?|weeks?|months?|bid|tid|qid|qd|qod|prn|oral|injection|"
            r"infusion)\b|"
            r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|iu|ml)\b",
            text,
        ):
            return self._review(
                criterion,
                "The medication criterion includes dose, frequency, duration, "
                "route, or timing logic not represented by the synthetic profile.",
            )
        candidates = [
            item
            for item in patient.medications
            if item.name.casefold() in text or item.category.casefold().replace("_", " ") in text
        ]
        if not candidates:
            known_names = (
                "metformin",
                "insulin",
                "amlodipine",
                "losartan",
                "atorvastatin",
                "aspirin",
                "furosemide",
                "salbutamol",
            )
            specified = next((name for name in known_names if name in text), None)
            if specified is not None:
                if patient.data_completeness in {"BASIC", "INCOMPLETE"}:
                    return self._unknown(
                        criterion,
                        f"The profile does not provide complete medication information for {specified}.",
                        evaluation_method="medication_status_match",
                    )
                return CriterionEvaluation(
                    status=self._apply_criterion_type(criterion, False),
                    criterion_type=criterion.criterion_type,
                    patient_value="NO RECORDED MATCH",
                    patient_unit=None,
                    criterion_threshold=specified,
                    comparison_operator=None,
                    review_reason=None,
                    evaluation_method="medication_status_match",
                )
            return self._review(
                criterion,
                "The medication criterion does not identify a supported medication or category explicitly enough for safe evaluation.",
            )
        statuses = {item.status for item in candidates}
        if statuses & {"UNKNOWN", "MISSING"} or candidates[0].is_missing:
            return self._unknown(
                criterion,
                "The synthetic profile does not establish the current medication status.",
                evaluation_method="medication_status_match",
            )
        current = "SYNTHETIC_CURRENT" in statuses
        item = next(
            (candidate for candidate in candidates if candidate.status == "SYNTHETIC_CURRENT"),
            candidates[0],
        )
        return CriterionEvaluation(
            status=self._apply_criterion_type(criterion, current),
            criterion_type=criterion.criterion_type,
            patient_value=f"{item.name} ({item.status})",
            patient_unit=None,
            criterion_threshold=item.name,
            comparison_operator="CURRENT_USE",
            review_reason=None,
            evaluation_method="medication_status_match",
        )

    def _medical_history_evaluation(
        self, criterion: CriterionLike, patient: Any
    ) -> CriterionEvaluation:
        text = self._search_text(criterion)
        field = self._match_alias(text, _HISTORY_CONDITIONS, return_key=True)
        if field is None:
            return self._review(
                criterion,
                "The medical-history condition does not have an approved explicit field in the synthetic profile.",
            )
        state = patient.medical_history.get(field)
        condition_name = field.removesuffix("_status").replace("_", " ")
        if state is None or state in {"UNKNOWN", "NOT_APPLICABLE"}:
            return self._unknown(
                criterion,
                f"The synthetic medical history marks {condition_name} as {state or 'missing'}.",
                evaluation_method="explicit_medical_history_status",
            )
        present = state == "YES"
        return CriterionEvaluation(
            status=self._apply_criterion_type(criterion, present),
            criterion_type=criterion.criterion_type,
            patient_value=state,
            patient_unit=None,
            criterion_threshold=condition_name,
            comparison_operator="PRESENT",
            review_reason=None,
            evaluation_method="explicit_medical_history_status",
        )

    def _sensitive_evaluation(
        self, criterion: CriterionLike, patient: Any
    ) -> CriterionEvaluation:
        text = self._search_text(criterion)
        field = self._match_alias(text, _SENSITIVE_CONDITIONS, return_key=True)
        if field is None:
            return self._review(
                criterion,
                "The sensitive clinical condition is not explicitly supported by the profile.",
            )
        state = patient.medical_history.get(field)
        if state is None or state in {"UNKNOWN", "NOT_APPLICABLE"}:
            return self._unknown(
                criterion,
                f"The synthetic profile does not establish {field.removesuffix('_status').replace('_', ' ')}.",
                evaluation_method="explicit_sensitive_condition_status",
            )
        present = state == "YES"
        return CriterionEvaluation(
            status=self._apply_criterion_type(criterion, present),
            criterion_type=criterion.criterion_type,
            patient_value=state,
            patient_unit=None,
            criterion_threshold=field.removesuffix("_status").replace("_", " "),
            comparison_operator="PRESENT",
            review_reason=None,
            evaluation_method="explicit_sensitive_condition_status",
        )

    def _demographic_evaluation(
        self, criterion: CriterionLike, patient: Any
    ) -> CriterionEvaluation:
        text = self._search_text(criterion)
        field = None
        if "gender" in text:
            field = "gender_identity"
        elif "sex" in text:
            field = "sex_recorded"
        if field is None or not getattr(patient, field):
            return self._unknown(
                criterion,
                "The relevant demographic value is missing or the concept is unsupported.",
                evaluation_method="explicit_demographic_match",
            )
        recorded = str(getattr(patient, field))
        tokens = recorded.casefold().replace("_", " ").split()
        matches = any(token in text for token in tokens if token not in {"unspecified"})
        if not matches:
            return self._review(
                criterion,
                "The demographic condition cannot be mapped to an explicitly supported value safely.",
            )
        return CriterionEvaluation(
            status=self._apply_criterion_type(criterion, True),
            criterion_type=criterion.criterion_type,
            patient_value=recorded,
            patient_unit=None,
            criterion_threshold=recorded,
            comparison_operator="=",
            review_reason=None,
            evaluation_method="explicit_demographic_match",
        )

    def _unknown(
        self,
        criterion: CriterionLike,
        reason: str,
        *,
        evaluation_method: str,
    ) -> CriterionEvaluation:
        return CriterionEvaluation(
            status="UNKNOWN",
            criterion_type=criterion.criterion_type,
            patient_value=None,
            patient_unit=None,
            criterion_threshold=self._threshold(criterion),
            comparison_operator=criterion.operator,
            review_reason=reason,
            evaluation_method=evaluation_method,
        )

    def _compare(self, value: float, criterion: CriterionLike) -> bool | None:
        operator = criterion.operator
        threshold = criterion.extracted_value
        if operator == "BETWEEN":
            if criterion.lower_bound is None or criterion.upper_bound is None:
                return None
            return criterion.lower_bound <= value <= criterion.upper_bound
        if threshold is None:
            return None
        operations = {
            ">": lambda: value > threshold,
            ">=": lambda: value >= threshold,
            "<": lambda: value < threshold,
            "<=": lambda: value <= threshold,
            "=": lambda: value == threshold,
        }
        operation = operations.get(operator or "")
        return operation() if operation else None

    def _apply_criterion_type(
        self, criterion: CriterionLike, condition_matches: bool
    ) -> CriterionStatus:
        if criterion.logical_relationship == "NOT":
            condition_matches = not condition_matches
        if criterion.criterion_type == "EXCLUSION":
            return "NOT_MET" if condition_matches else "MET"
        return "MET" if condition_matches else "NOT_MET"

    def _threshold(self, criterion: CriterionLike) -> str | None:
        if criterion.operator == "BETWEEN":
            if criterion.lower_bound is None or criterion.upper_bound is None:
                return None
            unit = f" {criterion.unit}" if criterion.unit else ""
            return (
                f"between {self._format_number(criterion.lower_bound)} and "
                f"{self._format_number(criterion.upper_bound)}{unit}"
            )
        if criterion.operator and criterion.extracted_value is not None:
            unit = f" {criterion.unit}" if criterion.unit else ""
            return (
                f"{criterion.operator} "
                f"{self._format_number(criterion.extracted_value)}{unit}"
            )
        return criterion.clinical_concept

    @staticmethod
    def _format_number(value: float) -> str:
        return str(int(value)) if float(value).is_integer() else str(value)

    @staticmethod
    def _search_text(criterion: CriterionLike) -> str:
        return " ".join(
            filter(
                None,
                [
                    criterion.normalized_text.casefold(),
                    (criterion.clinical_concept or "").casefold(),
                ],
            )
        )

    @staticmethod
    def _has_stage_requirement(text: str) -> bool:
        return bool(
            re.search(
                r"\b(?:ckd|chronic kidney disease)\b.*\bstage\s+[a-z0-9-]+\b|"
                r"\b(?:stage|severity)\s+[a-z0-9-]+\b",
                text,
                re.IGNORECASE,
            )
        )

    @staticmethod
    def _normalize_stage(stage: Any) -> str:
        text = str(stage).casefold()
        text = re.sub(r"\b(?:stage|severity)\b", "", text)
        return re.sub(r"[\s:_()\-]+", "", text)

    @staticmethod
    def _is_family_history(text: str) -> bool:
        return bool(
            re.search(
                r"\bfamily\b|\b(?:first|second)[ -]degree\b|\brelative\b|"
                r"\bparent\b|\bsibling\b|\bmother\b|\bfather\b",
                text,
                re.IGNORECASE,
            )
        )

    @staticmethod
    def _has_temporal_requirement(text: str) -> bool:
        return bool(
            re.search(
                r"\b(within|during|before|after|within the past|past|last|prior to|"
                r"recent|recently|ago)\b",
                text,
                re.IGNORECASE,
            )
        )

    @staticmethod
    def _has_unhandled_combined_logic(criterion: CriterionLike) -> bool:
        text = criterion.normalized_text
        if criterion.operator == "BETWEEN":
            text = re.sub(
                r"\b(?:between|from)\s+[-+]?(?:\d+(?:\.\d+)?|\.\d+)"
                r".*?\b(?:and|to)\s+[-+]?(?:\d+(?:\.\d+)?|\.\d+)",
                " ",
                text,
                flags=re.IGNORECASE,
            )
        return bool(
            re.search(
                r"\b(?:and|or)\b|and/or|\+|\b(?:implies|accompanied by|"
                r"in combination with|as well as|plus)\b",
                text,
                re.IGNORECASE,
            )
        )

    @classmethod
    def _match_parameter(cls, criterion: CriterionLike) -> str | None:
        text = cls._search_text(criterion)
        for aliases, parameter in _LAB_PARAMETER_ALIASES:
            if any(re.search(rf"\b{re.escape(alias)}\b", text) for alias in aliases):
                return parameter
        return None

    @staticmethod
    def _match_alias(
        text: str,
        aliases: tuple[tuple[tuple[str, ...], str], ...],
        *,
        return_key: bool = False,
    ) -> str | None:
        del return_key
        for terms, result in aliases:
            if any(term in text for term in terms):
                return result
        return None

    @staticmethod
    def _units_compatible(criterion_unit: str | None, patient_unit: str) -> bool:
        def canonical(unit: str | None) -> str:
            if unit is None:
                return ""
            normalized = (
                unit.casefold()
                .replace(" ", "")
                .replace("²", "2")
                .replace("^", "")
                .replace("µ", "u")
            )
            aliases = {
                "ml/min/1.73m²": "ml/min/1.73m2",
                "ml/min/1.73m2": "ml/min/1.73m2",
                "kg/m²": "kg/m2",
                "mg/dl": "mg/dl",
            }
            return aliases.get(normalized, normalized)

        return canonical(criterion_unit) == canonical(patient_unit)

    @staticmethod
    def _unit_reason(criterion_unit: str | None, patient_unit: str) -> str:
        return (
            f"The criterion unit ({criterion_unit or 'missing'}) is incompatible "
            f"with the recorded unit ({patient_unit}). Units are not converted "
            "by this matching engine."
        )

    @staticmethod
    def _has_simple_negation(criterion: CriterionLike) -> bool:
        return bool(
            re.search(
                r"\b(no|without|not)\s+(?:recorded\s+)?(?:history|history of|current use|use of)\b",
                criterion.normalized_text,
                re.IGNORECASE,
            )
        )
