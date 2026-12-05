import pytest

from app.models.recruitment import RecruitmentTrackingRecord
from app.services.recruitment_tracking_service import RecruitmentTrackingService
from app.services.study_intelligence_service import StudyIntelligenceService


def analyze(records):
    return StudyIntelligenceService(records["db"]).analyze_feasibility(
        nct_id=records["trial"].nct_id,
        cohort_id=records["cohort"].cohort_id,
        matching_run_id=records["run"].id,
    )


def test_feasibility_cohort_size(module6_records):
    assert analyze(module6_records).indicators["synthetic_cohort_size"] == 2


def test_feasibility_matching_coverage(module6_records):
    assert analyze(module6_records).indicators["matching_coverage"] == 1


@pytest.mark.parametrize(
    "key",
    [
        "potential_match_count",
        "review_required_count",
        "not_matched_count",
        "questionnaires_generated",
        "pre_screening_completed",
        "unresolved_discrepancy_count",
        "research_review_workload",
    ],
)
def test_feasibility_indicators_are_nonnegative(module6_records, key):
    assert analyze(module6_records).indicators[key] >= 0


def test_feasibility_percentage_uses_generated_questionnaires(module6_records):
    result = analyze(module6_records)
    assert result.indicators["pre_screening_completion_percentage"] == 0


def test_feasibility_recruitment_distribution_has_all_statuses(module6_records):
    values = analyze(module6_records).indicators["recruitment_workflow_distribution"]
    assert set(values) == {
        "IDENTIFIED",
        "INVITED_SIMULATED",
        "PRE_SCREENING_PENDING",
        "PRE_SCREENING_COMPLETED",
        "RESEARCH_REVIEW_PENDING",
        "RESEARCH_REVIEW_COMPLETED",
        "NOT_PROCEEDING",
        "WITHDRAWN_FROM_SIMULATION",
    }


def test_feasibility_uses_actual_recruitment_record(module6_records):
    RecruitmentTrackingService(module6_records["db"]).create(
        module6_records["questionnaire"].id,
        module6_records["assessment"].id,
        None,
    )
    distribution = analyze(module6_records).indicators[
        "recruitment_workflow_distribution"
    ]
    assert distribution["IDENTIFIED"] == 1


def test_feasibility_funnel_is_descriptive(module6_records):
    assert len(analyze(module6_records).funnel) == 8


def test_feasibility_preserves_versions(module6_records):
    first = analyze(module6_records)
    second = analyze(module6_records)
    assert second.analysis_version == first.analysis_version + 1


def test_feasibility_barriers_have_evidence(module6_records):
    analysis = analyze(module6_records)
    assert all(item.evidence_record_ids for item in analysis.barriers)
