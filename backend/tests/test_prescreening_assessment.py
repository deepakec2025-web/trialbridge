import pytest

from app.models.matching import CriterionMatchingResult
from app.models.prescreening import PrescreeningAssessment
from app.services.prescreening_assessment_service import (
    PrescreeningAssessmentService,
)
from app.services.prescreening_response_service import PrescreeningResponseService


def answer(records, index, value, status_value="ANSWERED"):
    return PrescreeningResponseService(records["db"]).create(
        records["questionnaire"].id,
        question_id=records["questionnaire"].questions[index].id,
        response_status=status_value,
        response_value=value,
        reviewer_note=None,
        change_reason=None,
    )


def assess(records):
    return PrescreeningAssessmentService(records["db"]).assess(
        records["questionnaire"].id
    )


def test_missing_response_is_incomplete(module5_records):
    result = module5_records["assessment"].results[0]
    assert result.assessment_status == "INCOMPLETE_INFORMATION"


def test_consistent_yes_response(module5_records):
    answer(module5_records, 0, "YES")
    result = assess(module5_records).results[0]
    assert result.assessment_status == "CONSISTENT_WITH_MATCHING"


def test_conflicting_yes_no_response(module5_records):
    answer(module5_records, 0, "NO")
    result = assess(module5_records).results[0]
    assert result.assessment_status == "POTENTIAL_DISCREPANCY"


def test_unknown_response_is_incomplete_not_negative(module5_records):
    answer(module5_records, 0, None, "UNKNOWN")
    result = assess(module5_records).results[0]
    assert result.assessment_status == "INCOMPLETE_INFORMATION"
    assert "not treated as NO" in result.explanation


def test_complex_criterion_remains_manual_review(module5_records):
    answer(module5_records, 2, "Synthetic values need interpretation.")
    result = assess(module5_records).results[2]
    assert result.assessment_status == "MANUAL_REVIEW_REQUIRED"
    assert result.review_required is True


def test_numeric_match_is_consistent(module5_records):
    answer(module5_records, 1, 8.2)
    result = assess(module5_records).results[1]
    assert result.assessment_status == "CONSISTENT_WITH_MATCHING"


def test_numeric_conflict_is_discrepancy(module5_records):
    answer(module5_records, 1, 6.0)
    result = assess(module5_records).results[1]
    assert result.assessment_status == "POTENTIAL_DISCREPANCY"


def test_module4_not_met_result_remains_not_met(module5_records):
    patient_result = module5_records["run"].patient_results[0]
    criterion = patient_result.criterion_results[0]
    criterion.criterion_status = "NOT_MET"
    module5_records["db"].commit()
    answer(module5_records, 0, "YES")
    result = assess(module5_records).results[0]
    assert result.matching_status == "NOT_MET"
    assert result.assessment_status == "POTENTIAL_DISCREPANCY"


def test_assessment_never_creates_eligibility_score(module5_records):
    assessment = assess(module5_records)
    assert not hasattr(assessment, "eligibility_score")
    assert all(not hasattr(item, "probability") for item in assessment.results)


def test_assessment_retains_source_versions(module5_records):
    assessment = assess(module5_records)
    assert assessment.extraction_version == 1
    assert all(item.source_extraction_version == 1 for item in assessment.results)
    assert all(item.matching_run_id == module5_records["run"].id for item in assessment.results)


def test_new_assessment_is_created_after_response_update(module5_records):
    response = answer(module5_records, 0, "YES")
    second = assess(module5_records)
    PrescreeningResponseService(module5_records["db"]).update(
        response.id,
        response_status="ANSWERED",
        response_value="NO",
        reviewer_note=None,
        change_reason="correction",
    )
    third = assess(module5_records)
    assert second.assessment_version == 2
    assert third.assessment_version == 3
    assert second.results[0].assessment_status == "CONSISTENT_WITH_MATCHING"
    assert third.results[0].assessment_status == "POTENTIAL_DISCREPANCY"


def test_historical_assessment_remains_unchanged(module5_records):
    answer(module5_records, 0, "YES")
    historical = assess(module5_records)
    historical_value = historical.results[0].submitted_response
    service = PrescreeningResponseService(module5_records["db"])
    response = service.list(
        module5_records["questionnaire"].id, page=1, page_size=20
    )[0][0]
    service.update(
        response.id,
        response_status="ANSWERED",
        response_value="NO",
        reviewer_note=None,
        change_reason="revision",
    )
    assert historical_value == "YES"
    assert historical.results[0].submitted_response == "YES"


def test_assessment_uses_response_versions(module5_records):
    response = answer(module5_records, 0, "YES")
    assessment = assess(module5_records)
    assert assessment.response_versions[str(response.question_id)] == response.response_version


def test_assessment_api_retains_warning_and_results(module5_client):
    client, records = module5_client
    response = client.post(
        f"/api/prescreening/questionnaires/{records['questionnaire'].id}/assess"
    )
    assert response.status_code == 201
    body = response.json()
    assert len(body["results"]) == 3
    assert "does not establish clinical trial eligibility" in body["disclaimer"]


def test_assessment_listing_filters_by_status(module5_client):
    client, _ = module5_client
    response = client.get(
        "/api/prescreening/assessments",
        params={"assessment_status": "INCOMPLETE_INFORMATION"},
    )
    assert response.status_code == 200
    assert response.json()["total"] == 1
