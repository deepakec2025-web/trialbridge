from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.api.trials import (
    _database_exception,
    _persist_trial,
    _service_exception,
    _validate_nct_id,
    get_clinicaltrials_service,
)
from app.db.database import get_db
from app.api.dependencies import require_application_access
from app.models.criteria import EligibilityCriterion, EligibilityExtraction
from app.models.trial import Trial as TrialRecord
from app.schemas.criteria_schema import (
    CriteriaExtractionRequest,
    CriteriaExtractionResponse,
    CriterionResponse,
    CriterionReviewUpdate,
    ExtractionHistoryItem,
    ExtractionHistoryResponse,
    ExtractionSummary,
)
from app.services.clinicaltrials_service import (
    ClinicalTrialsError,
    ClinicalTrialsService,
)
from app.services.eligibility_extraction_service import (
    DeterministicEligibilityExtractionProvider,
    EligibilityExtractionProvider,
)


router = APIRouter(
    tags=["eligibility-criteria"],
    dependencies=[Depends(require_application_access)],
)
logger = logging.getLogger(__name__)


def get_eligibility_extraction_provider() -> EligibilityExtractionProvider:
    return DeterministicEligibilityExtractionProvider()


def _criterion_response(record: EligibilityCriterion) -> CriterionResponse:
    return CriterionResponse(
        criterion_id=record.id,
        nct_id=record.nct_id,
        extraction_id=record.extraction_id,
        extraction_version=record.extraction_version,
        criterion_type=record.criterion_type,
        category=record.category,
        original_text=record.original_text,
        normalized_text=record.normalized_text,
        extracted_value=record.extracted_value,
        operator=record.operator,
        unit=record.unit,
        lower_bound=record.lower_bound,
        upper_bound=record.upper_bound,
        clinical_concept=record.clinical_concept,
        logical_relationship=record.logical_relationship,
        confidence=record.confidence,
        review_status=record.review_status,
        review_reason=record.review_reason,
        reviewer_note=record.reviewer_note,
        extraction_method=record.extraction_method,
        created_at=record.created_at,
    )


def _extraction_response(
    extraction: EligibilityExtraction,
) -> CriteriaExtractionResponse:
    criteria = [_criterion_response(item) for item in extraction.criteria]
    return CriteriaExtractionResponse(
        nct_id=extraction.nct_id,
        extraction_id=extraction.id,
        extraction_version=extraction.extraction_version,
        extraction_method=extraction.extraction_method,
        extraction_status=extraction.extraction_status,
        extraction_timestamp=extraction.extraction_timestamp,
        summary=ExtractionSummary(
            total_criteria=len(criteria),
            inclusion_count=extraction.inclusion_count,
            exclusion_count=extraction.exclusion_count,
            needs_review_count=extraction.needs_review_count,
        ),
        inclusion_criteria=[
            item for item in criteria if item.criterion_type == "INCLUSION"
        ],
        exclusion_criteria=[
            item for item in criteria if item.criterion_type == "EXCLUSION"
        ],
        unknown_criteria=[
            item for item in criteria if item.criterion_type == "UNKNOWN"
        ],
        original_eligibility_text=extraction.original_eligibility_text,
    )


def _not_found(code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={"code": code, "message": message},
    )


def _get_extraction(db: Session, extraction_id: int) -> EligibilityExtraction:
    return (
        db.query(EligibilityExtraction)
        .options(selectinload(EligibilityExtraction.criteria))
        .filter(EligibilityExtraction.id == extraction_id)
        .one_or_none()
    )


@router.post(
    "/api/trials/{nct_id}/extract-criteria",
    response_model=CriteriaExtractionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def extract_trial_criteria(
    nct_id: str,
    request: Annotated[CriteriaExtractionRequest | None, Body()] = None,
    db: Session = Depends(get_db),
    service: ClinicalTrialsService = Depends(get_clinicaltrials_service),
    extraction_provider: EligibilityExtractionProvider = Depends(
        get_eligibility_extraction_provider
    ),
) -> CriteriaExtractionResponse:
    del request
    normalized_id = _validate_nct_id(nct_id)
    try:
        trial = await service.get_trial(normalized_id)
    except ClinicalTrialsError as exc:
        raise _service_exception(exc) from exc

    trial_record = _persist_trial(db, trial)
    original_text = trial.eligibility_text
    if original_text is None or not original_text.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "missing_eligibility_text",
                "message": "The trial does not contain eligibility text to extract.",
            },
        )

    try:
        parsed = extraction_provider.extract(original_text)
        if not parsed:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "no_criteria_found",
                    "message": "No extractable criteria were found in the eligibility text.",
                },
            )
        current_version = (
            db.query(func.max(EligibilityExtraction.extraction_version))
            .filter(EligibilityExtraction.trial_id == trial_record.id)
            .scalar()
            or 0
        )
        extraction = EligibilityExtraction(
            trial_id=trial_record.id,
            nct_id=trial_record.nct_id,
            original_eligibility_text=original_text,
            extraction_version=current_version + 1,
            extraction_method=extraction_provider.extraction_method,
            inclusion_count=sum(
                item.criterion_type == "INCLUSION" for item in parsed
            ),
            exclusion_count=sum(
                item.criterion_type == "EXCLUSION" for item in parsed
            ),
            needs_review_count=sum(
                item.review_status == "NEEDS_REVIEW" for item in parsed
            ),
            extraction_status="COMPLETED",
        )
        db.add(extraction)
        db.flush()
        extraction.criteria = [
            EligibilityCriterion(
                nct_id=trial_record.nct_id,
                sequence=sequence,
                criterion_type=item.criterion_type,
                category=item.category,
                original_text=item.original_text,
                normalized_text=item.normalized_text,
                extracted_value=item.extracted_value,
                operator=item.operator,
                unit=item.unit,
                lower_bound=item.lower_bound,
                upper_bound=item.upper_bound,
                clinical_concept=item.clinical_concept,
                logical_relationship=item.logical_relationship,
                confidence=item.confidence,
                review_status=item.review_status,
                review_reason=item.review_reason,
                extraction_method=item.extraction_method,
                extraction_version=extraction.extraction_version,
            )
            for sequence, item in enumerate(parsed, start=1)
        ]
        db.commit()
        db.refresh(extraction)
        return _extraction_response(extraction)
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        logger.error(
            "Database operation failed while storing extraction for %s (error type: %s).",
            normalized_id,
            type(exc).__name__,
        )
        db.rollback()
        raise _database_exception() from exc


@router.get(
    "/api/trials/{nct_id}/criteria",
    response_model=CriteriaExtractionResponse,
)
def get_trial_criteria(
    nct_id: str,
    extraction_version: Annotated[int | None, Query(ge=1)] = None,
    db: Session = Depends(get_db),
) -> CriteriaExtractionResponse:
    normalized_id = _validate_nct_id(nct_id)
    try:
        query = (
            db.query(EligibilityExtraction)
            .options(selectinload(EligibilityExtraction.criteria))
            .filter(EligibilityExtraction.nct_id == normalized_id)
        )
        if extraction_version is not None:
            extraction = query.filter(
                EligibilityExtraction.extraction_version == extraction_version
            ).one_or_none()
        else:
            extraction = query.order_by(
                EligibilityExtraction.extraction_version.desc()
            ).first()
    except SQLAlchemyError as exc:
        logger.error(
            "Database operation failed while retrieving criteria for %s (error type: %s).",
            normalized_id,
            type(exc).__name__,
        )
        raise _database_exception() from exc
    if extraction is None:
        raise _not_found(
            "extraction_not_found",
            "No requested eligibility extraction exists for this trial.",
        )
    return _extraction_response(extraction)


@router.get(
    "/api/trials/{nct_id}/criteria/history",
    response_model=ExtractionHistoryResponse,
)
def get_trial_criteria_history(
    nct_id: str,
    db: Session = Depends(get_db),
) -> ExtractionHistoryResponse:
    normalized_id = _validate_nct_id(nct_id)
    try:
        trial_exists = (
            db.query(TrialRecord.id)
            .filter(TrialRecord.nct_id == normalized_id)
            .first()
            is not None
        )
        extractions = (
            db.query(EligibilityExtraction)
            .options(selectinload(EligibilityExtraction.criteria))
            .filter(EligibilityExtraction.nct_id == normalized_id)
            .order_by(EligibilityExtraction.extraction_version.desc())
            .all()
        )
    except SQLAlchemyError as exc:
        logger.error(
            "Database operation failed while retrieving extraction history for %s (error type: %s).",
            normalized_id,
            type(exc).__name__,
        )
        raise _database_exception() from exc
    if not trial_exists:
        raise _not_found("trial_not_found", "The requested trial was not found.")
    return ExtractionHistoryResponse(
        nct_id=normalized_id,
        extractions=[
            ExtractionHistoryItem(
                extraction_id=item.id,
                extraction_version=item.extraction_version,
                extraction_method=item.extraction_method,
                extraction_status=item.extraction_status,
                extraction_timestamp=item.extraction_timestamp,
                inclusion_count=item.inclusion_count,
                exclusion_count=item.exclusion_count,
                needs_review_count=item.needs_review_count,
                total_criteria=len(item.criteria),
            )
            for item in extractions
        ],
    )


@router.get(
    "/api/extractions/{extraction_id}",
    response_model=CriteriaExtractionResponse,
)
def get_extraction(
    extraction_id: int,
    db: Session = Depends(get_db),
) -> CriteriaExtractionResponse:
    try:
        extraction = _get_extraction(db, extraction_id)
    except SQLAlchemyError as exc:
        logger.error(
            "Database operation failed while retrieving extraction %s (error type: %s).",
            extraction_id,
            type(exc).__name__,
        )
        raise _database_exception() from exc
    if extraction is None:
        raise _not_found("extraction_not_found", "The requested extraction was not found.")
    return _extraction_response(extraction)


@router.patch(
    "/api/criteria/{criterion_id}/review",
    response_model=CriterionResponse,
)
def update_criterion_review(
    criterion_id: int,
    update: CriterionReviewUpdate,
    db: Session = Depends(get_db),
) -> CriterionResponse:
    try:
        criterion = (
            db.query(EligibilityCriterion)
            .filter(EligibilityCriterion.id == criterion_id)
            .one_or_none()
        )
        if criterion is None:
            raise _not_found("criterion_not_found", "The requested criterion was not found.")
        previous_status = criterion.review_status
        criterion.review_status = update.review_status
        criterion.reviewer_note = update.reviewer_note
        if previous_status == "NEEDS_REVIEW" and update.review_status != "NEEDS_REVIEW":
            criterion.extraction.needs_review_count -= 1
        elif previous_status != "NEEDS_REVIEW" and update.review_status == "NEEDS_REVIEW":
            criterion.extraction.needs_review_count += 1
        db.commit()
        db.refresh(criterion)
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        logger.error(
            "Database operation failed while reviewing criterion %s (error type: %s).",
            criterion_id,
            type(exc).__name__,
        )
        db.rollback()
        raise _database_exception() from exc
    return _criterion_response(criterion)
