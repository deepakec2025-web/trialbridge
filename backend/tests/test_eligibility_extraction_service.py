import json
from pathlib import Path

import pytest

from app.services.eligibility_extraction_service import (
    extract_eligibility_criteria,
    normalize_processing_text,
    split_criteria,
)


CASES_PATH = (
    Path(__file__).parents[2] / "data" / "validation_cases" / "eligibility_cases.json"
)
CASES = json.loads(CASES_PATH.read_text())


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_synthetic_validation_cases(case):
    if case.get("raises"):
        with pytest.raises(ValueError):
            extract_eligibility_criteria(case["text"])
        return

    criteria = extract_eligibility_criteria(case["text"])
    assert criteria
    if "expected_count" in case:
        assert len(criteria) == case["expected_count"]
    expected = criteria[0]
    if "expected_type" in case:
        assert expected.criterion_type == case["expected_type"]
    if "expected_category" in case:
        assert expected.category == case["expected_category"]
    if "expected_relationship" in case:
        assert expected.logical_relationship == case["expected_relationship"]
    if "expected_review" in case:
        assert expected.review_status == case["expected_review"]


def test_heading_recognition_is_case_and_whitespace_tolerant():
    chunks = split_criteria(
        "  INCLUSION CRITERIA:\nAge >= 18 years\nEligible participants:\nT2DM"
    )
    assert chunks == [
        ("INCLUSION", "Age >= 18 years"),
        ("INCLUSION", "T2DM"),
    ]


def test_numbered_bullet_and_newline_lists_are_preserved():
    chunks = split_criteria(
        "Inclusion Criteria:\n1. Age >= 18 years\n* Diagnosis of T2DM\nHbA1c >= 7%"
    )
    assert [chunk[1] for chunk in chunks] == [
        "Age >= 18 years",
        "Diagnosis of T2DM",
        "HbA1c >= 7%",
    ]


def test_nested_logical_condition_is_kept_as_one_criterion():
    criteria = extract_eligibility_criteria(
        "Inclusion Criteria:\nAge >= 18 years AND "
        "(HbA1c >= 7% OR HbA1c <= 10%)."
    )
    assert len(criteria) == 1
    assert criteria[0].logical_relationship == "UNKNOWN"
    assert criteria[0].review_status == "NEEDS_REVIEW"


def test_original_and_normalized_text_are_distinct():
    original = "HbA1c   \\>=   7%."
    criterion = extract_eligibility_criteria(
        f"Inclusion Criteria:\n{original}"
    )[0]
    assert criterion.original_text == original
    assert criterion.normalized_text == "HbA1c >= 7%."
    assert normalize_processing_text("  A\tB \n C  ") == "A B C"


@pytest.mark.parametrize(
    "phrase, value, operator, unit",
    [
        ("Age 18 years or older", 18.0, ">=", "years"),
        ("Age at most 65 years", 65.0, "<=", "years"),
        ("Creatinine clearance less than 30 mL/min", 30.0, "<", "mL/min"),
        ("BMI of at least 18.5 kg/m2", 18.5, ">=", "kg/m2"),
        ("HbA1c >= 7%", 7.0, ">=", "%"),
    ],
)
def test_numerical_operators_and_units(phrase, value, operator, unit):
    criterion = extract_eligibility_criteria(f"Inclusion Criteria:\n{phrase}")[0]
    assert criterion.extracted_value == value
    assert criterion.operator == operator
    assert criterion.unit == unit


def test_range_extraction_preserves_bounds_and_percent_unit():
    criterion = extract_eligibility_criteria(
        "Inclusion Criteria:\nHbA1c between 7% and 10%."
    )[0]
    assert criterion.operator == "BETWEEN"
    assert criterion.lower_bound == 7
    assert criterion.upper_bound == 10
    assert criterion.unit == "%"
    assert criterion.clinical_concept == "Glycated Hemoglobin"


def test_numeric_negation_phrase_is_not_misclassified_as_logical_not():
    criterion = extract_eligibility_criteria(
        "Inclusion Criteria:\nBMI no more than 25 kg/m2."
    )[0]
    assert criterion.operator == "<="
    assert criterion.logical_relationship == "UNKNOWN"


def test_safe_synonym_mappings_keep_original_wording():
    criterion = extract_eligibility_criteria(
        "Inclusion Criteria:\nDiagnosis of Type II diabetes."
    )[0]
    assert criterion.clinical_concept == "Type 2 Diabetes Mellitus"
    assert criterion.original_text == "Diagnosis of Type II diabetes."


@pytest.mark.parametrize(
    "text, category",
    [
        ("Pregnant participants.", "PREGNANCY"),
        ("Breastfeeding participants.", "BREASTFEEDING"),
        ("Prior medication treatment.", "TREATMENT_HISTORY"),
        ("Concomitant medication is permitted.", "MEDICATION"),
    ],
)
def test_clinical_categories(text, category):
    criterion = extract_eligibility_criteria(
        f"Exclusion Criteria:\n{text}"
    )[0]
    assert criterion.category == category


def test_missing_headings_does_not_guess_criterion_type():
    criterion = extract_eligibility_criteria(
        "Participants must be 18 years or older."
    )[0]
    assert criterion.criterion_type == "UNKNOWN"
    assert criterion.category == "UNKNOWN"
    assert criterion.review_status == "NEEDS_REVIEW"


def test_ambiguous_and_unsupported_concepts_need_review():
    ambiguous = extract_eligibility_criteria(
        "Inclusion Criteria:\nAdequate renal function."
    )[0]
    unsupported = extract_eligibility_criteria(
        "Inclusion Criteria:\nZeta constellation syndrome."
    )[0]
    assert ambiguous.confidence <= 0.45
    assert unsupported.category == "OTHER"
    assert unsupported.review_status == ambiguous.review_status == "NEEDS_REVIEW"


def test_duplicate_criteria_are_retained_and_flagged():
    criteria = extract_eligibility_criteria(
        "Inclusion Criteria:\n1. Age >= 18 years.\n2. Age >= 18 years."
    )
    assert len(criteria) == 2
    assert all(item.review_status == "NEEDS_REVIEW" for item in criteria)
    assert all("Duplicate-looking" in item.review_reason for item in criteria)
