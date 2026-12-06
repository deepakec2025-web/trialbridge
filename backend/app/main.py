from contextlib import asynccontextmanager
import logging
import uuid

from fastapi import FastAPI, Request
from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.api.criteria import router as criteria_router
from app.api.auth import router as auth_router
from app.api.audit import router as audit_router
from app.api.users import router as users_router
from app.api.matching import router as matching_router
from app.api.prescreening import router as prescreening_router
from app.api.recruitment import router as recruitment_router
from app.api.recruitment_operations import router as recruitment_operations_router
from app.api.synthetic import router as synthetic_router
from app.api.trials import router as trials_router
from app.api.study_intelligence import router as study_intelligence_router
from app.db.base import Base
from app.core.config import get_settings
from app.db.database import engine
from app.models import (  # noqa: F401
    EligibilityCriterion,
    EligibilityExtraction,
    CriterionMatchingResult,
    MatchingRun,
    PatientMatchingResult,
    SyntheticCohort,
    SyntheticDiagnosis,
    SyntheticLaboratoryMeasurement,
    SyntheticMedication,
    SyntheticPatientProfile,
    Trial,
    DiversityAnalysis,
    DiversityCategoryResult,
    RecruitmentFeasibilityAnalysis,
    RecruitmentBarrierResult,
    SiteReadinessProfile,
    SiteReadinessAssessment,
    ProtocolComplexityAnalysis,
    ProtocolStressTestResult,
    StudyIntelligenceInsight,
    StudyIntelligenceAnalysisSnapshot,
    RecruitmentAction,
    RecruitmentActionHistory,
    RecruitmentBottleneckAnalysis,
    RecruitmentBottleneckResult,
    RecruitmentReviewHistory,
    RecruitmentReviewQueueItem,
    RecruitmentSnapshotComparison,
    RecruitmentWorkspaceSnapshot,
    AuthenticationAuditLog,
    OAuthLoginState,
    User,
    UserSession,
)


logger = logging.getLogger(__name__)


def initialize_database(bind: Engine) -> None:
    try:
        Base.metadata.create_all(bind=bind)
    except SQLAlchemyError as exc:
        logger.error(
            "Database initialization failed; the application cannot start "
            "(error type: %s). Check DATABASE_URL and database availability.",
            type(exc).__name__,
        )
        raise RuntimeError(
            "Database initialization failed. Check database availability and configuration."
        ) from None


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = app.state.settings
    settings.validate_authentication_for_startup()
    initialize_database(engine)
    yield


app = FastAPI(
    title="TrialBridge API",
    description="AI-assisted clinical trial discovery and study intelligence.",
    version="0.1.0",
    lifespan=lifespan,
)
app.state.settings = get_settings()


@app.middleware("http")
async def correlation_middleware(request: Request, call_next):
    correlation_id = request.headers.get("X-Correlation-ID", str(uuid.uuid4()))
    if len(correlation_id) > 64:
        correlation_id = str(uuid.uuid4())
    request.state.correlation_id = correlation_id
    response = await call_next(request)
    response.headers["X-Correlation-ID"] = correlation_id
    return response


app.include_router(auth_router)
app.include_router(users_router)
app.include_router(audit_router)
app.include_router(trials_router)
app.include_router(criteria_router)
app.include_router(synthetic_router)
app.include_router(matching_router)
app.include_router(prescreening_router)
app.include_router(recruitment_router)
app.include_router(study_intelligence_router)
app.include_router(recruitment_operations_router)


@app.get("/", include_in_schema=False)
async def root() -> dict[str, str]:
    return {
        "service": "TrialBridge",
        "module": "recruitment-operations",
    }
