from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.trials import _database_exception, _validate_nct_id
from app.db.database import get_db
from app.api.dependencies import require_application_access
from app.models.recruitment import (
    RecruitmentStatusHistory,
    RecruitmentTrackingRecord,
    ResearchReviewerNote,
)
from app.schemas.prescreening_schema import AssessmentStatus
from app.schemas.recruitment_schema import (
    RecruitmentDashboardOutput,
    RecruitmentHistoryListOutput,
    RecruitmentHistoryOutput,
    RecruitmentListOutput,
    RecruitmentRecordCreate,
    RecruitmentRecordOutput,
    RecruitmentStatusUpdate,
    ReviewerNoteCreate,
    ReviewerNoteListOutput,
    ReviewerNoteOutput,
    WorkflowStatus,
)
from app.services.recruitment_dashboard_service import (
    DashboardFilterError,
    RecruitmentDashboardService,
)
from app.services.recruitment_tracking_service import (
    RecruitmentTrackingService,
    RecruitmentValidationError,
)


router = APIRouter(
    prefix="/api/recruitment",
    tags=["simulated-recruitment"],
    dependencies=[Depends(require_application_access)],
)


def _recruitment_exception(exc: ValueError) -> HTTPException:
    if exc.code.endswith("not_found"):
        status_code = status.HTTP_404_NOT_FOUND
    elif exc.code == "recruitment_record_already_exists":
        status_code = status.HTTP_409_CONFLICT
    else:
        status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    return HTTPException(
        status_code=status_code,
        detail={"code": exc.code, "message": str(exc)},
    )


def _record_output(record: RecruitmentTrackingRecord) -> RecruitmentRecordOutput:
    return RecruitmentRecordOutput(
        recruitment_record_id=record.id,
        trial_id=record.trial_id,
        nct_id=record.nct_id,
        synthetic_patient_id=record.synthetic_patient_id,
        cohort_id=record.cohort_id,
        matching_run_id=record.matching_run_id,
        questionnaire_id=record.questionnaire_id,
        assessment_id=record.assessment_id,
        current_status=record.current_status,
        previous_status=record.previous_status,
        status_changed_at=record.status_changed_at,
        reviewer_note=record.reviewer_note,
        consent_readiness=record.consent_readiness,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _history_output(item: RecruitmentStatusHistory) -> RecruitmentHistoryOutput:
    return RecruitmentHistoryOutput(
        history_id=item.id,
        previous_status=item.previous_status,
        new_status=item.new_status,
        reviewer_note=item.reviewer_note,
        actor=item.actor,
        transition_reason=item.transition_reason,
        changed_at=item.changed_at,
    )


def _note_output(note: ResearchReviewerNote) -> ReviewerNoteOutput:
    return ReviewerNoteOutput(
        note_id=note.id,
        resource_type=note.resource_type,
        resource_id=note.resource_id,
        note_version=note.note_version,
        note_text=note.note_text,
        actor=note.actor,
        created_at=note.created_at,
    )


@router.post(
    "/records",
    response_model=RecruitmentRecordOutput,
    status_code=status.HTTP_201_CREATED,
)
def create_record(
    request: RecruitmentRecordCreate,
    db: Session = Depends(get_db),
) -> RecruitmentRecordOutput:
    try:
        return _record_output(
            RecruitmentTrackingService(db).create(
                request.questionnaire_id,
                request.assessment_id,
                request.reviewer_note,
            )
        )
    except RecruitmentValidationError as exc:
        raise _recruitment_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get("/records", response_model=RecruitmentListOutput)
def list_records(
    nct_id: Annotated[str | None, Query()] = None,
    workflow_status: Annotated[WorkflowStatus | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db: Session = Depends(get_db),
) -> RecruitmentListOutput:
    normalized = _validate_nct_id(nct_id) if nct_id else None
    try:
        records, total = RecruitmentTrackingService(db).list(
            nct_id=normalized,
            workflow_status=workflow_status,
            page=page,
            page_size=page_size,
        )
    except SQLAlchemyError as exc:
        raise _database_exception() from exc
    return RecruitmentListOutput(
        items=[_record_output(item) for item in records],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/records/{record_id}", response_model=RecruitmentRecordOutput)
def get_record(
    record_id: int,
    db: Session = Depends(get_db),
) -> RecruitmentRecordOutput:
    try:
        return _record_output(RecruitmentTrackingService(db).get(record_id))
    except RecruitmentValidationError as exc:
        raise _recruitment_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.patch(
    "/records/{record_id}/status",
    response_model=RecruitmentRecordOutput,
)
def update_status(
    record_id: int,
    request: RecruitmentStatusUpdate,
    db: Session = Depends(get_db),
) -> RecruitmentRecordOutput:
    try:
        return _record_output(
            RecruitmentTrackingService(db).transition(
                record_id,
                request.status,
                request.reviewer_note,
                request.transition_reason,
            )
        )
    except RecruitmentValidationError as exc:
        raise _recruitment_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get(
    "/records/{record_id}/history",
    response_model=RecruitmentHistoryListOutput,
)
def recruitment_history(
    record_id: int,
    db: Session = Depends(get_db),
) -> RecruitmentHistoryListOutput:
    try:
        record = RecruitmentTrackingService(db).get(record_id)
    except RecruitmentValidationError as exc:
        raise _recruitment_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc
    return RecruitmentHistoryListOutput(
        recruitment_record_id=record.id,
        items=[_history_output(item) for item in record.history],
    )


@router.post(
    "/records/{record_id}/notes",
    response_model=ReviewerNoteOutput,
    status_code=status.HTTP_201_CREATED,
)
def add_recruitment_note(
    record_id: int,
    request: ReviewerNoteCreate,
    db: Session = Depends(get_db),
) -> ReviewerNoteOutput:
    try:
        return _note_output(
            RecruitmentTrackingService(db).add_note(record_id, request.note_text)
        )
    except RecruitmentValidationError as exc:
        raise _recruitment_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get(
    "/records/{record_id}/notes",
    response_model=ReviewerNoteListOutput,
)
def list_recruitment_notes(
    record_id: int,
    db: Session = Depends(get_db),
) -> ReviewerNoteListOutput:
    try:
        notes = RecruitmentTrackingService(db).notes(record_id)
    except RecruitmentValidationError as exc:
        raise _recruitment_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc
    return ReviewerNoteListOutput(
        recruitment_record_id=record_id,
        items=[_note_output(item) for item in notes],
    )


def _dashboard(
    *,
    nct_id: str | None,
    workflow_status: WorkflowStatus | None,
    assessment_status: AssessmentStatus | None,
    cohort_id: str | None,
    start_date: datetime | None,
    end_date: datetime | None,
    db: Session,
) -> RecruitmentDashboardOutput:
    try:
        result = RecruitmentDashboardService(db).summary(
            nct_id=nct_id,
            workflow_status=workflow_status,
            assessment_status=assessment_status,
            cohort_id=cohort_id,
            start_date=start_date,
            end_date=end_date,
        )
        return RecruitmentDashboardOutput.model_validate(result)
    except DashboardFilterError as exc:
        raise _recruitment_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get("/dashboard", response_model=RecruitmentDashboardOutput)
def dashboard(
    nct_id: Annotated[str | None, Query()] = None,
    workflow_status: Annotated[WorkflowStatus | None, Query()] = None,
    assessment_status: Annotated[AssessmentStatus | None, Query()] = None,
    cohort_id: Annotated[str | None, Query()] = None,
    start_date: Annotated[datetime | None, Query()] = None,
    end_date: Annotated[datetime | None, Query()] = None,
    db: Session = Depends(get_db),
) -> RecruitmentDashboardOutput:
    normalized = _validate_nct_id(nct_id) if nct_id else None
    return _dashboard(
        nct_id=normalized,
        workflow_status=workflow_status,
        assessment_status=assessment_status,
        cohort_id=cohort_id,
        start_date=start_date,
        end_date=end_date,
        db=db,
    )


@router.get(
    "/dashboard/trials/{nct_id}",
    response_model=RecruitmentDashboardOutput,
)
def trial_dashboard(
    nct_id: str,
    workflow_status: Annotated[WorkflowStatus | None, Query()] = None,
    assessment_status: Annotated[AssessmentStatus | None, Query()] = None,
    cohort_id: Annotated[str | None, Query()] = None,
    start_date: Annotated[datetime | None, Query()] = None,
    end_date: Annotated[datetime | None, Query()] = None,
    db: Session = Depends(get_db),
) -> RecruitmentDashboardOutput:
    return _dashboard(
        nct_id=_validate_nct_id(nct_id),
        workflow_status=workflow_status,
        assessment_status=assessment_status,
        cohort_id=cohort_id,
        start_date=start_date,
        end_date=end_date,
        db=db,
    )
