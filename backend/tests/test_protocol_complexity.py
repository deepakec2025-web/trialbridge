import pytest

from app.services.study_intelligence_service import StudyIntelligenceService


def analyze(records, **kwargs):
    return StudyIntelligenceService(records["db"]).analyze_protocol(
        nct_id=records["trial"].nct_id,
        extraction_version=1,
        matching_run_id=records["run"].id,
        **kwargs,
    )


def test_protocol_total_count(module6_records):
    assert analyze(module6_records).metrics["total_criteria"] == 3


def test_protocol_inclusion_count(module6_records):
    assert analyze(module6_records).metrics["total_inclusion_criteria"] == 3


def test_protocol_exclusion_count(module6_records):
    assert analyze(module6_records).metrics["total_exclusion_criteria"] == 0


def test_protocol_category_distribution(module6_records):
    values = analyze(module6_records).metrics["criteria_by_category"]
    assert values == {"AGE": 1, "LABORATORY": 1, "ORGAN_FUNCTION": 1}


def test_protocol_review_count(module6_records):
    assert analyze(module6_records).metrics["criteria_requiring_manual_review"] == 1


def test_protocol_numeric_count(module6_records):
    assert analyze(module6_records).metrics["numeric_criteria_count"] == 2


def test_protocol_ambiguous_logic_count(module6_records):
    assert (
        analyze(module6_records).metrics["ambiguous_logical_relationship_count"] == 3
    )


def test_protocol_does_not_invent_multiple_concepts(module6_records):
    assert analyze(module6_records).metrics["multiple_clinical_concepts_count"] == 0


def test_protocol_stores_thresholds(module6_records):
    result = analyze(module6_records, thresholds={"high_criteria": 2})
    assert result.thresholds["high_criteria"] == 2
    assert result.classification == "HIGH_STRUCTURAL_COMPLEXITY"


@pytest.mark.parametrize(
    ("thresholds", "expected"),
    [
        ({"moderate_criteria": 10}, "MODERATE_STRUCTURAL_COMPLEXITY"),
        ({"moderate_criteria": 2}, "MODERATE_STRUCTURAL_COMPLEXITY"),
    ],
)
def test_protocol_classification_rules(module6_records, thresholds, expected):
    assert analyze(module6_records, thresholds=thresholds).classification == expected


def test_protocol_preserves_extraction_version(module6_records):
    result = analyze(module6_records)
    assert result.source_versions["extraction_version"] == 1


def test_protocol_preserves_historical_analysis(module6_records):
    first = analyze(module6_records)
    second = analyze(module6_records)
    assert second.analysis_version == first.analysis_version + 1


def test_protocol_without_matching_run(module6_records):
    result = StudyIntelligenceService(module6_records["db"]).analyze_protocol(
        nct_id=module6_records["trial"].nct_id,
        extraction_version=1,
    )
    assert result.stress_results == []
