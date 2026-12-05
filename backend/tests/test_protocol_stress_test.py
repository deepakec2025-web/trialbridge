import pytest

from app.services.study_intelligence_service import StudyIntelligenceService


def analyze(records):
    return StudyIntelligenceService(records["db"]).analyze_protocol(
        nct_id=records["trial"].nct_id,
        extraction_version=1,
        matching_run_id=records["run"].id,
    )


def test_stress_test_covers_every_criterion(module6_records):
    assert len(analyze(module6_records).stress_results) == 3


@pytest.mark.parametrize("status", ["MET", "NOT_MET", "UNKNOWN", "NEEDS_REVIEW"])
def test_stress_distribution_contains_statuses(module6_records, status):
    assert all(
        status in item.outcome_distribution
        for item in analyze(module6_records).stress_results
    )


def test_stress_uses_source_criterion_text(module6_records):
    assert {
        item.original_text for item in analyze(module6_records).stress_results
    } == {item.original_text for item in module6_records["extraction"].criteria}


def test_stress_has_evidence_ids(module6_records):
    assert all(item.evidence_record_ids for item in analyze(module6_records).stress_results)


def test_stress_marks_ambiguous_logic(module6_records):
    assert all(
        "COMPLEX_OR_UNSAFE_TO_EVALUATE" in item.bottleneck_statuses
        for item in analyze(module6_records).stress_results
    )


def test_stress_does_not_change_thresholds(module6_records):
    before = [item.extracted_value for item in module6_records["extraction"].criteria]
    analyze(module6_records)
    after = [item.extracted_value for item in module6_records["extraction"].criteria]
    assert before == after


def test_stress_historical_results_retained(module6_records):
    first = analyze(module6_records)
    ids = [item.id for item in first.stress_results]
    second = analyze(module6_records)
    assert ids
    assert [item.id for item in first.stress_results] == ids
    assert first.id != second.id


def test_stress_includes_human_review_action(module6_records):
    assert all(
        "do not" in item.research_action.lower()
        for item in analyze(module6_records).stress_results
    )
