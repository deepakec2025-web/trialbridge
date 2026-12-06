from __future__ import annotations

from datetime import datetime
import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.trials import _database_exception, _validate_nct_id
from app.db.database import get_db
from app.api.dependencies import require_application_access
from app.models.matching import (
    CriterionMatchingResult,
    MatchingRun,
    PatientMatchingResult,
)
from app.schemas.matching_schema import (
    CriterionMatchingResponse,
    MatchingRunListItem,
    MatchingRunListResponse,
    MatchingRunRequest,
    MatchingRunResponse,
    PatientHistoryResponse,
    PatientMatchingResponse,
    StatusCounts,
    TrialMatchingSummaryResponse,
)
from app.services.matching_explanation_service import overall_reason
from app.services.matching_service import (
    MatchingRunNotFoundError,
    MatchingService,
    MatchingValidationError,
)


router = APIRouter(
    prefix="/api/matching",
    tags=["patient-matching"],
    dependencies=[Depends(require_application_access)],
)
logger = logging.getLogger(__name__)
OverallClassification = Literal[
    "POTENTIAL_MATCH",
    "NEEDS_REVIEW",
    "NOT_MATCHED",
]


def _matching_exception(exc: MatchingValidationError) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={"code": exc.code, "message": str(exc)},
    )


def _criterion_response(
    record: CriterionMatchingResult,
) -> CriterionMatchingResponse:
    return CriterionMatchingResponse(
        criterion_result_id=record.id,
        criterion_id=record.criterion_id,
        original_text=record.original_text,
        normalized_text=record.normalized_text,
        criterion_type=record.criterion_type,
        clinical_category=record.clinical_category,
        status=record.criterion_status,
        patient_value=record.patient_value,
        patient_unit=record.patient_unit,
        criterion_threshold=record.criterion_threshold,
        comparison_operator=record.comparison_operator,
        explanation=record.explanation,
        review_reason=record.review_reason,
        evaluation_method=record.evaluation_method,
        matching_engine_version=record.matching_engine_version,
        source_extraction_version=record.source_extraction_version,
        provenance=record.provenance,
        evaluated_at=record.evaluated_at,
    )


def _patient_response(record: PatientMatchingResult) -> PatientMatchingResponse:
    return PatientMatchingResponse(
        patient_result_id=record.id,
        patient_id=record.patient_id,
        overall_classification=record.overall_classification,
        overall_reason=overall_reason(
            record.overall_classification,
            met_count=record.met_count,
            not_met_count=record.not_met_count,
            unknown_count=record.unknown_count,
            needs_review_count=record.needs_review_count,
        ),
        counts=StatusCounts(
            met=record.met_count,
            not_met=record.not_met_count,
            unknown=record.unknown_count,
            needs_review=record.needs_review_count,
        ),
        evaluation_timestamp=record.evaluation_timestamp,
        criterion_results=[
            _criterion_response(item) for item in record.criterion_results
        ],
    )


def _overall_counts(run: MatchingRun) -> dict[str, int]:
    return MatchingService.overall_counts(run.patient_results)


def _run_response(run: MatchingRun) -> MatchingRunResponse:
    return MatchingRunResponse(
        matching_run_id=run.id,
        nct_id=run.nct_id,
        trial_id=run.trial_id,
        extraction_id=run.extraction_id,
        extraction_version=run.extraction_version,
        matching_engine_version=run.matching_engine_version,
        run_timestamp=run.run_timestamp,
        patient_count=run.patient_count,
        criteria_count=run.criteria_count,
        overall_counts=_overall_counts(run),
        patient_results=[_patient_response(item) for item in run.patient_results],
    )


def _run_list_item(run: MatchingRun) -> MatchingRunListItem:
    return MatchingRunListItem(
        matching_run_id=run.id,
        nct_id=run.nct_id,
        extraction_id=run.extraction_id,
        extraction_version=run.extraction_version,
        matching_engine_version=run.matching_engine_version,
        run_timestamp=run.run_timestamp,
        patient_count=run.patient_count,
        criteria_count=run.criteria_count,
        overall_counts=_overall_counts(run),
    )


@router.post(
    "/run",
    response_model=MatchingRunResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_matching(
    request: MatchingRunRequest,
    db: Session = Depends(get_db),
) -> MatchingRunResponse:
    service = MatchingService(db)
    try:
        return _run_response(
            service.run_matching(
                request.nct_id,
                request.extraction_version,
                request.patient_ids,
            )
        )
    except MatchingValidationError as exc:
        raise _matching_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get("/runs", response_model=MatchingRunListResponse)
def list_matching_runs(
    nct_id: Annotated[str | None, Query()] = None,
    patient_id: Annotated[str | None, Query()] = None,
    overall_classification: Annotated[OverallClassification | None, Query()] = None,
    start_date: Annotated[datetime | None, Query()] = None,
    end_date: Annotated[datetime | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db: Session = Depends(get_db),
) -> MatchingRunListResponse:
    normalized_id = _validate_nct_id(nct_id) if nct_id else None
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "invalid_date_range",
                "message": "start_date must not be after end_date.",
            },
        )
    try:
        runs, total = MatchingService(db).list_runs(
            nct_id=normalized_id,
            patient_id=patient_id,
            classification=overall_classification,
            start=start_date,
            end=end_date,
            page=page,
            page_size=page_size,
        )
    except SQLAlchemyError as exc:
        raise _database_exception() from exc
    return MatchingRunListResponse(
        items=[_run_list_item(item) for item in runs],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/runs/{run_id}", response_model=MatchingRunResponse)
def get_matching_run(
    run_id: int,
    db: Session = Depends(get_db),
) -> MatchingRunResponse:
    try:
        return _run_response(MatchingService(db).get_run(run_id))
    except MatchingRunNotFoundError as exc:
        raise _matching_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get(
    "/runs/{run_id}/patients/{patient_id}",
    response_model=PatientMatchingResponse,
)
def get_patient_matching_result(
    run_id: int,
    patient_id: str,
    db: Session = Depends(get_db),
) -> PatientMatchingResponse:
    try:
        _, patient_result = MatchingService(db).get_patient_result(
            run_id, patient_id
        )
        return _patient_response(patient_result)
    except MatchingValidationError as exc:
        raise _matching_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get(
    "/patients/{patient_id}/history",
    response_model=PatientHistoryResponse,
)
def get_patient_matching_history(
    patient_id: str,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db: Session = Depends(get_db),
) -> PatientHistoryResponse:
    try:
        runs, total = MatchingService(db).patient_history(
            patient_id, page=page, page_size=page_size
        )
    except MatchingValidationError as exc:
        raise _matching_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc
    return PatientHistoryResponse(
        patient_id=patient_id,
        items=[_run_list_item(item) for item in runs],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get(
    "/trials/{nct_id}/summary",
    response_model=TrialMatchingSummaryResponse,
)
def get_trial_matching_summary(
    nct_id: str,
    db: Session = Depends(get_db),
) -> TrialMatchingSummaryResponse:
    normalized_id = _validate_nct_id(nct_id)
    try:
        summary = MatchingService(db).trial_summary(normalized_id)
        return TrialMatchingSummaryResponse.model_validate(summary)
    except MatchingValidationError as exc:
        raise _matching_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc
