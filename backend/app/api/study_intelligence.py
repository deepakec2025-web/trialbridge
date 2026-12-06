from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.trials import _database_exception, _validate_nct_id
from app.db.database import get_db
from app.api.dependencies import require_application_access
from app.models.study_intelligence import (
    DiversityAnalysis,
    ProtocolComplexityAnalysis,
    RecruitmentFeasibilityAnalysis,
)
from app.schemas.study_intelligence_schema import (
    DiversityAnalyzeRequest,
    FeasibilityAnalyzeRequest,
    HealthOutput,
    InsightGenerateRequest,
    ProtocolAnalyzeRequest,
    SiteProfileCreate,
    SiteProfileUpdate,
    StudyIntelligenceDashboard,
    StudyIntelligenceItems,
    StudyIntelligenceList,
    StudyIntelligenceRecord,
)
from app.services.study_intelligence_service import (
    ANALYSIS_RULES_VERSION,
    AnalysisNotFoundError,
    StudyIntelligenceService,
    StudyIntelligenceValidationError,
)


router = APIRouter(
    prefix="/api/study-intelligence",
    tags=["study-intelligence"],
    dependencies=[Depends(require_application_access)],
)


def _exception(exc: StudyIntelligenceValidationError) -> HTTPException:
    if exc.code.endswith("not_found"):
        code = status.HTTP_404_NOT_FOUND
    elif exc.code == "non_synthetic_data":
        code = status.HTTP_422_UNPROCESSABLE_ENTITY
    else:
        code = status.HTTP_422_UNPROCESSABLE_ENTITY
    return HTTPException(
        status_code=code,
        detail={"code": exc.code, "message": str(exc)},
    )


def _record(value: Any) -> dict[str, Any]:
    data = {
        column.name: getattr(value, column.name)
        for column in value.__table__.columns
    }
    if hasattr(value, "results"):
        data["results"] = [_record(item) for item in value.results]
    if hasattr(value, "barriers"):
        data["barriers"] = [_record(item) for item in value.barriers]
    if hasattr(value, "stress_results"):
        data["stress_test_results"] = [
            _record(item) for item in value.stress_results
        ]
    return data


def _analysis_output(value: Any) -> StudyIntelligenceRecord:
    return StudyIntelligenceRecord(record=_record(value))


def _list_analyses(
    model: type[Any],
    *,
    nct_id: str | None,
    cohort_id: str | None,
    extraction_version: int | None,
    matching_run_id: int | None,
    start: datetime | None,
    end: datetime | None,
    page: int,
    page_size: int,
    db: Session,
) -> StudyIntelligenceList:
    service = StudyIntelligenceService(db)
    items, total = service.list_analyses(
        model,
        nct_id=nct_id,
        cohort_id=cohort_id,
        extraction_version=extraction_version,
        matching_run_id=matching_run_id,
        start=start,
        end=end,
        page=page,
        page_size=page_size,
    )
    return StudyIntelligenceList(
        items=[_record(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.post(
    "/diversity/analyze",
    response_model=StudyIntelligenceRecord,
    status_code=status.HTTP_201_CREATED,
)
def analyze_diversity(
    request: DiversityAnalyzeRequest,
    db: Session = Depends(get_db),
) -> StudyIntelligenceRecord:
    try:
        result = StudyIntelligenceService(db).analyze_diversity(
            nct_id=request.nct_id,
            cohort_id=request.cohort_id,
            matching_run_id=request.matching_run_id,
            dimensions=request.dimensions,
            age_bands=request.age_bands,
        )
        return _analysis_output(result)
    except StudyIntelligenceValidationError as exc:
        raise _exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get("/diversity/analyses", response_model=StudyIntelligenceList)
def list_diversity(
    nct_id: Annotated[str | None, Query()] = None,
    cohort_id: Annotated[str | None, Query()] = None,
    extraction_version: Annotated[int | None, Query(ge=1)] = None,
    matching_run_id: Annotated[int | None, Query(gt=0)] = None,
    start: Annotated[datetime | None, Query()] = None,
    end: Annotated[datetime | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db: Session = Depends(get_db),
) -> StudyIntelligenceList:
    return _list_analyses(
        DiversityAnalysis,
        nct_id=_validate_nct_id(nct_id) if nct_id else None,
        cohort_id=cohort_id,
        extraction_version=extraction_version,
        matching_run_id=matching_run_id,
        start=start,
        end=end,
        page=page,
        page_size=page_size,
        db=db,
    )


@router.get("/diversity/analyses/{analysis_id}", response_model=StudyIntelligenceRecord)
def get_diversity(
    analysis_id: int,
    db: Session = Depends(get_db),
) -> StudyIntelligenceRecord:
    try:
        return _analysis_output(
            StudyIntelligenceService(db).get_analysis(DiversityAnalysis, analysis_id)
        )
    except StudyIntelligenceValidationError as exc:
        raise _exception(exc) from exc


@router.get(
    "/diversity/analyses/{analysis_id}/results",
    response_model=StudyIntelligenceItems,
)
def diversity_results(
    analysis_id: int,
    db: Session = Depends(get_db),
) -> StudyIntelligenceItems:
    try:
        analysis = StudyIntelligenceService(db).get_analysis(
            DiversityAnalysis, analysis_id
        )
        return StudyIntelligenceItems(items=[_record(item) for item in analysis.results])
    except StudyIntelligenceValidationError as exc:
        raise _exception(exc) from exc


@router.post(
    "/feasibility/analyze",
    response_model=StudyIntelligenceRecord,
    status_code=status.HTTP_201_CREATED,
)
def analyze_feasibility(
    request: FeasibilityAnalyzeRequest,
    db: Session = Depends(get_db),
) -> StudyIntelligenceRecord:
    try:
        result = StudyIntelligenceService(db).analyze_feasibility(
            nct_id=request.nct_id,
            cohort_id=request.cohort_id,
            matching_run_id=request.matching_run_id,
        )
        return _analysis_output(result)
    except StudyIntelligenceValidationError as exc:
        raise _exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get("/feasibility/analyses", response_model=StudyIntelligenceList)
def list_feasibility(
    nct_id: Annotated[str | None, Query()] = None,
    cohort_id: Annotated[str | None, Query()] = None,
    extraction_version: Annotated[int | None, Query(ge=1)] = None,
    matching_run_id: Annotated[int | None, Query(gt=0)] = None,
    start: Annotated[datetime | None, Query()] = None,
    end: Annotated[datetime | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db: Session = Depends(get_db),
) -> StudyIntelligenceList:
    return _list_analyses(
        RecruitmentFeasibilityAnalysis,
        nct_id=_validate_nct_id(nct_id) if nct_id else None,
        cohort_id=cohort_id,
        extraction_version=extraction_version,
        matching_run_id=matching_run_id,
        start=start,
        end=end,
        page=page,
        page_size=page_size,
        db=db,
    )


@router.get(
    "/feasibility/analyses/{analysis_id}",
    response_model=StudyIntelligenceRecord,
)
def get_feasibility(
    analysis_id: int,
    db: Session = Depends(get_db),
) -> StudyIntelligenceRecord:
    try:
        return _analysis_output(
            StudyIntelligenceService(db).get_analysis(
                RecruitmentFeasibilityAnalysis, analysis_id
            )
        )
    except StudyIntelligenceValidationError as exc:
        raise _exception(exc) from exc


@router.get(
    "/feasibility/analyses/{analysis_id}/barriers",
    response_model=StudyIntelligenceItems,
)
def feasibility_barriers(
    analysis_id: int,
    db: Session = Depends(get_db),
) -> StudyIntelligenceItems:
    try:
        analysis = StudyIntelligenceService(db).get_analysis(
            RecruitmentFeasibilityAnalysis, analysis_id
        )
        return StudyIntelligenceItems(items=[_record(item) for item in analysis.barriers])
    except StudyIntelligenceValidationError as exc:
        raise _exception(exc) from exc


@router.post(
    "/sites/profiles",
    response_model=StudyIntelligenceRecord,
    status_code=status.HTTP_201_CREATED,
)
def create_site_profile(
    request: SiteProfileCreate,
    db: Session = Depends(get_db),
) -> StudyIntelligenceRecord:
    try:
        profile = StudyIntelligenceService(db).create_site_profile(
            **request.model_dump(mode="python", exclude={"capabilities"}),
            capabilities=request.capabilities.model_dump(),
        )
        return _analysis_output(profile)
    except StudyIntelligenceValidationError as exc:
        raise _exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get("/sites/profiles", response_model=StudyIntelligenceList)
def list_site_profiles(
    nct_id: Annotated[str | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db: Session = Depends(get_db),
) -> StudyIntelligenceList:
    items, total = StudyIntelligenceService(db).list_site_profiles(
        nct_id=_validate_nct_id(nct_id) if nct_id else None,
        page=page,
        page_size=page_size,
    )
    return StudyIntelligenceList(
        items=[_record(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/sites/profiles/{site_profile_id}", response_model=StudyIntelligenceRecord)
def get_site_profile(
    site_profile_id: int,
    db: Session = Depends(get_db),
) -> StudyIntelligenceRecord:
    try:
        return _analysis_output(
            StudyIntelligenceService(db).get_site_profile(site_profile_id)
        )
    except StudyIntelligenceValidationError as exc:
        raise _exception(exc) from exc


@router.patch("/sites/profiles/{site_profile_id}", response_model=StudyIntelligenceRecord)
def update_site_profile(
    site_profile_id: int,
    request: SiteProfileUpdate,
    db: Session = Depends(get_db),
) -> StudyIntelligenceRecord:
    changes = request.model_dump(exclude_unset=True, mode="python")
    if "capabilities" in changes:
        changes["capabilities"] = request.capabilities.model_dump()
    try:
        profile = StudyIntelligenceService(db).update_site_profile(
            site_profile_id, changes
        )
        return _analysis_output(profile)
    except StudyIntelligenceValidationError as exc:
        raise _exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.post(
    "/sites/profiles/{site_profile_id}/assess",
    response_model=StudyIntelligenceRecord,
    status_code=status.HTTP_201_CREATED,
)
def assess_site(
    site_profile_id: int,
    db: Session = Depends(get_db),
) -> StudyIntelligenceRecord:
    try:
        return _analysis_output(
            StudyIntelligenceService(db).assess_site(site_profile_id)
        )
    except StudyIntelligenceValidationError as exc:
        raise _exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get("/sites/assessments/{assessment_id}", response_model=StudyIntelligenceRecord)
def get_site_assessment(
    assessment_id: int,
    db: Session = Depends(get_db),
) -> StudyIntelligenceRecord:
    try:
        return _analysis_output(
            StudyIntelligenceService(db).get_site_assessment(assessment_id)
        )
    except StudyIntelligenceValidationError as exc:
        raise _exception(exc) from exc


@router.get("/sites/trials/{nct_id}/compare", response_model=StudyIntelligenceItems)
def compare_sites(
    nct_id: str,
    db: Session = Depends(get_db),
) -> StudyIntelligenceItems:
    try:
        return StudyIntelligenceItems(
            items=StudyIntelligenceService(db).compare_sites(_validate_nct_id(nct_id))
        )
    except StudyIntelligenceValidationError as exc:
        raise _exception(exc) from exc


@router.post(
    "/protocol/analyze",
    response_model=StudyIntelligenceRecord,
    status_code=status.HTTP_201_CREATED,
)
def analyze_protocol(
    request: ProtocolAnalyzeRequest,
    db: Session = Depends(get_db),
) -> StudyIntelligenceRecord:
    try:
        return _analysis_output(
            StudyIntelligenceService(db).analyze_protocol(**request.model_dump())
        )
    except StudyIntelligenceValidationError as exc:
        raise _exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get("/protocol/analyses", response_model=StudyIntelligenceList)
def list_protocol(
    nct_id: Annotated[str | None, Query()] = None,
    extraction_version: Annotated[int | None, Query(ge=1)] = None,
    matching_run_id: Annotated[int | None, Query(gt=0)] = None,
    start: Annotated[datetime | None, Query()] = None,
    end: Annotated[datetime | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db: Session = Depends(get_db),
) -> StudyIntelligenceList:
    return _list_analyses(
        ProtocolComplexityAnalysis,
        nct_id=_validate_nct_id(nct_id) if nct_id else None,
        cohort_id=None,
        extraction_version=extraction_version,
        matching_run_id=matching_run_id,
        start=start,
        end=end,
        page=page,
        page_size=page_size,
        db=db,
    )


@router.get("/protocol/analyses/{analysis_id}", response_model=StudyIntelligenceRecord)
def get_protocol(
    analysis_id: int,
    db: Session = Depends(get_db),
) -> StudyIntelligenceRecord:
    try:
        return _analysis_output(
            StudyIntelligenceService(db).get_analysis(
                ProtocolComplexityAnalysis, analysis_id
            )
        )
    except StudyIntelligenceValidationError as exc:
        raise _exception(exc) from exc


@router.get(
    "/protocol/analyses/{analysis_id}/stress-test",
    response_model=StudyIntelligenceItems,
)
def protocol_stress_test(
    analysis_id: int,
    db: Session = Depends(get_db),
) -> StudyIntelligenceItems:
    try:
        analysis = StudyIntelligenceService(db).get_analysis(
            ProtocolComplexityAnalysis, analysis_id
        )
        return StudyIntelligenceItems(
            items=[_record(item) for item in analysis.stress_results]
        )
    except StudyIntelligenceValidationError as exc:
        raise _exception(exc) from exc


@router.post(
    "/trials/{nct_id}/generate-insights",
    response_model=StudyIntelligenceItems,
    status_code=status.HTTP_201_CREATED,
)
def generate_insights(
    nct_id: str,
    request: InsightGenerateRequest = InsightGenerateRequest(),
    db: Session = Depends(get_db),
) -> StudyIntelligenceItems:
    try:
        records = StudyIntelligenceService(db).generate_insights(
            nct_id=_validate_nct_id(nct_id),
            **request.model_dump(),
        )
        return StudyIntelligenceItems(items=[_record(item) for item in records])
    except StudyIntelligenceValidationError as exc:
        raise _exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get("/trials/{nct_id}/insights", response_model=StudyIntelligenceList)
def list_insights(
    nct_id: str,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db: Session = Depends(get_db),
) -> StudyIntelligenceList:
    normalized = _validate_nct_id(nct_id)
    items, total = StudyIntelligenceService(db).list_insights(
        normalized, page, page_size
    )
    return StudyIntelligenceList(
        items=[_record(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/insights/{insight_id}", response_model=StudyIntelligenceRecord)
def get_insight(
    insight_id: int,
    db: Session = Depends(get_db),
) -> StudyIntelligenceRecord:
    try:
        from app.models.study_intelligence import StudyIntelligenceInsight

        return _analysis_output(
            StudyIntelligenceService(db).get_analysis(
                StudyIntelligenceInsight, insight_id
            )
        )
    except StudyIntelligenceValidationError as exc:
        raise _exception(exc) from exc


@router.get("/dashboard/{nct_id}", response_model=StudyIntelligenceDashboard)
def dashboard(
    nct_id: str,
    db: Session = Depends(get_db),
) -> StudyIntelligenceDashboard:
    try:
        return StudyIntelligenceDashboard.model_validate(
            StudyIntelligenceService(db).dashboard(_validate_nct_id(nct_id))
        )
    except StudyIntelligenceValidationError as exc:
        raise _exception(exc) from exc


@router.get("/health", response_model=HealthOutput)
def health() -> HealthOutput:
    return HealthOutput(analysis_rules_version=ANALYSIS_RULES_VERSION)
