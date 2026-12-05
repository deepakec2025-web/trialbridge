from unittest.mock import Mock

import pytest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.models.prescreening import PrescreeningAssessment
from app.models.recruitment import RecruitmentTrackingRecord
from app.schemas.prescreening_schema import QuestionnaireGenerationRequest
from app.services.prescreening_response_service import PrescreeningResponseService


def test_non_synthetic_request_cannot_bypass_id_pattern():
    with pytest.raises(ValueError):
        QuestionnaireGenerationRequest(
            nct_id="NCT12345678",
            synthetic_patient_id="REAL-PAT-1",
            matching_run_id=1,
        )


def test_contact_information_fields_are_forbidden():
    with pytest.raises(ValueError):
        QuestionnaireGenerationRequest(
            nct_id="NCT12345678",
            synthetic_patient_id="SYN-PAT-1",
            matching_run_id=1,
            email="test@example.com",
        )


def test_prescreening_health_discloses_limits(module5_client):
    client, _ = module5_client
    response = client.get("/api/prescreening/health")
    assert response.status_code == 200
    body = response.json()
    assert body["synthetic_only"] is True
    assert body["communications_enabled"] is False
    assert "does not establish clinical trial eligibility" in body["disclaimer"]


def test_openapi_contains_module5_endpoints(module5_client):
    client, _ = module5_client
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/prescreening/questionnaires/generate" in paths
    assert "/api/recruitment/records/{record_id}/status" in paths
    assert "/api/recruitment/dashboard" in paths


def test_module4_outcome_is_not_modified(module5_records):
    before = module5_records["run"].patient_results[0].overall_classification
    PrescreeningResponseService(module5_records["db"]).create(
        module5_records["questionnaire"].id,
        question_id=module5_records["questionnaire"].questions[0].id,
        response_status="ANSWERED",
        response_value="YES",
        reviewer_note=None,
        change_reason=None,
    )
    module5_records["db"].expire_all()
    after = (
        module5_records["db"]
        .query(type(module5_records["run"].patient_results[0]))
        .filter_by(id=module5_records["run"].patient_results[0].id)
        .one()
        .overall_classification
    )
    assert after == before


def test_assessment_does_not_claim_consent(module5_records):
    assert all(
        "consent" not in (item.explanation or "").lower()
        for item in module5_records["assessment"].results
    )


def test_module5_models_are_postgresql_compatible():
    assert PrescreeningAssessment.__table__.columns["response_versions"].type.python_type is dict
    assert RecruitmentTrackingRecord.__table__.columns["current_status"].type.python_type is str


def test_invalid_foreign_key_is_rejected(module5_records):
    from app.models.recruitment import RecruitmentTrackingRecord

    record = RecruitmentTrackingRecord(
        trial_id=999999,
        synthetic_patient_pk=999999,
        matching_run_id=999999,
        questionnaire_id=999999,
        assessment_id=999999,
        nct_id="NCT12345678",
        synthetic_patient_id="SYN-PAT-BAD",
        cohort_id="SYN-COHORT-BAD",
    )
    module5_records["db"].execute(text("PRAGMA foreign_keys=ON"))
    module5_records["db"].add(record)
    with pytest.raises(SQLAlchemyError):
        module5_records["db"].commit()
    module5_records["db"].rollback()


def test_database_error_does_not_leak_details(module5_client, monkeypatch):
    client, records = module5_client

    def fail(*args, **kwargs):
        raise SQLAlchemyError("database password secret")

    monkeypatch.setattr(
        "app.api.prescreening.PrescreeningAssessmentService.assess",
        fail,
    )
    response = client.post(
        f"/api/prescreening/questionnaires/{records['questionnaire'].id}/assess"
    )
    assert response.status_code == 503
    assert "secret" not in response.text


def test_response_and_assessment_notes_preserve_versions(module5_client):
    client, records = module5_client
    created = client.post(
        f"/api/prescreening/questionnaires/{records['questionnaire'].id}/responses",
        json={
            "question_id": records["questionnaire"].questions[0].id,
            "response_status": "ANSWERED",
            "response_value": "YES",
        },
    ).json()
    response_note_url = (
        f"/api/prescreening/responses/{created['response_id']}/notes"
    )
    assert client.post(
        response_note_url, json={"note_text": "Initial response note."}
    ).status_code == 201
    assert client.post(
        response_note_url, json={"note_text": "Revised response note."}
    ).json()["note_version"] == 2
    assert len(client.get(response_note_url).json()) == 2

    assessment_note_url = (
        f"/api/prescreening/assessments/{records['assessment'].id}/notes"
    )
    assert client.post(
        assessment_note_url, json={"note_text": "Assessment review note."}
    ).status_code == 201
    assert len(client.get(assessment_note_url).json()) == 1


def test_historical_assessment_results_cannot_be_cascade_deleted(module5_records):
    module5_records["db"].execute(text("PRAGMA foreign_keys=ON"))
    module5_records["db"].delete(module5_records["assessment"])
    with pytest.raises(SQLAlchemyError):
        module5_records["db"].commit()
    module5_records["db"].rollback()
    preserved = (
        module5_records["db"]
        .query(PrescreeningAssessment)
        .filter_by(id=module5_records["assessment"].id)
        .one()
    )
    assert len(preserved.results) == 3
