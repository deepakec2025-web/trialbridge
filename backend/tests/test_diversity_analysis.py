import pytest
from types import SimpleNamespace

from app.services.study_intelligence_service import (
    NonSyntheticDataError,
    StudyIntelligenceService,
    StudyIntelligenceValidationError,
)


def analyze(records, **kwargs):
    return StudyIntelligenceService(records["db"]).analyze_diversity(
        nct_id=records["trial"].nct_id,
        cohort_id=records["cohort"].cohort_id,
        matching_run_id=records["run"].id,
        **kwargs,
    )


def test_diversity_uses_selected_cohort_size(module6_records):
    assert analyze(module6_records).summary["synthetic_cohort_size"] == 2


def test_diversity_uses_matching_run_scope(module6_records):
    assert analyze(module6_records).summary["evaluated_count"] == 1


def test_diversity_matching_coverage(module6_records):
    assert analyze(module6_records).summary["matching_coverage_percentage"] == 50


@pytest.mark.parametrize(
    ("dimension", "expected"),
    [
        ("AGE_GROUP", {"18-29", "Under 18"}),
        ("SEX_RECORDED", {"UNSPECIFIED"}),
        ("GENDER_IDENTITY", {"UNSPECIFIED"}),
        ("BROAD_REGION", {"EUROPE"}),
    ],
)
def test_diversity_dimensions(module6_records, dimension, expected):
    analysis = analyze(module6_records, dimensions=[dimension])
    assert {row.category for row in analysis.results} == expected


@pytest.mark.parametrize("dimension", ["AGE_GROUP", "SEX_RECORDED", "GENDER_IDENTITY", "BROAD_REGION"])
def test_diversity_each_result_has_denominator(module6_records, dimension):
    analysis = analyze(module6_records, dimensions=[dimension])
    assert all(row.denominator == 2 for row in analysis.results)


def test_diversity_no_gender_inference(module6_records):
    module6_records["patients"][1].gender_identity = None
    module6_records["db"].commit()
    analysis = analyze(module6_records, dimensions=["GENDER_IDENTITY"])
    assert any(row.category == "Unknown" for row in analysis.results)


def test_diversity_custom_age_bands_are_versioned(module6_records):
    analysis = analyze(
        module6_records,
        dimensions=["AGE_GROUP"],
        age_bands=[{"label": "All adults", "minimum": 18, "maximum": 99}],
    )
    assert any(row.category == "All adults" for row in analysis.results)
    assert analysis.selection_scope["age_bands"]


def test_diversity_preserves_historical_analysis(module6_records):
    first = analyze(module6_records)
    second = analyze(module6_records)
    assert first.id != second.id
    assert first.analysis_version == 1
    assert second.analysis_version == 2
    assert first.summary == second.summary


def test_diversity_invalid_cohort(module6_records):
    with pytest.raises(StudyIntelligenceValidationError):
        StudyIntelligenceService(module6_records["db"]).analyze_diversity(
            nct_id=module6_records["trial"].nct_id,
            cohort_id="missing",
            matching_run_id=module6_records["run"].id,
        )


def test_diversity_invalid_trial(module6_records):
    with pytest.raises(StudyIntelligenceValidationError):
        StudyIntelligenceService(module6_records["db"]).analyze_diversity(
            nct_id="NCT99999999",
            cohort_id=module6_records["cohort"].cohort_id,
            matching_run_id=module6_records["run"].id,
        )


def test_diversity_rejects_non_synthetic_cohort(module6_records):
    with pytest.raises(NonSyntheticDataError):
        StudyIntelligenceService._synthetic_patients(
            SimpleNamespace(is_synthetic=False, patients=[])
        )
