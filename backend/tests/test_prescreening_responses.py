import pytest
from sqlalchemy import text

from app.models.prescreening import PrescreeningResponse
from app.models.synthetic import SyntheticPatientProfile
from app.services.prescreening_response_service import (
    DuplicateResponseError,
    PrescreeningResponseService,
    ResponseValidationError,
)


def service(records):
    return PrescreeningResponseService(records["db"])


def create(records, question_index=0, status_value="ANSWERED", value="YES", note=None):
    return service(records).create(
        records["questionnaire"].id,
        question_id=records["questionnaire"].questions[question_index].id,
        response_status=status_value,
        response_value=value,
        reviewer_note=note,
        change_reason="test response",
    )


@pytest.mark.parametrize("value", ["YES", "NO"])
def test_valid_yes_no_responses(module5_records, value):
    item = create(module5_records, value=value)
    assert item.response_value == value
    assert item.response_version == 1


@pytest.mark.parametrize("value", ["MAYBE", 1, True, ""])
def test_invalid_yes_no_responses(module5_records, value):
    with pytest.raises(ResponseValidationError):
        create(module5_records, value=value)


def test_unknown_is_a_separate_status(module5_records):
    item = create(module5_records, status_value="UNKNOWN", value=None)
    assert item.response_status == "UNKNOWN"
    assert item.response_value is None


def test_answered_unknown_is_rejected(module5_records):
    with pytest.raises(ResponseValidationError):
        create(module5_records, value="UNKNOWN")


def test_valid_numeric_response(module5_records):
    item = create(module5_records, question_index=1, value=8.2)
    assert item.response_value == 8.2


@pytest.mark.parametrize("value", ["8.2", True, float("inf"), None])
def test_invalid_numeric_responses(module5_records, value):
    with pytest.raises(ResponseValidationError):
        create(module5_records, question_index=1, value=value)


def test_explicit_not_applicable(module5_records):
    item = create(
        module5_records,
        status_value="NOT_APPLICABLE",
        value="NOT_APPLICABLE",
    )
    assert item.response_status == "NOT_APPLICABLE"
    assert item.response_value is None


def test_not_answered_has_no_value(module5_records):
    item = create(module5_records, status_value="NOT_ANSWERED", value=None)
    assert item.response_status == "NOT_ANSWERED"


def test_missing_response_is_not_converted_to_no(module5_records):
    assert service(module5_records).list(
        module5_records["questionnaire"].id, page=1, page_size=20
    )[0] == []


def test_duplicate_response_is_rejected(module5_records):
    create(module5_records)
    with pytest.raises(DuplicateResponseError):
        create(module5_records, value="NO")


def test_response_update_preserves_history(module5_records):
    response = create(module5_records, value="YES")
    updated = service(module5_records).update(
        response.id,
        response_status="ANSWERED",
        response_value="NO",
        reviewer_note=None,
        change_reason="Corrected synthetic transcription",
    )
    assert updated.response_version == 2
    assert [item.response_value for item in updated.history] == ["YES", "NO"]


def test_response_update_does_not_modify_source_patient(module5_records):
    before = module5_records["patient"].age
    response = create(module5_records, value="NO")
    service(module5_records).update(
        response.id,
        response_status="ANSWERED",
        response_value="YES",
        reviewer_note=None,
        change_reason=None,
    )
    module5_records["db"].expire_all()
    assert (
        module5_records["db"]
        .query(SyntheticPatientProfile)
        .filter_by(id=module5_records["patient"].id)
        .one()
        .age
        == before
    )


@pytest.mark.parametrize(
    "note",
    [
        "Research contact: example@example.com",
        "Call +1 555 123 4567",
        "Medical record number: 123",
        "Postal address retained",
    ],
)
def test_direct_identifier_notes_are_rejected(module5_records, note):
    with pytest.raises(ResponseValidationError):
        create(module5_records, note=note)


def test_text_max_length_is_enforced(module5_records):
    with pytest.raises(ResponseValidationError):
        create(module5_records, question_index=2, value="x" * 2001)


def test_text_accepts_plain_reviewer_content(module5_records):
    item = create(
        module5_records,
        question_index=2,
        value="Requires researcher interpretation of the synthetic record.",
    )
    assert item.response_value.startswith("Requires")


def test_response_history_is_append_only(module5_records):
    item = create(module5_records)
    history_ids = [entry.id for entry in item.history]
    service(module5_records).update(
        item.id,
        response_status="ANSWERED",
        response_value="NO",
        reviewer_note=None,
        change_reason="revision",
    )
    histories = (
        module5_records["db"]
        .query(PrescreeningResponse)
        .filter_by(id=item.id)
        .one()
        .history
    )
    assert [entry.id for entry in histories][:1] == history_ids
    assert len(histories) == 2


def test_response_api_round_trip_and_history(module5_client):
    client, records = module5_client
    created = client.post(
        f"/api/prescreening/questionnaires/{records['questionnaire'].id}/responses",
        json={
            "question_id": records["questionnaire"].questions[0].id,
            "response_status": "ANSWERED",
            "response_value": "YES",
        },
    )
    assert created.status_code == 201
    response_id = created.json()["response_id"]
    updated = client.patch(
        f"/api/prescreening/responses/{response_id}",
        json={"response_status": "UNKNOWN", "response_value": None},
    )
    assert updated.status_code == 200
    history = client.get(f"/api/prescreening/responses/{response_id}/history")
    assert [item["response_version"] for item in history.json()["items"]] == [1, 2]


def test_response_api_rejects_contact_field(module5_client):
    client, records = module5_client
    response = client.post(
        f"/api/prescreening/questionnaires/{records['questionnaire'].id}/responses",
        json={
            "question_id": records["questionnaire"].questions[0].id,
            "response_status": "ANSWERED",
            "response_value": "YES",
            "email": "name@example.com",
        },
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    ("response_type", "options", "valid", "invalid"),
    [
        ("SINGLE_SELECT", ["A", "B"], "A", "C"),
        ("MULTI_SELECT", ["A", "B"], ["A", "B"], ["A", "C"]),
        ("DATE", None, "2026-01-15", "2026-02-30"),
    ],
)
def test_additional_response_types_are_strict(
    module5_records, response_type, options, valid, invalid
):
    question = module5_records["questionnaire"].questions[0]
    question.response_type = response_type
    question.response_options = options
    module5_records["db"].commit()
    accepted = create(module5_records, value=valid)
    assert accepted.response_value == valid
    with pytest.raises(ResponseValidationError):
        service(module5_records).update(
            accepted.id,
            response_status="ANSWERED",
            response_value=invalid,
            reviewer_note=None,
            change_reason="validation test",
        )
