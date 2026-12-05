import pytest
from sqlalchemy import text

from app.models.prescreening import PrescreeningQuestionnaire
from app.services.matching_service import MatchingService
from app.services.questionnaire_generation_service import (
    DuplicateQuestionnaireError,
    ExtractionNotFoundError,
    MatchingRunNotFoundError,
    QuestionnaireGenerationService,
    SyntheticPatientNotFoundError,
    TrialNotFoundError,
)


def generate(records, **overrides):
    values = {
        "nct_id": "NCT12345678",
        "synthetic_patient_id": records["patient"].patient_id,
        "matching_run_id": records["run"].id,
        "extraction_version": 1,
        "new_version": False,
    }
    values.update(overrides)
    return QuestionnaireGenerationService(records["db"]).generate(**values)


def test_questionnaire_generation_uses_exact_matching_run(module5_records):
    item = module5_records["questionnaire"]
    assert item.matching_run_id == module5_records["run"].id
    assert item.extraction_version == 1
    assert len(item.questions) == 3


def test_every_question_preserves_source_criterion(module5_records):
    assert [item.criterion_id for item in module5_records["questionnaire"].questions] == [
        item.id for item in module5_records["extraction"].criteria
    ]


def test_original_criterion_text_and_type_are_preserved(module5_records):
    source = module5_records["extraction"].criteria
    questions = module5_records["questionnaire"].questions
    assert [item.original_criterion_text for item in questions] == [
        item.original_text for item in source
    ]
    assert [item.criterion_type for item in questions] == [
        item.criterion_type for item in source
    ]


def test_complex_criterion_requires_manual_review(module5_records):
    complex_question = module5_records["questionnaire"].questions[2]
    assert complex_question.manual_review_required is True
    assert complex_question.response_type == "TEXT"
    assert complex_question.review_reason


@pytest.mark.parametrize(
    ("overrides", "error"),
    [
        ({"nct_id": "NCT99999999"}, TrialNotFoundError),
        ({"synthetic_patient_id": "SYN-PAT-UNKNOWN"}, SyntheticPatientNotFoundError),
        ({"matching_run_id": 9999}, MatchingRunNotFoundError),
        ({"extraction_version": 2}, ExtractionNotFoundError),
    ],
)
def test_generation_rejects_invalid_sources(module5_records, overrides, error):
    with pytest.raises(error):
        generate(module5_records, **overrides)


def test_duplicate_questionnaire_is_prevented(module5_records):
    with pytest.raises(DuplicateQuestionnaireError):
        generate(module5_records)
    assert module5_records["db"].query(PrescreeningQuestionnaire).count() == 1


def test_new_questionnaire_version_archives_previous(module5_records):
    second = generate(module5_records, new_version=True)
    assert second.questionnaire_version == 2
    assert module5_records["questionnaire"].questionnaire_status == "ARCHIVED"
    assert module5_records["db"].query(PrescreeningQuestionnaire).count() == 2


def test_non_synthetic_patient_is_rejected(module5_records):
    db = module5_records["db"]
    db.execute(text("PRAGMA ignore_check_constraints=ON"))
    db.execute(
        text(
            "UPDATE synthetic_patient_profiles SET is_synthetic=0 "
            "WHERE patient_id='SYN-PAT-MATCH-1'"
        )
    )
    db.commit()
    db.expire_all()
    with pytest.raises(SyntheticPatientNotFoundError):
        generate(module5_records)


def test_patient_must_belong_to_matching_run(module5_records):
    second = module5_records["patients"][1]
    with pytest.raises(SyntheticPatientNotFoundError):
        generate(module5_records, synthetic_patient_id=second.patient_id)


def test_generation_rolls_back_partial_questionnaire(module5_records, monkeypatch):
    service = QuestionnaireGenerationService(module5_records["db"])
    second_run = MatchingService(module5_records["db"]).run_matching(
        "NCT12345678",
        1,
        [module5_records["patients"][1].patient_id],
    )
    monkeypatch.setattr(service, "_question", lambda *args: (_ for _ in ()).throw(RuntimeError()))
    with pytest.raises(RuntimeError):
        service.generate(
            nct_id="NCT12345678",
            synthetic_patient_id=module5_records["patients"][1].patient_id,
            matching_run_id=second_run.id,
            extraction_version=1,
            new_version=False,
        )
    assert module5_records["db"].query(PrescreeningQuestionnaire).count() == 1


def test_generation_service_lists_and_paginates(module5_records):
    items, total = QuestionnaireGenerationService(module5_records["db"]).list(
        nct_id="NCT12345678",
        patient_id=module5_records["patient"].patient_id,
        page=1,
        page_size=1,
    )
    assert total == 1
    assert items == [module5_records["questionnaire"]]


def test_questionnaire_generation_api_returns_warning(module5_client):
    client, records = module5_client
    client.delete
    response = client.get(f"/api/prescreening/questionnaires/{records['questionnaire'].id}")
    assert response.status_code == 200
    assert "synthetic data" in response.json()["disclaimer"]


def test_duplicate_questionnaire_api_returns_conflict(module5_client):
    client, records = module5_client
    response = client.post(
        "/api/prescreening/questionnaires/generate",
        json={
            "nct_id": "NCT12345678",
            "synthetic_patient_id": records["patient"].patient_id,
            "matching_run_id": records["run"].id,
            "extraction_version": 1,
        },
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "questionnaire_already_exists"
