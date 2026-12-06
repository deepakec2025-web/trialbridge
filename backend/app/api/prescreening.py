from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.trials import _database_exception, _validate_nct_id
from app.db.database import get_db
from app.api.dependencies import require_application_access
from app.models.prescreening import (
    PrescreeningAssessment,
    PrescreeningAssessmentResult,
    PrescreeningQuestion,
    PrescreeningQuestionnaire,
    PrescreeningResponse,
)
from app.schemas.prescreening_schema import (
    AssessmentListOutput,
    AssessmentOutput,
    AssessmentResultOutput,
    AssessmentResultsOutput,
    AssessmentStatus,
    HealthResponse,
    PrescreeningResponseOutput,
    PrescreeningResponseRequest,
    PrescreeningResponseUpdate,
    QuestionResponse,
    QuestionnaireGenerationRequest,
    QuestionnaireListResponse,
    QuestionnaireResponse,
    ResponseHistoryOutput,
    ResponseHistoryItem,
    ResponseListOutput,
)
from app.schemas.recruitment_schema import ReviewerNoteCreate, ReviewerNoteOutput
from app.services.prescreening_assessment_service import (
    AssessmentValidationError,
    PrescreeningAssessmentService,
)
from app.services.prescreening_response_service import (
    PrescreeningResponseService,
    ResponseValidationError,
)
from app.services.questionnaire_generation_service import (
    DuplicateQuestionnaireError,
    QuestionnaireGenerationService,
    QuestionnaireValidationError,
)
from app.services.recruitment_tracking_service import (
    RecruitmentTrackingService,
    RecruitmentValidationError,
)


router = APIRouter(
    prefix="/api/prescreening",
    tags=["remote-prescreening"],
    dependencies=[Depends(require_application_access)],
)


def _module5_exception(exc: ValueError) -> HTTPException:
    if isinstance(exc, DuplicateQuestionnaireError):
        status_code = status.HTTP_409_CONFLICT
    elif exc.code.endswith("_not_found"):
        status_code = status.HTTP_404_NOT_FOUND
    else:
        status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    return HTTPException(
        status_code=status_code,
        detail={"code": exc.code, "message": str(exc)},
    )


def _question_output(question: PrescreeningQuestion) -> QuestionResponse:
    return QuestionResponse(
        question_id=question.id,
        criterion_id=question.criterion_id,
        criterion_type=question.criterion_type,
        category=question.category,
        original_criterion_text=question.original_criterion_text,
        display_question=question.display_question,
        response_type=question.response_type,
        response_options=question.response_options,
        required=question.is_required,
        manual_review_required=question.manual_review_required,
        review_reason=question.review_reason,
        questionnaire_version=question.questionnaire_version,
        extraction_version=question.extraction_version,
        created_at=question.created_at,
    )


def _questionnaire_output(
    questionnaire: PrescreeningQuestionnaire,
) -> QuestionnaireResponse:
    return QuestionnaireResponse(
        questionnaire_id=questionnaire.id,
        nct_id=questionnaire.nct_id,
        trial_id=questionnaire.trial_id,
        extraction_id=questionnaire.extraction_id,
        extraction_version=questionnaire.extraction_version,
        matching_run_id=questionnaire.matching_run_id,
        synthetic_patient_id=questionnaire.synthetic_patient_id,
        questionnaire_version=questionnaire.questionnaire_version,
        generation_rules_version=questionnaire.generation_rules_version,
        questionnaire_status=questionnaire.questionnaire_status,
        created_at=questionnaire.created_at,
        questions=[_question_output(item) for item in questionnaire.questions],
    )


def _response_output(response: PrescreeningResponse) -> PrescreeningResponseOutput:
    return PrescreeningResponseOutput(
        response_id=response.id,
        questionnaire_id=response.questionnaire_id,
        question_id=response.question_id,
        synthetic_patient_id=response.synthetic_patient_id,
        response_value=response.response_value,
        response_status=response.response_status,
        reviewer_note=response.reviewer_note,
        response_version=response.response_version,
        provenance=response.provenance,
        created_at=response.created_at,
        updated_at=response.updated_at,
    )


def _assessment_result_output(
    result: PrescreeningAssessmentResult,
) -> AssessmentResultOutput:
    return AssessmentResultOutput(
        result_id=result.id,
        question_id=result.question_id,
        criterion_id=result.criterion_id,
        original_criterion_text=result.original_criterion_text,
        submitted_response=result.submitted_response,
        submitted_response_status=result.submitted_response_status,
        matching_status=result.matching_status,
        assessment_status=result.assessment_status,
        explanation=result.explanation,
        review_required=result.review_required,
        source_extraction_version=result.source_extraction_version,
        matching_run_id=result.matching_run_id,
        response_version=result.response_version,
        reviewer_note=result.reviewer_note,
    )


def _assessment_output(assessment: PrescreeningAssessment) -> AssessmentOutput:
    return AssessmentOutput(
        assessment_id=assessment.id,
        questionnaire_id=assessment.questionnaire_id,
        questionnaire_version=assessment.questionnaire_version,
        matching_run_id=assessment.matching_run_id,
        extraction_id=assessment.extraction_id,
        extraction_version=assessment.extraction_version,
        assessment_version=assessment.assessment_version,
        assessment_rules_version=assessment.assessment_rules_version,
        response_versions=assessment.response_versions,
        assessed_at=assessment.assessed_at,
        results=[_assessment_result_output(item) for item in assessment.results],
    )


def _note_output(note) -> ReviewerNoteOutput:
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
    "/questionnaires/generate",
    response_model=QuestionnaireResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_questionnaire(
    request: QuestionnaireGenerationRequest,
    db: Session = Depends(get_db),
) -> QuestionnaireResponse:
    try:
        record = QuestionnaireGenerationService(db).generate(
            nct_id=request.nct_id,
            synthetic_patient_id=request.synthetic_patient_id,
            matching_run_id=request.matching_run_id,
            extraction_version=request.extraction_version,
            new_version=request.new_version,
        )
        return _questionnaire_output(record)
    except QuestionnaireValidationError as exc:
        raise _module5_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get("/questionnaires", response_model=QuestionnaireListResponse)
def list_questionnaires(
    nct_id: Annotated[str | None, Query()] = None,
    synthetic_patient_id: Annotated[str | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db: Session = Depends(get_db),
) -> QuestionnaireListResponse:
    normalized = _validate_nct_id(nct_id) if nct_id else None
    try:
        records, total = QuestionnaireGenerationService(db).list(
            nct_id=normalized,
            patient_id=synthetic_patient_id,
            page=page,
            page_size=page_size,
        )
    except SQLAlchemyError as exc:
        raise _database_exception() from exc
    return QuestionnaireListResponse(
        items=[_questionnaire_output(item) for item in records],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get(
    "/questionnaires/{questionnaire_id}",
    response_model=QuestionnaireResponse,
)
def get_questionnaire(
    questionnaire_id: int,
    db: Session = Depends(get_db),
) -> QuestionnaireResponse:
    try:
        return _questionnaire_output(
            QuestionnaireGenerationService(db).get(questionnaire_id)
        )
    except QuestionnaireValidationError as exc:
        raise _module5_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get(
    "/questionnaires/{questionnaire_id}/questions",
    response_model=list[QuestionResponse],
)
def list_questions(
    questionnaire_id: int,
    db: Session = Depends(get_db),
) -> list[QuestionResponse]:
    try:
        record = QuestionnaireGenerationService(db).get(questionnaire_id)
        return [_question_output(item) for item in record.questions]
    except QuestionnaireValidationError as exc:
        raise _module5_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.post(
    "/questionnaires/{questionnaire_id}/responses",
    response_model=PrescreeningResponseOutput,
    status_code=status.HTTP_201_CREATED,
)
def create_response(
    questionnaire_id: int,
    request: PrescreeningResponseRequest,
    db: Session = Depends(get_db),
) -> PrescreeningResponseOutput:
    try:
        return _response_output(
            PrescreeningResponseService(db).create(
                questionnaire_id,
                question_id=request.question_id,
                response_status=request.response_status,
                response_value=request.response_value,
                reviewer_note=request.reviewer_note,
                change_reason=request.change_reason,
            )
        )
    except ResponseValidationError as exc:
        raise _module5_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get(
    "/questionnaires/{questionnaire_id}/responses",
    response_model=ResponseListOutput,
)
def list_responses(
    questionnaire_id: int,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db: Session = Depends(get_db),
) -> ResponseListOutput:
    try:
        records, total = PrescreeningResponseService(db).list(
            questionnaire_id, page=page, page_size=page_size
        )
    except ResponseValidationError as exc:
        raise _module5_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc
    return ResponseListOutput(
        items=[_response_output(item) for item in records],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.patch(
    "/responses/{response_id}",
    response_model=PrescreeningResponseOutput,
)
def update_response(
    response_id: int,
    request: PrescreeningResponseUpdate,
    db: Session = Depends(get_db),
) -> PrescreeningResponseOutput:
    try:
        return _response_output(
            PrescreeningResponseService(db).update(
                response_id,
                response_status=request.response_status,
                response_value=request.response_value,
                reviewer_note=request.reviewer_note,
                change_reason=request.change_reason,
            )
        )
    except ResponseValidationError as exc:
        raise _module5_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get(
    "/responses/{response_id}/history",
    response_model=ResponseHistoryOutput,
)
def response_history(
    response_id: int,
    db: Session = Depends(get_db),
) -> ResponseHistoryOutput:
    try:
        record = PrescreeningResponseService(db).get(response_id)
    except ResponseValidationError as exc:
        raise _module5_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc
    return ResponseHistoryOutput(
        response_id=record.id,
        items=[
            ResponseHistoryItem(
                history_id=item.id,
                response_id=item.response_id,
                response_value=item.response_value,
                response_status=item.response_status,
                reviewer_note=item.reviewer_note,
                response_version=item.response_version,
                provenance=item.provenance,
                change_reason=item.change_reason,
                changed_at=item.changed_at,
            )
            for item in record.history
        ],
    )


@router.post(
    "/responses/{response_id}/notes",
    response_model=ReviewerNoteOutput,
    status_code=status.HTTP_201_CREATED,
)
def add_response_note(
    response_id: int,
    request: ReviewerNoteCreate,
    db: Session = Depends(get_db),
) -> ReviewerNoteOutput:
    try:
        note = RecruitmentTrackingService(db).add_recorded_note(
            "RESPONSE", response_id, request.note_text
        )
    except RecruitmentValidationError as exc:
        raise _module5_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc
    return _note_output(note)


@router.get(
    "/responses/{response_id}/notes",
    response_model=list[ReviewerNoteOutput],
)
def list_response_notes(
    response_id: int,
    db: Session = Depends(get_db),
) -> list[ReviewerNoteOutput]:
    try:
        PrescreeningResponseService(db).get(response_id)
        notes = RecruitmentTrackingService(db).resource_notes(
            "RESPONSE", response_id
        )
    except (ResponseValidationError, RecruitmentValidationError) as exc:
        raise _module5_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc
    return [_note_output(item) for item in notes]


@router.post(
    "/questionnaires/{questionnaire_id}/assess",
    response_model=AssessmentOutput,
    status_code=status.HTTP_201_CREATED,
)
def assess_questionnaire(
    questionnaire_id: int,
    db: Session = Depends(get_db),
) -> AssessmentOutput:
    try:
        return _assessment_output(
            PrescreeningAssessmentService(db).assess(questionnaire_id)
        )
    except AssessmentValidationError as exc:
        raise _module5_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get("/assessments", response_model=AssessmentListOutput)
def list_assessments(
    nct_id: Annotated[str | None, Query()] = None,
    assessment_status: Annotated[AssessmentStatus | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db: Session = Depends(get_db),
) -> AssessmentListOutput:
    normalized = _validate_nct_id(nct_id) if nct_id else None
    try:
        records, total = PrescreeningAssessmentService(db).list(
            nct_id=normalized,
            status=assessment_status,
            page=page,
            page_size=page_size,
        )
    except SQLAlchemyError as exc:
        raise _database_exception() from exc
    return AssessmentListOutput(
        items=[_assessment_output(item) for item in records],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/assessments/{assessment_id}", response_model=AssessmentOutput)
def get_assessment(
    assessment_id: int,
    db: Session = Depends(get_db),
) -> AssessmentOutput:
    try:
        return _assessment_output(PrescreeningAssessmentService(db).get(assessment_id))
    except AssessmentValidationError as exc:
        raise _module5_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get(
    "/assessments/{assessment_id}/results",
    response_model=AssessmentResultsOutput,
)
def get_assessment_results(
    assessment_id: int,
    db: Session = Depends(get_db),
) -> AssessmentResultsOutput:
    try:
        record = PrescreeningAssessmentService(db).get(assessment_id)
    except AssessmentValidationError as exc:
        raise _module5_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc
    return AssessmentResultsOutput(
        assessment_id=record.id,
        items=[_assessment_result_output(item) for item in record.results],
    )


@router.post(
    "/assessments/{assessment_id}/notes",
    response_model=ReviewerNoteOutput,
    status_code=status.HTTP_201_CREATED,
)
def add_assessment_note(
    assessment_id: int,
    request: ReviewerNoteCreate,
    db: Session = Depends(get_db),
) -> ReviewerNoteOutput:
    try:
        note = RecruitmentTrackingService(db).add_recorded_note(
            "ASSESSMENT", assessment_id, request.note_text
        )
    except RecruitmentValidationError as exc:
        raise _module5_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc
    return _note_output(note)


@router.get(
    "/assessments/{assessment_id}/notes",
    response_model=list[ReviewerNoteOutput],
)
def list_assessment_notes(
    assessment_id: int,
    db: Session = Depends(get_db),
) -> list[ReviewerNoteOutput]:
    try:
        PrescreeningAssessmentService(db).get(assessment_id)
        notes = RecruitmentTrackingService(db).resource_notes(
            "ASSESSMENT", assessment_id
        )
    except (AssessmentValidationError, RecruitmentValidationError) as exc:
        raise _module5_exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc
    return [_note_output(item) for item in notes]


@router.get("/health", response_model=HealthResponse)
def prescreening_health() -> HealthResponse:
    return HealthResponse(status="ok", module="remote-prescreening")
