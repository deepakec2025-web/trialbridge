from copy import deepcopy

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.api.trials import get_clinicaltrials_service
from app.db.base import Base
from app.db.database import get_db
from app.main import app
from app.models.criteria import EligibilityCriterion, EligibilityExtraction
from app.models.trial import Trial as TrialRecord
from app.services.clinicaltrials_service import TrialNotFoundError, transform_study


class CriteriaService:
    def __init__(self, study):
        self.study = transform_study(study)
        self.calls = 0

    async def get_trial(self, nct_id):
        self.calls += 1
        if nct_id != self.study.nct_id:
            raise TrialNotFoundError("The requested trial was not found.")
        return self.study


@pytest.fixture
def criteria_client(db_session, current_study):
    db, _ = db_session
    study = deepcopy(current_study)
    study["protocolSection"]["eligibilityModule"]["eligibilityCriteria"] = (
        "Inclusion Criteria:\n"
        "1. Age >= 18 years.\n"
        "2. HbA1c between 7% and 10%.\n"
        "Exclusion Criteria:\n"
        "1. Pregnant participants.\n"
        "2. Prior treatment failure requiring washout."
    )
    service = CriteriaService(study)

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_clinicaltrials_service] = lambda: service
    with TestClient(app) as client:
        yield client, service, db
    app.dependency_overrides.clear()


def test_extract_criteria_succeeds_and_persists_relationships(criteria_client):
    client, _, db = criteria_client
    response = client.post("/api/trials/NCT12345678/extract-criteria")

    assert response.status_code == 201
    payload = response.json()
    assert payload["extraction_version"] == 1
    assert payload["summary"] == {
        "total_criteria": 4,
        "inclusion_count": 2,
        "exclusion_count": 2,
        "needs_review_count": 1,
    }
    assert payload["original_eligibility_text_preserved"] is True
    assert payload["original_eligibility_text"].startswith("Inclusion Criteria:")
    extraction = db.query(EligibilityExtraction).one()
    assert extraction.trial.nct_id == "NCT12345678"
    assert len(extraction.criteria) == 4
    assert all(item.extraction_id == extraction.id for item in extraction.criteria)


def test_re_extraction_creates_append_only_version_history(criteria_client):
    client, _, db = criteria_client
    first = client.post("/api/trials/NCT12345678/extract-criteria").json()
    second = client.post("/api/trials/NCT12345678/extract-criteria").json()

    assert first["extraction_id"] != second["extraction_id"]
    assert first["extraction_version"] == 1
    assert second["extraction_version"] == 2
    assert db.query(EligibilityExtraction).count() == 2
    assert db.query(EligibilityCriterion).count() == 8

    history = client.get("/api/trials/NCT12345678/criteria/history")
    assert history.status_code == 200
    assert [item["extraction_version"] for item in history.json()["extractions"]] == [
        2,
        1,
    ]


def test_latest_and_specific_extraction_retrieval(criteria_client):
    client, _, _ = criteria_client
    client.post("/api/trials/NCT12345678/extract-criteria")
    client.post("/api/trials/nct12345678/extract-criteria")

    latest = client.get("/api/trials/NCT12345678/criteria").json()
    first = client.get(
        "/api/trials/NCT12345678/criteria", params={"extraction_version": 1}
    ).json()
    complete = client.get(f"/api/extractions/{first['extraction_id']}").json()

    assert latest["extraction_version"] == 2
    assert first["extraction_version"] == 1
    assert complete == first


def test_invalid_extraction_version_is_not_found(criteria_client):
    client, _, _ = criteria_client
    client.post("/api/trials/NCT12345678/extract-criteria")
    response = client.get(
        "/api/trials/NCT12345678/criteria",
        params={"extraction_version": 99},
    )
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "extraction_not_found"


def test_review_update_changes_only_review_fields(criteria_client):
    client, _, db = criteria_client
    extracted = client.post("/api/trials/NCT12345678/extract-criteria").json()
    criterion = extracted["exclusion_criteria"][1]
    original_text = criterion["original_text"]

    response = client.patch(
        f"/api/criteria/{criterion['criterion_id']}/review",
        json={
            "review_status": "REJECTED",
            "reviewer_note": "Requires protocol expert confirmation.",
        },
    )

    assert response.status_code == 200
    assert response.json()["review_status"] == "REJECTED"
    assert response.json()["original_text"] == original_text
    updated_extraction = db.query(EligibilityExtraction).one()
    assert updated_extraction.needs_review_count == 0


@pytest.mark.parametrize(
    "path",
    [
        "/api/criteria/999999/review",
        "/api/criteria/not-an-id/review",
    ],
)
def test_invalid_criterion_id_is_rejected(criteria_client, path):
    client, _, _ = criteria_client
    response = client.patch(
        path, json={"review_status": "NEEDS_REVIEW", "reviewer_note": None}
    )
    assert response.status_code in {404, 422}


def test_review_update_validates_payload(criteria_client):
    client, _, _ = criteria_client
    client.post("/api/trials/NCT12345678/extract-criteria")
    response = client.patch(
        "/api/criteria/1/review",
        json={"review_status": "CLINICALLY_VALID", "reviewer_note": "bad"},
    )
    assert response.status_code == 422


def test_missing_nct_id_or_invalid_payload_is_rejected(criteria_client):
    client, _, db = criteria_client
    invalid_id = client.post("/api/trials/not-an-id/extract-criteria")
    invalid_payload = client.post(
        "/api/trials/NCT12345678/extract-criteria", json={"unexpected": True}
    )
    assert invalid_id.status_code == 400
    assert invalid_payload.status_code == 422
    assert db.query(EligibilityExtraction).count() == 0


def test_unknown_trial_maps_to_not_found(criteria_client):
    client, _, _ = criteria_client
    response = client.post("/api/trials/NCT99999999/extract-criteria")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "trial_not_found"


def test_missing_eligibility_text_does_not_create_extraction(
    db_session, current_study
):
    db, _ = db_session
    study = deepcopy(current_study)
    study["protocolSection"]["eligibilityModule"]["eligibilityCriteria"] = None
    service = CriteriaService(study)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_clinicaltrials_service] = lambda: service
    try:
        with TestClient(app) as client:
            response = client.post("/api/trials/NCT12345678/extract-criteria")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "missing_eligibility_text"
    assert db.query(EligibilityExtraction).count() == 0


def test_database_failure_is_safe(criteria_client):
    client, _, _ = criteria_client
    secret = "criteria-database-secret"

    class FailingDatabase:
        def query(self, model):
            raise OperationalError(
                "SELECT 1", {}, Exception(f"connection failed password={secret}")
            )

        def rollback(self):
            return None

    def override_db():
        yield FailingDatabase()

    app.dependency_overrides[get_db] = override_db
    response = client.post("/api/trials/NCT12345678/extract-criteria")
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "database_unavailable"
    assert secret not in response.text


def test_empty_history_and_openapi_document(criteria_client):
    client, _, _ = criteria_client
    history = client.get("/api/trials/NCT12345678/criteria/history")
    assert history.status_code == 404

    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/trials/{nct_id}/extract-criteria" in paths
    assert "/api/trials/{nct_id}/criteria" in paths
    assert "/api/trials/{nct_id}/criteria/history" in paths
    assert "/api/extractions/{extraction_id}" in paths
    assert "/api/criteria/{criterion_id}/review" in paths
