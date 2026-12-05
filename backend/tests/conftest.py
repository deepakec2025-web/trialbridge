from copy import deepcopy
from typing import Any

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.db.base import Base
from app.services.clinicaltrials_service import ClinicalTrialsService


def study_payload(
    nct_id: str = "NCT12345678",
    *,
    status: str = "RECRUITING",
    update_date: str | None = "2099-06-15",
    eligibility: str | None = "Inclusion Criteria:\nAge \\>= 18",
) -> dict[str, Any]:
    update_struct = (
        {"date": update_date, "type": "ACTUAL"} if update_date is not None else None
    )
    return {
        "protocolSection": {
            "identificationModule": {
                "nctId": nct_id,
                "briefTitle": "Example clinical trial",
                "officialTitle": "Official example clinical trial",
            },
            "statusModule": {
                "overallStatus": status,
                "startDateStruct": {"date": "2098-01-01", "type": "ACTUAL"},
                "completionDateStruct": {
                    "date": "2100-01-01",
                    "type": "ESTIMATED",
                },
                "lastUpdatePostDateStruct": update_struct,
            },
            "sponsorCollaboratorsModule": {
                "leadSponsor": {"name": "Example Sponsor", "class": "OTHER"},
                "collaborators": [{"name": "Partner", "class": "OTHER"}],
            },
            "descriptionModule": {"briefSummary": "A mocked study summary."},
            "designModule": {
                "studyType": "INTERVENTIONAL",
                "phases": ["PHASE2"],
                "designInfo": {"primaryPurpose": "TREATMENT"},
            },
            "armsInterventionsModule": {
                "interventions": [
                    {
                        "type": "DRUG",
                        "name": "Example intervention",
                        "description": "Mocked.",
                    }
                ]
            },
            "conditionsModule": {"conditions": ["Example condition"]},
            "eligibilityModule": {"eligibilityCriteria": eligibility},
            "contactsLocationsModule": {
                "locations": [
                    {
                        "facility": "Example Site",
                        "city": "Boston",
                        "state": "Massachusetts",
                        "zip": "02101",
                        "country": "United States",
                    }
                ]
            },
        }
    }


@pytest.fixture
def settings() -> Settings:
    return Settings(
        clinicaltrials_api_base_url="https://clinicaltrials.test/api/v2",
        clinicaltrials_timeout_seconds=1,
        clinicaltrials_page_size=25,
        clinicaltrials_freshness_years=2,
        database_url="sqlite://",
    )


@pytest.fixture
def service_factory(settings: Settings):
    def factory(handler) -> ClinicalTrialsService:
        client = httpx.AsyncClient(
            base_url=settings.clinicaltrials_api_base_url,
            transport=httpx.MockTransport(handler),
        )
        return ClinicalTrialsService(settings, client)

    return factory


@pytest.fixture
def current_study() -> dict[str, Any]:
    return study_payload()


@pytest.fixture
def copy_study():
    return lambda study: deepcopy(study)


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
