from copy import deepcopy
from datetime import date, datetime, timezone
from typing import Any

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.db.base import Base
from app.services.clinicaltrials_service import ClinicalTrialsService
from app.api.dependencies import get_current_user
from app.models.auth import User


@pytest.fixture(autouse=True)
def authenticated_test_user():
    from app.main import app

    admin = User(
        id=1,
        email="test-admin@example.test",
        display_name="Test Administrator",
        provider="google",
        provider_subject="test-admin",
        role="ADMIN",
        account_status="ACTIVE",
    )
    app.dependency_overrides[get_current_user] = lambda: admin
    yield admin
    app.dependency_overrides.pop(get_current_user, None)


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


@pytest.fixture
def matching_records(db_session):
    from app.models.criteria import EligibilityCriterion, EligibilityExtraction
    from app.models.synthetic import (
        SyntheticCohort,
        SyntheticLaboratoryMeasurement,
        SyntheticPatientProfile,
    )
    from app.models.trial import Trial

    db, _ = db_session
    trial = Trial(
        nct_id="NCT12345678",
        brief_title="Matching test trial",
        conditions=["Diabetes"],
        study_phase=["PHASE2"],
        interventions=[],
        study_locations=[],
        original_raw_api_response={},
        last_update_date=date.today(),
    )
    db.add(trial)
    db.flush()
    extraction = EligibilityExtraction(
        trial_id=trial.id,
        nct_id=trial.nct_id,
        original_eligibility_text="Inclusion criteria",
        extraction_version=1,
        extraction_method="DETERMINISTIC_RULES",
        inclusion_count=3,
        exclusion_count=0,
        needs_review_count=1,
        extraction_status="COMPLETED",
    )
    extraction.criteria = [
        EligibilityCriterion(
            nct_id=trial.nct_id,
            sequence=1,
            criterion_type="INCLUSION",
            category="AGE",
            original_text="Age >= 18 years",
            normalized_text="Age >= 18 years",
            extracted_value=18,
            operator=">=",
            unit="years",
            logical_relationship="UNKNOWN",
            confidence=0.95,
            review_status="AUTO_EXTRACTED",
            extraction_method="DETERMINISTIC_RULES",
            extraction_version=1,
        ),
        EligibilityCriterion(
            nct_id=trial.nct_id,
            sequence=2,
            criterion_type="INCLUSION",
            category="LABORATORY",
            original_text="HbA1c >= 7%",
            normalized_text="HbA1c >= 7%",
            extracted_value=7,
            operator=">=",
            unit="%",
            clinical_concept="Glycated Hemoglobin",
            logical_relationship="UNKNOWN",
            confidence=0.9,
            review_status="AUTO_EXTRACTED",
            extraction_method="DETERMINISTIC_RULES",
            extraction_version=1,
        ),
        EligibilityCriterion(
            nct_id=trial.nct_id,
            sequence=3,
            criterion_type="INCLUSION",
            category="ORGAN_FUNCTION",
            original_text="Adequate renal function",
            normalized_text="Adequate renal function",
            logical_relationship="UNKNOWN",
            confidence=0.3,
            review_status="NEEDS_REVIEW",
            review_reason="Ambiguous clinical wording requires human interpretation.",
            extraction_method="DETERMINISTIC_RULES",
            extraction_version=1,
        ),
    ]
    db.add(extraction)
    cohort = SyntheticCohort(
        cohort_id="SYN-COHORT-MATCHING",
        scenario="T2DM",
        profile_type="COMPLETE",
        requested_patient_count=2,
        generated_patient_count=2,
        random_seed=7,
        generator_version="1.0",
        generation_configuration_version="1.0",
        generation_configuration={"include_missing_values": False},
        validation_summary={"is_valid": True, "errors": [], "warnings": []},
        is_synthetic=True,
    )
    profiles = []
    for index, age in enumerate((25, 17), start=1):
        profile = SyntheticPatientProfile(
            patient_id=f"SYN-PAT-MATCH-{index}",
            cohort_id=cohort.cohort_id,
            profile_type="COMPLETE",
            age=age,
            sex_recorded="UNSPECIFIED",
            gender_identity="UNSPECIFIED",
            broad_region="EUROPE",
            is_synthetic=True,
            generated_at=datetime.now(timezone.utc),
            generator_version="1.0",
            generation_configuration_version="1.0",
            random_seed=7,
            anthropometrics={},
            medical_history={},
            field_provenance={},
            data_completeness="COMPLETE",
        )
        profile.laboratory_measurements = [
            SyntheticLaboratoryMeasurement(
                parameter="HbA1c",
                value=8.2,
                unit="%",
                is_missing=False,
                provenance={"synthetic_only": True},
            )
        ]
        profiles.append(profile)
    cohort.patients = profiles
    db.add(cohort)
    db.commit()
    return {
        "trial": trial,
        "extraction": extraction,
        "cohort": cohort,
        "patients": profiles,
        "db": db,
    }


@pytest.fixture
def module5_records(matching_records):
    from app.services.matching_service import MatchingService
    from app.services.prescreening_assessment_service import (
        PrescreeningAssessmentService,
    )
    from app.services.questionnaire_generation_service import (
        QuestionnaireGenerationService,
    )

    patient = matching_records["patients"][0]
    run = MatchingService(matching_records["db"]).run_matching(
        "NCT12345678", 1, [patient.patient_id]
    )
    questionnaire_service = QuestionnaireGenerationService(matching_records["db"])
    questionnaire = questionnaire_service.generate(
        nct_id="NCT12345678",
        synthetic_patient_id=patient.patient_id,
        matching_run_id=run.id,
        extraction_version=1,
        new_version=False,
    )
    assessment = PrescreeningAssessmentService(matching_records["db"]).assess(
        questionnaire.id
    )
    return {
        **matching_records,
        "run": run,
        "patient": patient,
        "questionnaire": questionnaire,
        "assessment": assessment,
    }


@pytest.fixture
def module5_client(module5_records):
    from fastapi.testclient import TestClient

    from app.db.database import get_db
    from app.main import app

    db = module5_records["db"]

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        yield client, module5_records
    app.dependency_overrides.clear()


@pytest.fixture
def module6_records(module5_records):
    return module5_records


@pytest.fixture
def module6_client(module6_records):
    from fastapi.testclient import TestClient

    from app.db.database import get_db
    from app.main import app

    db = module6_records["db"]

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        yield client, module6_records
    app.dependency_overrides.clear()
