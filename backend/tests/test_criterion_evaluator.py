from types import SimpleNamespace

import pytest

from app.services.criterion_evaluator import CriterionEvaluator
from app.services.matching_explanation_service import explain_evaluation
from app.services.eligibility_extraction_service import (
    extract_eligibility_criteria,
)


def criterion(**overrides):
    values = {
        "id": 1,
        "criterion_type": "INCLUSION",
        "category": "AGE",
        "original_text": "Age >= 18 years",
        "normalized_text": "Age >= 18 years",
        "extracted_value": 18.0,
        "operator": ">=",
        "unit": "years",
        "lower_bound": None,
        "upper_bound": None,
        "clinical_concept": None,
        "logical_relationship": "UNKNOWN",
        "review_status": "AUTO_EXTRACTED",
        "review_reason": None,
        "extraction_id": 1,
        "extraction_version": 1,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def patient(**overrides):
    values = {
        "id": 1,
        "patient_id": "SYN-PAT-TEST",
        "age": 25,
        "laboratory_measurements": [],
        "diagnoses": [],
        "medications": [],
        "anthropometrics": {},
        "medical_history": {},
        "data_completeness": "COMPLETE",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def lab(parameter, value, unit, *, missing=False, measurement_time=None):
    return SimpleNamespace(
        parameter=parameter,
        value=value,
        unit=unit,
        is_missing=missing,
        measurement_time=measurement_time,
    )


def diagnosis(name, *, status="SYNTHETIC_CONFIRMED", stage=None):
    return SimpleNamespace(name=name, status=status, severity_or_stage=stage)


def medication(name, *, category="OTHER", status="SYNTHETIC_CURRENT", missing=False):
    return SimpleNamespace(
        name=name,
        category=category,
        status=status,
        is_missing=missing,
    )


@pytest.fixture
def evaluator():
    return CriterionEvaluator()


@pytest.mark.parametrize(
    "operator,threshold,patient_age,expected",
    [
        (">", 18, 19, "MET"),
        (">", 18, 18, "NOT_MET"),
        (">=", 18, 17, "NOT_MET"),
        (">=", 18, 18, "MET"),
        (">=", 18, 19, "MET"),
        ("<", 65, 64, "MET"),
        ("<", 65, 65, "NOT_MET"),
        ("<=", 65, 65, "MET"),
        ("<=", 65, 66, "NOT_MET"),
        ("=", 25, 25, "MET"),
        ("=", 25, 26, "NOT_MET"),
    ],
)
def test_age_operators_and_boundaries(
    evaluator, operator, threshold, patient_age, expected
):
    item = criterion(operator=operator, extracted_value=threshold)
    assert evaluator.evaluate(item, patient(age=patient_age)).status == expected


@pytest.mark.parametrize(
    "patient_age,expected",
    [(17, "NOT_MET"), (18, "MET"), (19, "MET"), (64, "MET"), (65, "MET"), (66, "NOT_MET")],
)
def test_age_between_is_inclusive(evaluator, patient_age, expected):
    item = criterion(
        operator="BETWEEN",
        extracted_value=None,
        lower_bound=18,
        upper_bound=65,
    )
    assert evaluator.evaluate(item, patient(age=patient_age)).status == expected


@pytest.mark.parametrize(
    "parameter,text,threshold,unit,value,expected",
    [
        ("HbA1c", "HbA1c >= 7%", 7, "%", 6.9, "NOT_MET"),
        ("HbA1c", "HbA1c >= 7%", 7, "%", 7, "MET"),
        ("Fasting blood glucose", "blood glucose < 126 mg/dL", 126, "mg/dL", 130, "NOT_MET"),
        ("Serum creatinine", "serum creatinine <= 1.5 mg/dL", 1.5, "mg/dL", 1.5, "MET"),
        ("Creatinine clearance", "creatinine clearance >= 30 mL/min", 30, "mL/min", 29, "NOT_MET"),
        ("eGFR", "eGFR >= 45 mL/min/1.73m2", 45, "mL/min/1.73m2", 45, "MET"),
        ("Hemoglobin", "hemoglobin > 10 g/dL", 10, "g/dL", 11, "MET"),
        ("ALT", "ALT <= 40 U/L", 40, "U/L", 40, "MET"),
        ("AST", "AST <= 40 U/L", 40, "U/L", 41, "NOT_MET"),
        ("Total bilirubin", "bilirubin < 2 mg/dL", 2, "mg/dL", 1.8, "MET"),
        ("Platelet count", "platelets >= 100 10^3/uL", 100, "10^3/uL", 99, "NOT_MET"),
        ("LDL cholesterol", "LDL cholesterol < 130 mg/dL", 130, "mg/dL", 120, "MET"),
    ],
)
def test_supported_laboratory_comparisons(
    evaluator, parameter, text, threshold, unit, value, expected
):
    operator = next(symbol for symbol in (">=", "<=", ">", "<") if symbol in text)
    item = criterion(
        category="LABORATORY",
        normalized_text=text,
        original_text=text,
        extracted_value=threshold,
        operator=operator,
        unit=unit,
    )
    result = evaluator.evaluate(
        item,
        patient(laboratory_measurements=[lab(parameter, value, unit)]),
    )
    assert result.status == expected
    assert result.patient_value == str(value)


def test_laboratory_range(evaluator):
    item = criterion(
        category="LABORATORY",
        normalized_text="HbA1c between 7% and 10%",
        extracted_value=None,
        operator="BETWEEN",
        lower_bound=7,
        upper_bound=10,
        unit="%",
    )
    assert evaluator.evaluate(
        item, patient(laboratory_measurements=[lab("HbA1c", 8, "%")])
    ).status == "MET"


def test_missing_laboratory_value_is_unknown(evaluator):
    item = criterion(
        category="LABORATORY",
        normalized_text="HbA1c >= 7%",
        unit="%",
    )
    result = evaluator.evaluate(item, patient())
    assert result.status == "UNKNOWN"
    assert "no available HbA1c" in result.review_reason


def test_explicitly_missing_laboratory_value_is_unknown(evaluator):
    item = criterion(category="LABORATORY", normalized_text="HbA1c >= 7%", unit="%")
    result = evaluator.evaluate(
        item,
        patient(laboratory_measurements=[lab("HbA1c", None, "%", missing=True)]),
    )
    assert result.status == "UNKNOWN"


@pytest.mark.parametrize("criterion_unit,patient_unit", [("%", "mmol/L"), ("mg/dL", "mmol/L")])
def test_incompatible_units_need_review(evaluator, criterion_unit, patient_unit):
    item = criterion(
        category="LABORATORY",
        normalized_text="HbA1c >= 7",
        unit=criterion_unit,
    )
    result = evaluator.evaluate(
        item,
        patient(laboratory_measurements=[lab("HbA1c", 7, patient_unit)]),
    )
    assert result.status == "NEEDS_REVIEW"
    assert "not converted" in result.review_reason


def test_missing_criterion_unit_needs_review(evaluator):
    item = criterion(category="LABORATORY", normalized_text="HbA1c >= 7", unit=None)
    result = evaluator.evaluate(
        item, patient(laboratory_measurements=[lab("HbA1c", 8, "%")])
    )
    assert result.status == "NEEDS_REVIEW"


def test_unsupported_laboratory_test_needs_review(evaluator):
    item = criterion(
        category="LABORATORY",
        normalized_text="Troponin I <= 10 ng/mL",
        unit="ng/mL",
    )
    assert evaluator.evaluate(item, patient()).status == "NEEDS_REVIEW"


def test_laboratory_recency_requirement_needs_review(evaluator):
    item = criterion(
        category="LABORATORY",
        normalized_text="HbA1c >= 7% within the past 2 days",
        unit="%",
        extracted_value=7,
    )
    result = evaluator.evaluate(
        item, patient(laboratory_measurements=[lab("HbA1c", 8, "%")])
    )
    assert result.status == "NEEDS_REVIEW"
    assert "temporal requirement" in result.review_reason


@pytest.mark.parametrize("measurement_time", [None, "-3 to 0 months", "2026-09-01"])
def test_hba1c_last_three_months_is_unsupported_even_with_timestamp(
    evaluator, measurement_time
):
    item = criterion(
        category="LABORATORY",
        normalized_text="HbA1c >= 7% measured within the last three months",
        original_text="HbA1c >= 7% measured within the last three months",
        unit="%",
        extracted_value=7,
    )
    result = evaluator.evaluate(
        item,
        patient(
            laboratory_measurements=[
                lab("HbA1c", 8, "%", measurement_time=measurement_time)
            ]
        ),
    )
    assert result.status == "NEEDS_REVIEW"
    assert result.patient_value is None
    assert "temporal requirement" in result.review_reason


def test_real_extraction_hba1c_last_three_months_needs_review(evaluator):
    text = "HbA1c >= 7% measured within the last three months"
    extracted = extract_eligibility_criteria(
        f"Inclusion Criteria:\n{text}"
    )[0]
    result = evaluator.evaluate(
        extracted,
        patient(laboratory_measurements=[lab("HbA1c", 8, "%")]),
    )
    assert extracted.review_status == "AUTO_EXTRACTED"
    assert extracted.original_text == text
    assert result.status == "NEEDS_REVIEW"


@pytest.mark.parametrize(
    "text,name",
    [
        ("Diagnosis of T2DM", "Type 2 diabetes mellitus"),
        ("Type II diabetes diagnosis", "Type 2 diabetes mellitus"),
        ("Diagnosis of chronic kidney disease", "Chronic kidney disease"),
        ("Hypertension diagnosis", "Hypertension"),
    ],
)
def test_supported_diagnosis_present(evaluator, text, name):
    result = evaluator.evaluate(
        criterion(category="DIAGNOSIS", normalized_text=text),
        patient(diagnoses=[diagnosis(name)]),
    )
    assert result.status == "MET"


def test_diagnosis_not_recorded_is_unknown(evaluator):
    result = evaluator.evaluate(
        criterion(category="DIAGNOSIS", normalized_text="Diagnosis of T2DM"),
        patient(),
    )
    assert result.status == "UNKNOWN"


def test_unsupported_diagnosis_needs_review(evaluator):
    result = evaluator.evaluate(
        criterion(
            category="DIAGNOSIS",
            normalized_text="Diagnosis of zeta syndrome",
        ),
        patient(),
    )
    assert result.status == "NEEDS_REVIEW"


def test_exclusion_diagnosis_reverses_condition(evaluator):
    result = evaluator.evaluate(
        criterion(
            criterion_type="EXCLUSION",
            category="DIAGNOSIS",
            normalized_text="Hypertension",
        ),
        patient(diagnoses=[diagnosis("Hypertension")]),
    )
    assert result.status == "NOT_MET"


@pytest.mark.parametrize("state,expected", [("YES", "MET"), ("NO", "NOT_MET")])
def test_explicit_medical_history_boolean_values(evaluator, state, expected):
    result = evaluator.evaluate(
        criterion(
            category="MEDICAL_HISTORY",
            normalized_text="History of hypertension",
            clinical_concept=None,
        ),
        patient(medical_history={"hypertension_status": state}),
    )
    assert result.status == expected


@pytest.mark.parametrize("state", ["UNKNOWN", "NOT_APPLICABLE", None])
def test_unknown_medical_history_is_unknown(evaluator, state):
    result = evaluator.evaluate(
        criterion(
            category="MEDICAL_HISTORY",
            normalized_text="History of hypertension",
        ),
        patient(medical_history={"hypertension_status": state}),
    )
    assert result.status == "UNKNOWN"


def test_exclusion_medical_history_preserves_meaning(evaluator):
    result = evaluator.evaluate(
        criterion(
            criterion_type="EXCLUSION",
            category="MEDICAL_HISTORY",
            normalized_text="History of hypertension is excluded",
        ),
        patient(medical_history={"hypertension_status": "YES"}),
    )
    assert result.status == "NOT_MET"


def test_family_history_is_not_patient_medical_history(evaluator):
    result = evaluator.evaluate(
        criterion(
            category="MEDICAL_HISTORY",
            normalized_text="Family history of hypertension",
        ),
        patient(medical_history={"hypertension_status": "YES"}),
    )
    assert result.status == "NEEDS_REVIEW"
    assert "family" in result.review_reason


@pytest.mark.parametrize(
    "text,category,diagnosis_name",
    [
        ("Family history of hypertension", "MEDICAL_HISTORY", "Hypertension"),
        (
            "Family history of cardiovascular disease",
            "DIAGNOSIS",
            "Coronary artery disease",
        ),
    ],
)
def test_family_history_never_uses_patient_own_diagnosis(
    evaluator, text, category, diagnosis_name
):
    result = evaluator.evaluate(
        criterion(category=category, normalized_text=text, original_text=text),
        patient(
            medical_history={"hypertension_status": "YES"},
            diagnoses=[diagnosis(diagnosis_name)],
        ),
    )
    assert result.status == "NEEDS_REVIEW"
    assert result.patient_value is None
    assert "family history" in result.review_reason


def test_real_extraction_family_history_of_hypertension_needs_review(evaluator):
    extracted = extract_eligibility_criteria(
        "Inclusion Criteria:\nFamily history of hypertension"
    )[0]
    result = evaluator.evaluate(
        extracted,
        patient(medical_history={"hypertension_status": "YES"}),
    )
    assert extracted.review_status == "AUTO_EXTRACTED"
    assert result.status == "NEEDS_REVIEW"


def test_medication_current_use_present(evaluator):
    result = evaluator.evaluate(
        criterion(
            category="MEDICATION",
            normalized_text="Current use of metformin",
        ),
        patient(medications=[medication("Metformin", category="ANTIDIABETIC")]),
    )
    assert result.status == "MET"


def test_real_extraction_supports_simple_current_medication_use(evaluator):
    extracted = extract_eligibility_criteria(
        "Inclusion Criteria:\nCurrent medication use of metformin"
    )[0]
    result = evaluator.evaluate(
        extracted,
        patient(medications=[medication("Metformin", category="ANTIDIABETIC")]),
    )
    assert extracted.category == "MEDICATION"
    assert extracted.review_status == "AUTO_EXTRACTED"
    assert result.status == "MET"


def test_medication_historical_use_does_not_count_as_current(evaluator):
    result = evaluator.evaluate(
        criterion(category="MEDICATION", normalized_text="Current use of metformin"),
        patient(
            medications=[
                medication("Metformin", status="SYNTHETIC_HISTORICAL")
            ]
        ),
    )
    assert result.status == "NOT_MET"


@pytest.mark.parametrize("status", ["UNKNOWN", "MISSING"])
def test_missing_medication_status_is_unknown(evaluator, status):
    result = evaluator.evaluate(
        criterion(category="MEDICATION", normalized_text="Use of metformin"),
        patient(medications=[medication("Metformin", status=status)]),
    )
    assert result.status == "UNKNOWN"


def test_known_medication_absent_in_complete_profile(evaluator):
    result = evaluator.evaluate(
        criterion(category="MEDICATION", normalized_text="Use of metformin"),
        patient(medications=[]),
    )
    assert result.status == "NOT_MET"


def test_incomplete_medication_data_is_unknown(evaluator):
    result = evaluator.evaluate(
        criterion(category="MEDICATION", normalized_text="Use of metformin"),
        patient(medications=[], data_completeness="BASIC"),
    )
    assert result.status == "UNKNOWN"


def test_unsupported_medication_criterion_needs_review(evaluator):
    result = evaluator.evaluate(
        criterion(
            category="MEDICATION",
            normalized_text="Washout from unspecified investigational therapy",
        ),
        patient(),
    )
    assert result.status == "NEEDS_REVIEW"


@pytest.mark.parametrize(
    "text",
    [
        "Current use of metformin twice daily",
        "Current use of metformin 500 mg",
        "Current use of metformin for at least 3 months",
        "Current medication use of metformin BID",
        "Current medication use of metformin every 12 hours",
        "Metformin medication washout",
        "Prior history of metformin medication use",
    ],
)
def test_medication_qualifiers_need_review(evaluator, text):
    result = evaluator.evaluate(
        criterion(category="MEDICATION", normalized_text=text),
        patient(medications=[medication("Metformin", category="ANTIDIABETIC")]),
    )
    assert result.status == "NEEDS_REVIEW"
    assert "dose, frequency" in result.review_reason


def test_explicit_disease_stage_comparison(evaluator):
    result = evaluator.evaluate(
        criterion(
            category="DISEASE_SEVERITY",
            normalized_text="Chronic kidney disease stage 3",
        ),
        patient(
            diagnoses=[
                diagnosis("Chronic kidney disease", stage="stage 3")
            ]
        ),
    )
    assert result.status == "MET"


@pytest.mark.parametrize(
    "recorded_stage,expected",
    [
        ("stage 2", "NOT_MET"),
        ("stage 3", "MET"),
        ("stage 3a", "NOT_MET"),
        ("stage 4", "NOT_MET"),
    ],
)
def test_ckd_stage_requires_exact_explicit_stage(
    evaluator, recorded_stage, expected
):
    extracted = extract_eligibility_criteria(
        "Inclusion Criteria:\nCKD stage 3"
    )[0]
    assert extracted.category == "DISEASE_SEVERITY"
    result = evaluator.evaluate(
        extracted,
        patient(
            diagnoses=[
                diagnosis("Chronic kidney disease", stage=recorded_stage)
            ]
        ),
    )
    assert result.status == expected
    assert result.patient_value == recorded_stage


def test_ckd_stage_matches_roman_numeral_explicitly(evaluator):
    extracted = criterion(
        category="DISEASE_SEVERITY",
        normalized_text="CKD stage III",
        original_text="CKD stage III",
    )
    result = evaluator.evaluate(
        extracted,
        patient(
            diagnoses=[
                diagnosis("Chronic kidney disease", stage="stage iii")
            ]
        ),
    )
    assert result.status == "MET"


def test_missing_disease_stage_is_unknown(evaluator):
    result = evaluator.evaluate(
        criterion(
            category="DISEASE_SEVERITY",
            normalized_text="Chronic kidney disease stage 3",
        ),
        patient(diagnoses=[diagnosis("Chronic kidney disease")]),
    )
    assert result.status == "UNKNOWN"


def test_ckd_stage_is_not_inferred_from_egfr(evaluator):
    extracted = extract_eligibility_criteria(
        "Inclusion Criteria:\nCKD stage 3"
    )[0]
    result = evaluator.evaluate(
        extracted,
        patient(
            diagnoses=[diagnosis("Chronic kidney disease")],
            laboratory_measurements=[lab("eGFR", 42, "mL/min/1.73m2")],
        ),
    )
    assert result.status == "UNKNOWN"
    assert "does not explicitly record a stage" in result.review_reason


def test_egfr_comparison_cannot_establish_ckd_stage(evaluator):
    extracted = extract_eligibility_criteria(
        "Inclusion Criteria:\neGFR >= 30 mL/min implies CKD stage 3"
    )[0]
    result = evaluator.evaluate(
        extracted,
        patient(
            diagnoses=[
                diagnosis("Chronic kidney disease", stage="stage 3")
            ],
            laboratory_measurements=[
                lab("eGFR", 35, "mL/min/1.73m2")
            ],
        ),
    )
    assert extracted.review_status == "AUTO_EXTRACTED"
    assert result.status == "NEEDS_REVIEW"
    assert "combined clinical conditions" in result.review_reason


def test_ambiguous_clinical_language_needs_review(evaluator):
    result = evaluator.evaluate(
        criterion(
            category="ORGAN_FUNCTION",
            normalized_text="Adequate renal function",
            review_status="NEEDS_REVIEW",
            review_reason="Ambiguous clinical wording requires human interpretation.",
        ),
        patient(),
    )
    assert result.status == "NEEDS_REVIEW"


@pytest.mark.parametrize("category,field", [("PREGNANCY", "pregnancy_status"), ("BREASTFEEDING", "breastfeeding_status")])
def test_sensitive_condition_explicit_yes(evaluator, category, field):
    result = evaluator.evaluate(
        criterion(
            category=category,
            normalized_text=category.casefold(),
        ),
        patient(medical_history={field: "YES"}),
    )
    assert result.status == "MET"


def test_sensitive_condition_not_inferred_from_demographics(evaluator):
    result = evaluator.evaluate(
        criterion(category="PREGNANCY", normalized_text="Pregnancy"),
        patient(medical_history={}),
    )
    assert result.status == "UNKNOWN"


@pytest.mark.parametrize("logical", ["AND", "OR"])
def test_combined_logic_needs_review(evaluator, logical):
    result = evaluator.evaluate(
        criterion(logical_relationship=logical),
        patient(),
    )
    assert result.status == "NEEDS_REVIEW"


@pytest.mark.parametrize(
    "text",
    [
        "Age >= 18 years AND diagnosis of T2DM",
        "Age >= 18 years OR diagnosis of T2DM",
        "Age >= 18 years plus diagnosis of T2DM",
        "eGFR >= 30 mL/min implies CKD stage 3",
    ],
)
def test_combined_concepts_are_not_partially_matched(evaluator, text):
    item = criterion(
        category="AGE",
        normalized_text=text,
        original_text=text,
        logical_relationship="UNKNOWN",
    )
    result = evaluator.evaluate(item, patient(age=25))
    assert result.status == "NEEDS_REVIEW"
    assert result.patient_value is None
    assert "combined clinical conditions" in result.review_reason


def test_between_and_is_not_mistaken_for_combined_logic(evaluator):
    item = criterion(
        operator="BETWEEN",
        extracted_value=None,
        lower_bound=18,
        upper_bound=65,
        normalized_text="Age between 18 and 65 years",
        original_text="Age between 18 and 65 years",
    )
    assert evaluator.evaluate(item, patient(age=25)).status == "MET"


def test_simple_not_logic_is_respected(evaluator):
    result = evaluator.evaluate(
        criterion(
            category="MEDICAL_HISTORY",
            normalized_text="No history of hypertension",
            logical_relationship="NOT",
        ),
        patient(medical_history={"hypertension_status": "NO"}),
    )
    assert result.status == "MET"


def test_unsupported_not_logic_needs_review(evaluator):
    result = evaluator.evaluate(
        criterion(
            category="MEDICAL_HISTORY",
            normalized_text="Hypertension is not clinically significant",
            logical_relationship="NOT",
        ),
        patient(medical_history={"hypertension_status": "YES"}),
    )
    assert result.status == "NEEDS_REVIEW"


@pytest.mark.parametrize(
    "medication_status,expected",
    [
        ("SYNTHETIC_CURRENT", "NOT_MET"),
        ("SYNTHETIC_HISTORICAL", "MET"),
    ],
)
def test_simple_not_medication_logic_is_respected(
    evaluator, medication_status, expected
):
    result = evaluator.evaluate(
        criterion(
            category="MEDICATION",
            normalized_text="Without current use of metformin",
            logical_relationship="NOT",
        ),
        patient(
            medications=[
                medication("Metformin", status=medication_status)
            ]
        ),
    )
    assert result.status == expected


def test_unknown_criterion_type_needs_review(evaluator):
    result = evaluator.evaluate(
        criterion(criterion_type="UNKNOWN"),
        patient(),
    )
    assert result.status == "NEEDS_REVIEW"


def test_rejected_extraction_needs_review(evaluator):
    result = evaluator.evaluate(
        criterion(review_status="REJECTED"),
        patient(),
    )
    assert result.status == "NEEDS_REVIEW"


@pytest.mark.parametrize(
    "statuses,expected",
    [
        (["MET", "MET"], "POTENTIAL_MATCH"),
        (["MET", "NOT_MET"], "NOT_MATCHED"),
        (["MET", "UNKNOWN"], "NEEDS_REVIEW"),
        (["MET", "NEEDS_REVIEW"], "NEEDS_REVIEW"),
        (["NOT_MET", "UNKNOWN"], "NOT_MATCHED"),
        (["NOT_MET", "NEEDS_REVIEW"], "NOT_MATCHED"),
        ([], "NEEDS_REVIEW"),
    ],
)
def test_overall_classification(evaluator, statuses, expected):
    evaluations = [
        SimpleNamespace(status=status)
        for status in statuses
    ]
    assert evaluator.classify_overall(evaluations) == expected


def test_explanation_contains_actual_value_threshold_and_operator(evaluator):
    evaluation = evaluator.evaluate(
        criterion(
            category="LABORATORY",
            normalized_text="HbA1c >= 7%",
            extracted_value=7,
            unit="%",
        ),
        patient(laboratory_measurements=[lab("HbA1c", 8.2, "%")]),
    )
    explanation = explain_evaluation(evaluation)
    assert "8.2 %" in explanation
    assert ">= 7 %" in explanation
    assert "satisfied" in explanation


def test_unknown_explanation_identifies_missing_data(evaluator):
    evaluation = evaluator.evaluate(
        criterion(category="LABORATORY", normalized_text="HbA1c >= 7%", unit="%"),
        patient(),
    )
    explanation = explain_evaluation(evaluation)
    assert "no available HbA1c" in explanation
    assert "not treated as failed" in explanation


def test_review_explanation_identifies_limitation(evaluator):
    evaluation = evaluator.evaluate(
        criterion(
            normalized_text="Adequate renal function",
            category="ORGAN_FUNCTION",
            review_status="NEEDS_REVIEW",
            review_reason="No numerical threshold is specified.",
        ),
        patient(),
    )
    explanation = explain_evaluation(evaluation)
    assert "No numerical threshold" in explanation
    assert "human clinical reviewer" in explanation


def test_exclusion_explanation_preserves_meaning(evaluator):
    evaluation = evaluator.evaluate(
        criterion(
            criterion_type="EXCLUSION",
            category="DIAGNOSIS",
            normalized_text="Diagnosis of hypertension",
        ),
        patient(diagnoses=[diagnosis("Hypertension")]),
    )
    explanation = explain_evaluation(evaluation)
    assert "matches the stated exclusion condition" in explanation
    assert "not a final" not in explanation
