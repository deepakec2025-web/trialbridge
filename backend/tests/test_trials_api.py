from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.trials import get_clinicaltrials_service
from app.db.base import Base
from app.db.database import get_db
from app.main import app
from app.models.trial import Trial as TrialRecord
from app.schemas.trial_schema import Trial
from app.services.clinicaltrials_service import (
    ClinicalTrialsService,
    ClinicalTrialsError,
    ClinicalTrialsTimeoutError,
    InvalidPageTokenError,
    MalformedApiResponseError,
    TrialNotFoundError,
    transform_study,
)


class StubService:
    def __init__(self, studies: list[Trial]) -> None:
        self.studies = studies
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def search_trials(self, **kwargs):
        self.calls.append(("search", kwargs))
        from app.schemas.trial_schema import FilterMetadata, TrialSearchResponse

        return TrialSearchResponse(
            studies=self.studies,
            next_page_token="next-token",
            has_next_page=True,
            filters=FilterMetadata(
                received_count=len(self.studies),
                returned_count=len(self.studies),
                excluded_count=0,
                exclusions=[],
                freshness_enabled=True,
                exclude_unknown_status=True,
            ),
        )

    async def get_trial(self, nct_id: str) -> Trial:
        self.calls.append(("get", {"nct_id": nct_id}))
        return next(trial for trial in self.studies if trial.nct_id == nct_id)

    async def health(self) -> bool:
        return True


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = factory()
    yield db, factory
    db.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def client(db_session, current_study):
    db, _ = db_session
    service = StubService([transform_study(current_study)])

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_clinicaltrials_service] = lambda: service
    with TestClient(app) as test_client:
        yield test_client, service, db
    app.dependency_overrides.clear()


def test_search_endpoint_validates_and_persists(client):
    test_client, service, db = client
    response = test_client.get(
        "/api/trials/search",
        params={
            "condition": " example ",
            "intervention": "drug",
            "page_size": 17,
            "page_token": "token",
            "exclude_unknown": True,
            "freshness_filter": True,
        },
    )
    assert response.status_code == 200
    assert response.json()["has_next_page"] is True
    assert service.calls[0][1]["condition"] == "example"
    assert service.calls[0][1]["page_size"] == 17
    assert db.query(TrialRecord).count() == 1


def test_search_requires_a_condition_or_intervention(client):
    test_client, _, _ = client
    response = test_client.get("/api/trials/search")
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "missing_search_term"


def test_detail_retrieval_upserts_duplicate_nct_id(client):
    test_client, _, db = client
    first = test_client.get("/api/trials/NCT12345678")
    second = test_client.get("/api/trials/nct12345678")
    assert first.status_code == second.status_code == 200
    assert db.query(TrialRecord).filter_by(nct_id="NCT12345678").count() == 1


def test_invalid_nct_id_is_rejected(client):
    test_client, _, _ = client
    response = test_client.get("/api/trials/not-an-id")
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "invalid_nct_id"


def test_eligibility_returns_original_cleaned_and_source(client):
    test_client, _, _ = client
    response = test_client.get("/api/trials/NCT12345678/eligibility")
    assert response.status_code == 200
    payload = response.json()
    assert payload["original_eligibility_text"].startswith("Inclusion Criteria")
    assert "\\>" not in payload["cleaned_eligibility_text"]
    assert payload["source"] == "ClinicalTrials.gov API v2"


def test_health_reports_integration_status(client):
    test_client, _, _ = client
    response = test_client.get("/api/trials/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "clinicaltrials_api": "ok",
        "database": "ok",
    }


def test_swagger_document_includes_all_endpoints(client):
    test_client, _, _ = client
    paths = test_client.get("/openapi.json").json()["paths"]
    assert "/api/trials/search" in paths
    assert "/api/trials/health" in paths
    assert "/api/trials/{nct_id}" in paths
    assert "/api/trials/{nct_id}/eligibility" in paths


def test_upstream_timeout_maps_to_gateway_timeout(client):
    test_client, _, _ = client

    class TimeoutService(StubService):
        async def get_trial(self, nct_id: str) -> Trial:
            raise ClinicalTrialsTimeoutError("timeout")

    app.dependency_overrides[get_clinicaltrials_service] = lambda: TimeoutService([])
    response = test_client.get("/api/trials/NCT12345678")
    assert response.status_code == 504
    assert response.json()["detail"]["code"] == "clinicaltrials_timeout"


@pytest.mark.parametrize(
    "error, expected_status, expected_code",
    [
        (
            TrialNotFoundError("The requested trial was not found."),
            404,
            "trial_not_found",
        ),
        (
            ClinicalTrialsError("ClinicalTrials.gov is currently unavailable."),
            502,
            "clinicaltrials_error",
        ),
        (
            MalformedApiResponseError(
                "ClinicalTrials.gov returned an unexpected response shape."
            ),
            502,
            "malformed_api_response",
        ),
    ],
)
def test_upstream_detail_failures_have_safe_api_responses(
    client, error, expected_status, expected_code
):
    test_client, _, _ = client

    class FailingService(StubService):
        async def get_trial(self, nct_id: str) -> Trial:
            raise error

    app.dependency_overrides[get_clinicaltrials_service] = lambda: FailingService([])
    response = test_client.get("/api/trials/NCT12345678")
    assert response.status_code == expected_status
    assert response.json()["detail"]["code"] == expected_code
    assert "traceback" not in response.text.lower()


def test_invalid_pagination_token_maps_to_bad_request(client):
    test_client, _, _ = client

    class FailingService(StubService):
        async def search_trials(self, **kwargs):
            raise InvalidPageTokenError(
                "ClinicalTrials.gov rejected the request; check the page token."
            )

    app.dependency_overrides[get_clinicaltrials_service] = lambda: FailingService([])
    response = test_client.get(
        "/api/trials/search",
        params={"condition": "cancer", "page_token": "invalid"},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "invalid_page_token"


def test_database_failure_returns_generic_safe_response(client):
    test_client, _, _ = client
    password = "database-super-secret"

    class FailingDatabase:
        def query(self, model):
            raise OperationalError(
                "SELECT 1",
                {},
                Exception(f"connection failed password={password}"),
            )

        def rollback(self):
            return None

    def override_db():
        yield FailingDatabase()

    app.dependency_overrides[get_db] = override_db
    response = test_client.get("/api/trials/NCT12345678")
    assert response.status_code == 503
    assert response.json() == {
        "detail": {
            "code": "database_unavailable",
            "message": "The TrialBridge database is unavailable.",
        }
    }
    assert password not in response.text


def test_database_health_failure_is_reported_without_secret(client):
    test_client, _, _ = client
    password = "health-super-secret"

    class FailingHealthDatabase:
        def execute(self, statement):
            raise OperationalError(
                "SELECT 1",
                {},
                Exception(f"connection failed password={password}"),
            )

    def override_db():
        yield FailingHealthDatabase()

    app.dependency_overrides[get_db] = override_db
    response = test_client.get("/api/trials/health")
    assert response.status_code == 200
    assert response.json()["status"] == "degraded"
    assert response.json()["database"] == "unavailable"
    assert password not in response.text
