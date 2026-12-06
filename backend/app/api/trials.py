from __future__ import annotations

import logging
import re
from datetime import date, datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.api.dependencies import require_application_access
from app.db.database import get_db
from app.models.trial import Trial as TrialRecord
from app.schemas.trial_schema import EligibilityResponse, Trial, TrialSearchResponse
from app.services.clinicaltrials_service import (
    ClinicalTrialsError,
    ClinicalTrialsService,
)


router = APIRouter(
    prefix="/api/trials",
    tags=["trials"],
    dependencies=[Depends(require_application_access)],
)
NCT_PATTERN = re.compile(r"^NCT\d{8}$")
logger = logging.getLogger(__name__)


def get_clinicaltrials_service(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ClinicalTrialsService:
    return ClinicalTrialsService(settings)


def _parsed_update_date(trial: Trial) -> date | None:
    if not trial.last_update or not trial.last_update.date:
        return None
    try:
        return date.fromisoformat(trial.last_update.date)
    except ValueError:
        return None


def upsert_trial(db: Session, trial: Trial) -> TrialRecord:
    record = db.query(TrialRecord).filter(TrialRecord.nct_id == trial.nct_id).one_or_none()
    is_new = record is None
    if record is None:
        record = TrialRecord(
            nct_id=trial.nct_id,
            study_phase=[],
            conditions=[],
            interventions=[],
            study_locations=[],
            original_raw_api_response={},
        )
        db.add(record)

    scalar_updates = {
        "brief_title": trial.brief_title,
        "official_title": trial.official_title,
        "brief_summary": trial.brief_summary,
        "study_type": trial.study_type,
        "recruitment_status": trial.recruitment_status,
        "original_eligibility_text": trial.eligibility_text,
        "cleaned_eligibility_text": trial.cleaned_eligibility_text,
        "last_update_date": _parsed_update_date(trial),
    }
    for field, value in scalar_updates.items():
        if value is not None or is_new:
            setattr(record, field, value)

    collection_updates = {
        "study_phase": trial.study_phase,
        "conditions": trial.conditions,
        "interventions": [item.model_dump(by_alias=True) for item in trial.interventions],
        "study_locations": [item.model_dump(by_alias=True) for item in trial.locations],
    }
    for field, value in collection_updates.items():
        if value or is_new:
            setattr(record, field, value)

    record.original_raw_api_response = trial.raw_api_response
    record.retrieval_timestamp = datetime.now(timezone.utc)
    db.commit()
    db.refresh(record)
    return record


def _validate_nct_id(nct_id: str) -> str:
    normalized = nct_id.upper()
    if not NCT_PATTERN.fullmatch(normalized):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "invalid_nct_id",
                "message": "NCT ID must have the form NCT followed by eight digits.",
            },
        )
    return normalized


def _service_exception(exc: ClinicalTrialsError) -> HTTPException:
    return HTTPException(
        status_code=exc.status_code,
        detail={"code": exc.error_code, "message": exc.message},
    )


def _database_exception() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail={
            "code": "database_unavailable",
            "message": "The TrialBridge database is unavailable.",
        },
    )


def _persist_trial(db: Session, trial: Trial) -> TrialRecord:
    try:
        return upsert_trial(db, trial)
    except SQLAlchemyError as exc:
        logger.error(
            "Database operation failed while storing trial %s (error type: %s).",
            trial.nct_id,
            type(exc).__name__,
        )
        db.rollback()
        raise _database_exception() from exc


@router.get("/search", response_model=TrialSearchResponse)
async def search_trials(
    condition: Annotated[
        str | None, Query(min_length=1, max_length=500)
    ] = None,
    intervention: Annotated[
        str | None, Query(min_length=1, max_length=500)
    ] = None,
    page_size: Annotated[int | None, Query(ge=1, le=1000)] = None,
    page_token: Annotated[str | None, Query(min_length=1, max_length=2000)] = None,
    exclude_unknown: bool | None = None,
    freshness_filter: bool = True,
    db: Session = Depends(get_db),
    service: ClinicalTrialsService = Depends(get_clinicaltrials_service),
) -> TrialSearchResponse:
    if not (condition and condition.strip()) and not (
        intervention and intervention.strip()
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "missing_search_term",
                "message": "Provide a condition or intervention.",
            },
        )
    try:
        result = await service.search_trials(
            condition=condition.strip() if condition else None,
            intervention=intervention.strip() if intervention else None,
            page_size=page_size,
            page_token=page_token,
            exclude_unknown=exclude_unknown,
            freshness_filter=freshness_filter,
        )
    except ClinicalTrialsError as exc:
        raise _service_exception(exc) from exc

    for trial in result.studies:
        _persist_trial(db, trial)
    return result


@router.get("/health")
async def integration_health(
    db: Session = Depends(get_db),
    service: ClinicalTrialsService = Depends(get_clinicaltrials_service),
) -> dict[str, str]:
    database_ok = True
    upstream_ok = True
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.error(
            "Database health check failed (error type: %s).",
            type(exc).__name__,
        )
        database_ok = False
    try:
        await service.health()
    except ClinicalTrialsError:
        upstream_ok = False
    overall = "ok" if database_ok and upstream_ok else "degraded"
    return {
        "status": overall,
        "clinicaltrials_api": "ok" if upstream_ok else "unavailable",
        "database": "ok" if database_ok else "unavailable",
    }


@router.get("/{nct_id}", response_model=Trial)
async def get_trial(
    nct_id: str,
    db: Session = Depends(get_db),
    service: ClinicalTrialsService = Depends(get_clinicaltrials_service),
) -> Trial:
    normalized_id = _validate_nct_id(nct_id)
    try:
        trial = await service.get_trial(normalized_id)
    except ClinicalTrialsError as exc:
        raise _service_exception(exc) from exc
    _persist_trial(db, trial)
    return trial


@router.get("/{nct_id}/eligibility", response_model=EligibilityResponse)
async def get_eligibility(
    nct_id: str,
    db: Session = Depends(get_db),
    service: ClinicalTrialsService = Depends(get_clinicaltrials_service),
) -> EligibilityResponse:
    normalized_id = _validate_nct_id(nct_id)
    try:
        trial = await service.get_trial(normalized_id)
    except ClinicalTrialsError as exc:
        raise _service_exception(exc) from exc
    _persist_trial(db, trial)
    return EligibilityResponse(
        nct_id=trial.nct_id,
        original_eligibility_text=trial.eligibility_text,
        cleaned_eligibility_text=trial.cleaned_eligibility_text,
        last_update=trial.last_update,
    )
