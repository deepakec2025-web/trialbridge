from datetime import date

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.db.database import get_db
from app.main import app
from app.models.synthetic import SyntheticPatientProfile
from app.services.matching_service import MatchingService


@pytest.fixture
def matching_client(matching_records):
    db = matching_records["db"]

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        yield client, matching_records
    app.dependency_overrides.clear()


def payload(records, *, patient_ids=None, **overrides):
    body = {
        "nct_id": "NCT12345678",
        "extraction_version": 1,
        "patient_ids": patient_ids
        or [item.patient_id for item in records["patients"]],
    }
    body.update(overrides)
    return body


def create_run(client, records):
    return client.post("/api/matching/run", json=payload(records))


def test_start_matching_endpoint(matching_client):
    client, records = matching_client
    response = create_run(client, records)
    assert response.status_code == 201
    body = response.json()
    assert body["patient_count"] == 2
    assert body["overall_counts"] == {
        "POTENTIAL_MATCH": 0,
        "NEEDS_REVIEW": 1,
        "NOT_MATCHED": 1,
    }
    assert len(body["patient_results"][0]["criterion_results"]) == 3
    assert "not final eligibility decisions" in body["disclaimer"]


@pytest.mark.parametrize(
    "path",
    [
        "/api/matching/runs",
        "/api/matching/runs/1",
        "/api/matching/runs/1/patients/SYN-PAT-MATCH-1",
        "/api/matching/patients/SYN-PAT-MATCH-1/history",
        "/api/matching/trials/NCT12345678/summary",
    ],
)
def test_retrieval_endpoints(matching_client, path):
    client, records = matching_client
    create_run(client, records)
    response = client.get(path)
    assert response.status_code == 200
    assert "not" in response.text.lower()


def test_list_runs_filters_and_pagination(matching_client):
    client, records = matching_client
    create_run(client, records)
    create_run(client, records)
    response = client.get(
        "/api/matching/runs",
        params={
            "nct_id": "NCT12345678",
            "patient_id": "SYN-PAT-MATCH-1",
            "overall_classification": "NEEDS_REVIEW",
            "page": 2,
            "page_size": 1,
        },
    )
    assert response.status_code == 200
    assert response.json()["total"] == 2
    assert len(response.json()["items"]) == 1


def test_patient_history_preserves_previous_runs(matching_client):
    client, records = matching_client
    create_run(client, records)
    create_run(client, records)
    response = client.get("/api/matching/patients/SYN-PAT-MATCH-1/history")
    assert response.status_code == 200
    assert response.json()["total"] == 2


def test_trial_summary_endpoint(matching_client):
    client, records = matching_client
    create_run(client, records)
    response = client.get("/api/matching/trials/NCT12345678/summary")
    assert response.status_code == 200
    body = response.json()
    assert body["synthetic_patients_assessed"] == 2
    assert body["criterion_status_totals"]["MET"] == 3
    assert body["criterion_status_totals"]["NOT_MET"] == 1
    assert body["criterion_status_totals"]["NEEDS_REVIEW"] == 2


@pytest.mark.parametrize(
    "body",
    [
        {"nct_id": "bad", "extraction_version": 1, "patient_ids": ["SYN-PAT-MATCH-1"]},
        {"nct_id": "NCT12345678", "extraction_version": 0, "patient_ids": ["SYN-PAT-MATCH-1"]},
        {"nct_id": "NCT12345678", "extraction_version": 1, "patient_ids": []},
        {
            "nct_id": "NCT12345678",
            "extraction_version": 1,
            "patient_ids": ["SYN-PAT-MATCH-1", "SYN-PAT-MATCH-1"],
        },
    ],
)
def test_matching_request_validation(matching_client, body):
    client, _ = matching_client
    assert client.post("/api/matching/run", json=body).status_code == 422


def test_invalid_trial_returns_not_found(matching_client):
    client, records = matching_client
    response = client.post(
        "/api/matching/run",
        json=payload(records, nct_id="NCT99999999"),
    )
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "trial_not_found"


def test_missing_extraction_returns_not_found(matching_client):
    client, records = matching_client
    response = client.post(
        "/api/matching/run",
        json=payload(records, extraction_version=2),
    )
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "extraction_not_found"


def test_missing_patient_returns_not_found(matching_client):
    client, records = matching_client
    response = client.post(
        "/api/matching/run",
        json=payload(records, patient_ids=["SYN-PAT-UNKNOWN"]),
    )
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "synthetic_patient_not_found"


def test_non_synthetic_patient_is_rejected(matching_client):
    client, records = matching_client
    records["db"].execute(text("PRAGMA ignore_check_constraints=ON"))
    records["db"].execute(
        text(
            "UPDATE synthetic_patient_profiles SET is_synthetic = 0 "
            "WHERE patient_id = 'SYN-PAT-MATCH-1'"
        )
    )
    records["db"].commit()
    records["db"].expire_all()
    response = client.post(
        "/api/matching/run",
        json=payload(
            records,
            patient_ids=["SYN-PAT-MATCH-1"],
        ),
    )
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "non_synthetic_patient"


def test_invalid_nct_path_returns_bad_request(matching_client):
    client, _ = matching_client
    response = client.get("/api/matching/trials/not-an-nct/summary")
    assert response.status_code == 400


def test_invalid_pagination(matching_client):
    client, _ = matching_client
    assert client.get("/api/matching/runs", params={"page": 0}).status_code == 422
    assert (
        client.get("/api/matching/runs", params={"page_size": 101}).status_code
        == 422
    )


def test_invalid_date_range(matching_client):
    client, _ = matching_client
    response = client.get(
        "/api/matching/runs",
        params={
            "start_date": "2026-02-01T00:00:00Z",
            "end_date": "2026-01-01T00:00:00Z",
        },
    )
    assert response.status_code == 422


def test_database_failure_is_hidden(matching_client, monkeypatch):
    client, records = matching_client

    def fail(*args, **kwargs):
        raise SQLAlchemyError("credentials should not escape")

    monkeypatch.setattr(MatchingService, "run_matching", fail)
    response = client.post("/api/matching/run", json=payload(records))
    assert response.status_code == 503
    assert "credentials" not in response.text


def test_matching_paths_appear_in_openapi(matching_client):
    client, _ = matching_client
    paths = client.get("/openapi.json").json()["paths"]
    expected = {
        "/api/matching/run",
        "/api/matching/runs",
        "/api/matching/runs/{run_id}",
        "/api/matching/runs/{run_id}/patients/{patient_id}",
        "/api/matching/patients/{patient_id}/history",
        "/api/matching/trials/{nct_id}/summary",
    }
    assert expected.issubset(paths)
