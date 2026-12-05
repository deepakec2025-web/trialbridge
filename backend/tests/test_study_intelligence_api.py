import pytest


ANALYSIS = {
    "nct_id": "NCT12345678",
    "matching_run_id": None,
}


def payload(records):
    values = dict(ANALYSIS)
    values["matching_run_id"] = records["run"].id
    return values


def test_health_api(module6_client):
    response = module6_client[0].get("/api/study-intelligence/health")
    assert response.status_code == 200
    assert response.json()["deterministic"] is True


def test_diversity_api(module6_client):
    client, records = module6_client
    body = payload(records)
    body["cohort_id"] = records["cohort"].cohort_id
    response = client.post("/api/study-intelligence/diversity/analyze", json=body)
    assert response.status_code == 201
    assert response.json()["record"]["summary"]["synthetic_cohort_size"] == 2


def test_feasibility_api(module6_client):
    client, records = module6_client
    body = payload(records)
    body["cohort_id"] = records["cohort"].cohort_id
    response = client.post("/api/study-intelligence/feasibility/analyze", json=body)
    assert response.status_code == 201
    assert "indicators" in response.json()["record"]


def test_protocol_api(module6_client):
    client, records = module6_client
    response = client.post(
        "/api/study-intelligence/protocol/analyze",
        json={
            "nct_id": records["trial"].nct_id,
            "extraction_version": 1,
            "matching_run_id": records["run"].id,
        },
    )
    assert response.status_code == 201
    assert response.json()["record"]["stress_test_results"]


def test_site_profile_and_assessment_api(module6_client):
    client, records = module6_client
    created = client.post(
        "/api/study-intelligence/sites/profiles",
        json={
            "nct_id": records["trial"].nct_id,
            "facility_name": "API Site",
        },
    )
    assert created.status_code == 201
    profile_id = created.json()["record"]["id"]
    assessed = client.post(
        f"/api/study-intelligence/sites/profiles/{profile_id}/assess"
    )
    assert assessed.status_code == 201


@pytest.mark.parametrize(
    "path",
    [
        "/api/study-intelligence/diversity/analyses",
        "/api/study-intelligence/feasibility/analyses",
        "/api/study-intelligence/protocol/analyses",
        "/api/study-intelligence/sites/profiles",
    ],
)
def test_list_apis_paginate(module6_client, path):
    response = module6_client[0].get(f"{path}?page=1&page_size=1")
    assert response.status_code == 200
    assert response.json()["page_size"] == 1


def test_dashboard_api_warns_for_missing_analyses(module6_client):
    response = module6_client[0].get(
        "/api/study-intelligence/dashboard/NCT12345678"
    )
    assert response.status_code == 200
    assert response.json()["data_quality_warnings"]


def test_invalid_nct_api(module6_client):
    response = module6_client[0].get(
        "/api/study-intelligence/dashboard/NOT-VALID"
    )
    assert response.status_code == 400


def test_openapi_contains_required_endpoint(module6_client):
    paths = module6_client[0].get("/openapi.json").json()["paths"]
    assert "/api/study-intelligence/health" in paths
