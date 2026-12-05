from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.db.database import get_db
from app.main import app
from app.models.criteria import EligibilityCriterion, EligibilityExtraction
from app.models.synthetic import (
    SyntheticCohort,
    SyntheticPatientProfile,
)
from app.models.trial import Trial


@pytest.fixture
def synthetic_client(db_session):
    db, _ = db_session

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        yield client, db
    app.dependency_overrides.clear()


def generate(client, **overrides):
    payload = {
        "scenario": "T2DM",
        "profile_type": "COMPLETE",
        "patient_count": 5,
        "random_seed": 42,
        "include_missing_values": True,
    }
    payload.update(overrides)
    return client.post("/api/synthetic/cohorts/generate", json=payload)


def test_generate_cohort_endpoint(synthetic_client):
    client, db = synthetic_client
    response = generate(client)
    assert response.status_code == 201
    assert response.json()["generated_patient_count"] == 5
    assert response.json()["validation"]["is_valid"] is True
    assert "research and software testing only" in response.json()["synthetic_warning"]
    assert db.query(SyntheticCohort).count() == 1
    assert db.query(SyntheticPatientProfile).count() == 5


def test_list_and_get_cohort_endpoints(synthetic_client):
    client, _ = synthetic_client
    cohort_id = generate(client).json()["cohort_id"]
    listing = client.get("/api/synthetic/cohorts")
    detail = client.get(f"/api/synthetic/cohorts/{cohort_id}")
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    assert detail.status_code == 200
    assert detail.json()["cohort_id"] == cohort_id
    assert "distribution_note" in detail.json()["generation_configuration"]


def test_cohort_listing_pagination(synthetic_client):
    client, _ = synthetic_client
    generate(client, random_seed=1)
    generate(client, random_seed=2)
    page_one = client.get("/api/synthetic/cohorts", params={"page_size": 1})
    page_two = client.get(
        "/api/synthetic/cohorts", params={"page": 2, "page_size": 1}
    )
    assert page_one.json()["total"] == 2
    assert len(page_one.json()["items"]) == 1
    assert len(page_two.json()["items"]) == 1
    assert page_one.json()["items"][0]["cohort_id"] != page_two.json()["items"][0]["cohort_id"]


def test_patient_listing_and_detail_endpoints(synthetic_client):
    client, _ = synthetic_client
    cohort_id = generate(client).json()["cohort_id"]
    listing = client.get(
        f"/api/synthetic/cohorts/{cohort_id}/patients",
        params={"page": 1, "page_size": 2},
    )
    assert listing.status_code == 200
    assert listing.json()["total"] == 5
    assert len(listing.json()["items"]) == 2
    patient_id = listing.json()["items"][0]["patient_id"]
    detail = client.get(f"/api/synthetic/patients/{patient_id}")
    assert detail.status_code == 200
    assert detail.json()["is_synthetic"] is True


def test_patient_listing_filters_by_age_and_diagnosis(synthetic_client):
    client, _ = synthetic_client
    cohort_id = generate(client).json()["cohort_id"]
    response = client.get(
        f"/api/synthetic/cohorts/{cohort_id}/patients",
        params={"diagnosis": "diabetes", "age_min": 18, "age_max": 85},
    )
    assert response.status_code == 200
    assert response.json()["total"] == 5


def test_patient_validation_endpoint(synthetic_client):
    client, _ = synthetic_client
    cohort_id = generate(client).json()["cohort_id"]
    patient = client.get(
        f"/api/synthetic/cohorts/{cohort_id}/patients"
    ).json()["items"][0]
    response = client.post(
        f"/api/synthetic/patients/{patient['patient_id']}/validate"
    )
    assert response.status_code == 200
    assert response.json()["validation"]["is_valid"] is True


def test_cohort_validation_endpoint(synthetic_client):
    client, _ = synthetic_client
    cohort_id = generate(client).json()["cohort_id"]
    response = client.post(f"/api/synthetic/cohorts/{cohort_id}/validate")
    assert response.status_code == 200
    assert response.json()["patient_count"] == 5
    assert response.json()["valid_patient_count"] == 5


@pytest.mark.parametrize(
    "field,value",
    [
        ("scenario", "UNKNOWN"),
        ("profile_type", "UNKNOWN"),
        ("patient_count", 0),
        ("patient_count", 501),
        ("random_seed", -1),
    ],
)
def test_generate_rejects_invalid_inputs(synthetic_client, field, value):
    client, _ = synthetic_client
    response = generate(client, **{field: value})
    assert response.status_code == 422


@pytest.mark.parametrize(
    "path",
    [
        "/api/synthetic/cohorts/UNKNOWN",
        "/api/synthetic/patients/UNKNOWN",
        "/api/synthetic/cohorts/UNKNOWN/patients",
        "/api/synthetic/cohorts/UNKNOWN/validate",
        "/api/synthetic/patients/UNKNOWN/validate",
    ],
)
def test_unknown_resources_return_not_found(synthetic_client, path):
    client, _ = synthetic_client
    response = client.post(path) if path.endswith("validate") else client.get(path)
    assert response.status_code == 404


def test_cohort_deletion_cascades_only_to_its_patients(synthetic_client):
    client, db = synthetic_client
    unrelated = Trial(
        nct_id="NCT99999999",
        brief_title="Unrelated",
        conditions=[],
        study_phase=[],
        interventions=[],
        study_locations=[],
        original_raw_api_response={},
        last_update_date=date.today(),
    )
    db.add(unrelated)
    db.flush()
    extraction = EligibilityExtraction(
        trial_id=unrelated.id,
        nct_id=unrelated.nct_id,
        original_eligibility_text="Age >= 18",
        extraction_version=1,
        extraction_method="test",
        inclusion_count=1,
        exclusion_count=0,
        needs_review_count=0,
        extraction_status="COMPLETED",
    )
    db.add(extraction)
    db.flush()
    db.add(
        EligibilityCriterion(
            extraction_id=extraction.id,
            nct_id=unrelated.nct_id,
            sequence=1,
            criterion_type="INCLUSION",
            category="AGE",
            original_text="Age >= 18",
            normalized_text="Age >= 18",
            confidence=1.0,
            review_status="AUTO_EXTRACTED",
            extraction_method="test",
            extraction_version=1,
        )
    )
    db.commit()
    first = generate(client).json()["cohort_id"]
    second = generate(client, random_seed=43).json()["cohort_id"]
    response = client.delete(f"/api/synthetic/cohorts/{first}")
    assert response.status_code == 204
    assert db.query(SyntheticCohort).count() == 1
    assert db.query(SyntheticCohort).one().cohort_id == second
    assert db.query(SyntheticPatientProfile).count() == 5
    assert db.query(Trial).filter(Trial.nct_id == "NCT99999999").count() == 1
    assert db.query(EligibilityExtraction).count() == 1
    assert db.query(EligibilityCriterion).count() == 1


def test_openapi_contains_synthetic_routes(synthetic_client):
    client, _ = synthetic_client
    paths = client.get("/openapi.json").json()["paths"]
    expected = {
        "/api/synthetic/cohorts/generate",
        "/api/synthetic/cohorts",
        "/api/synthetic/cohorts/{cohort_id}",
        "/api/synthetic/cohorts/{cohort_id}/patients",
        "/api/synthetic/patients/{patient_id}",
        "/api/synthetic/patients/{patient_id}/validate",
        "/api/synthetic/cohorts/{cohort_id}/validate",
    }
    assert expected.issubset(paths)
