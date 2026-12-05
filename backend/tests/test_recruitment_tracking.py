import pytest

from app.models.recruitment import (
    RecruitmentStatusHistory,
    RecruitmentTrackingRecord,
    ResearchReviewerNote,
)
from app.services.prescreening_response_service import PrescreeningResponseService
from app.services.recruitment_tracking_service import (
    DuplicateRecruitmentRecordError,
    InvalidTransitionError,
    RecruitmentTrackingService,
    RecruitmentValidationError,
)


def service(records):
    return RecruitmentTrackingService(records["db"])


def create(records):
    return service(records).create(
        records["questionnaire"].id,
        records["assessment"].id,
        "Synthetic workflow record for testing.",
    )


def respond_all(records):
    response_service = PrescreeningResponseService(records["db"])
    values = [
        ("ANSWERED", "YES"),
        ("ANSWERED", 8.2),
        ("UNKNOWN", None),
    ]
    for question, (status_value, value) in zip(
        records["questionnaire"].questions, values, strict=True
    ):
        response_service.create(
            records["questionnaire"].id,
            question_id=question.id,
            response_status=status_value,
            response_value=value,
            reviewer_note=None,
            change_reason="Synthetic test completion",
        )


def test_recruitment_record_creation(module5_records):
    record = create(module5_records)
    assert record.current_status == "IDENTIFIED"
    assert record.consent_readiness == "NOT_APPLICABLE_SIMULATION"
    assert record.synthetic_patient_id.startswith("SYN-PAT-")


def test_recruitment_record_preserves_all_links(module5_records):
    record = create(module5_records)
    assert record.questionnaire_id == module5_records["questionnaire"].id
    assert record.assessment_id == module5_records["assessment"].id
    assert record.matching_run_id == module5_records["run"].id


def test_duplicate_recruitment_record_is_rejected(module5_records):
    create(module5_records)
    with pytest.raises(DuplicateRecruitmentRecordError):
        create(module5_records)


def test_invalid_initial_transition_is_rejected(module5_records):
    record = create(module5_records)
    with pytest.raises(InvalidTransitionError):
        service(module5_records).transition(
            record.id, "PRE_SCREENING_PENDING", None, None
        )


def test_valid_status_transition_preserves_history(module5_records):
    record = create(module5_records)
    updated = service(module5_records).transition(
        record.id,
        "INVITED_SIMULATED",
        "Invitation stage recorded only; no communication sent.",
        None,
    )
    assert updated.current_status == "INVITED_SIMULATED"
    assert updated.previous_status == "IDENTIFIED"
    assert [item.new_status for item in updated.history] == [
        "IDENTIFIED",
        "INVITED_SIMULATED",
    ]


def test_incomplete_questionnaire_cannot_complete(module5_records):
    record = create(module5_records)
    service(module5_records).transition(
        record.id, "INVITED_SIMULATED", None, None
    )
    service(module5_records).transition(
        record.id, "PRE_SCREENING_PENDING", None, None
    )
    with pytest.raises(InvalidTransitionError, match="incomplete"):
        service(module5_records).transition(
            record.id, "PRE_SCREENING_COMPLETED", None, None
        )


def test_completed_questionnaire_can_enter_review(module5_records):
    respond_all(module5_records)
    record = create(module5_records)
    transitions = [
        "INVITED_SIMULATED",
        "PRE_SCREENING_PENDING",
        "PRE_SCREENING_COMPLETED",
        "RESEARCH_REVIEW_PENDING",
        "RESEARCH_REVIEW_COMPLETED",
    ]
    for status_value in transitions:
        record = service(module5_records).transition(
            record.id, status_value, None, None
        )
    assert record.current_status == "RESEARCH_REVIEW_COMPLETED"


def test_direct_review_path_requires_documented_reason(module5_records):
    record = create(module5_records)
    with pytest.raises(InvalidTransitionError, match="requires"):
        service(module5_records).transition(
            record.id, "RESEARCH_REVIEW_PENDING", None, None
        )


def test_documented_direct_review_path_is_allowed(module5_records):
    record = create(module5_records)
    record = service(module5_records).transition(
        record.id,
        "RESEARCH_REVIEW_PENDING",
        "Simulation exception reviewed.",
        "Questionnaire unavailable in this workflow demonstration.",
    )
    assert record.current_status == "RESEARCH_REVIEW_PENDING"


@pytest.mark.parametrize(
    "closed",
    ["NOT_PROCEEDING", "WITHDRAWN_FROM_SIMULATION"],
)
def test_closed_records_cannot_reopen(module5_records, closed):
    record = create(module5_records)
    service(module5_records).transition(record.id, closed, None, "simulation stop")
    with pytest.raises(InvalidTransitionError):
        service(module5_records).transition(
            record.id, "INVITED_SIMULATED", None, None
        )


def test_recruitment_notes_are_versioned(module5_records):
    record = create(module5_records)
    first = service(module5_records).add_note(record.id, "First simulated note.")
    second = service(module5_records).add_note(record.id, "Updated simulated note.")
    assert first.note_version == 1
    assert second.note_version == 2
    assert len(service(module5_records).notes(record.id)) == 2


@pytest.mark.parametrize(
    "note",
    ["x" * 2001, "Email example@example.com", "Phone +1 555 111 2222", "patient name: test"],
)
def test_invalid_recruitment_notes_are_rejected(module5_records, note):
    record = create(module5_records)
    with pytest.raises(RecruitmentValidationError):
        service(module5_records).add_note(record.id, note)


def test_recruitment_api_round_trip(module5_client):
    client, records = module5_client
    created = client.post(
        "/api/recruitment/records",
        json={
            "questionnaire_id": records["questionnaire"].id,
            "assessment_id": records["assessment"].id,
        },
    )
    assert created.status_code == 201
    record_id = created.json()["recruitment_record_id"]
    note = client.post(
        f"/api/recruitment/records/{record_id}/notes",
        json={"note_text": "Simulated review note."},
    )
    assert note.status_code == 201
    assert note.json()["actor"] == "SYSTEM_DEMO_REVIEWER"
    assert client.get(f"/api/recruitment/records/{record_id}/history").status_code == 200


def test_recruitment_api_rejects_skipped_stage(module5_client):
    client, records = module5_client
    record = client.post(
        "/api/recruitment/records",
        json={
            "questionnaire_id": records["questionnaire"].id,
            "assessment_id": records["assessment"].id,
        },
    ).json()
    response = client.patch(
        f"/api/recruitment/records/{record['recruitment_record_id']}/status",
        json={"status": "PRE_SCREENING_COMPLETED"},
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_recruitment_transition"


def test_source_deletion_is_restricted_by_recruitment_history(module5_records):
    record = create(module5_records)
    foreign_keys = RecruitmentTrackingRecord.__table__.foreign_keys
    assert any(item.target_fullname == "matching_runs.id" for item in foreign_keys)
    assert record.history[0].new_status == "IDENTIFIED"
    assert module5_records["db"].query(RecruitmentStatusHistory).count() == 1
