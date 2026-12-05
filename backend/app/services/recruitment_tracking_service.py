from __future__ import annotations

import logging
import re

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.models.prescreening import (
    PrescreeningAssessment,
    PrescreeningQuestionnaire,
    PrescreeningResponse,
)
from app.models.recruitment import (
    RecruitmentStatusHistory,
    RecruitmentTrackingRecord,
    ResearchReviewerNote,
)
from app.models.synthetic import SyntheticPatientProfile
from app.models.trial import utc_now


logger = logging.getLogger(__name__)
SYSTEM_ACTOR = "SYSTEM_DEMO_REVIEWER"
ACTIVE_STATUSES = {
    "IDENTIFIED",
    "INVITED_SIMULATED",
    "PRE_SCREENING_PENDING",
    "PRE_SCREENING_COMPLETED",
    "RESEARCH_REVIEW_PENDING",
    "RESEARCH_REVIEW_COMPLETED",
}
ALLOWED_TRANSITIONS = {
    "IDENTIFIED": {
        "INVITED_SIMULATED",
        "RESEARCH_REVIEW_PENDING",
        "NOT_PROCEEDING",
        "WITHDRAWN_FROM_SIMULATION",
    },
    "INVITED_SIMULATED": {
        "PRE_SCREENING_PENDING",
        "NOT_PROCEEDING",
        "WITHDRAWN_FROM_SIMULATION",
    },
    "PRE_SCREENING_PENDING": {
        "PRE_SCREENING_COMPLETED",
        "NOT_PROCEEDING",
        "WITHDRAWN_FROM_SIMULATION",
    },
    "PRE_SCREENING_COMPLETED": {
        "RESEARCH_REVIEW_PENDING",
        "NOT_PROCEEDING",
        "WITHDRAWN_FROM_SIMULATION",
    },
    "RESEARCH_REVIEW_PENDING": {
        "RESEARCH_REVIEW_COMPLETED",
        "NOT_PROCEEDING",
        "WITHDRAWN_FROM_SIMULATION",
    },
    "RESEARCH_REVIEW_COMPLETED": {
        "NOT_PROCEEDING",
        "WITHDRAWN_FROM_SIMULATION",
    },
    "NOT_PROCEEDING": set(),
    "WITHDRAWN_FROM_SIMULATION": set(),
}


class RecruitmentValidationError(ValueError):
    code = "recruitment_validation_failed"


class RecruitmentNotFoundError(RecruitmentValidationError):
    code = "recruitment_record_not_found"


class QuestionnaireNotFoundError(RecruitmentValidationError):
    code = "questionnaire_not_found"


class AssessmentNotFoundError(RecruitmentValidationError):
    code = "assessment_not_found"


class DuplicateRecruitmentRecordError(RecruitmentValidationError):
    code = "recruitment_record_already_exists"


class InvalidTransitionError(RecruitmentValidationError):
    code = "invalid_recruitment_transition"


class RecruitmentTrackingService:
    def __init__(self, db: Session):
        self.db = db

    def create(
        self, questionnaire_id: int, assessment_id: int, reviewer_note: str | None
    ) -> RecruitmentTrackingRecord:
        validate_reviewer_note(reviewer_note)
        questionnaire = (
            self.db.query(PrescreeningQuestionnaire)
            .options(selectinload(PrescreeningQuestionnaire.responses))
            .filter(PrescreeningQuestionnaire.id == questionnaire_id)
            .one_or_none()
        )
        if questionnaire is None:
            raise QuestionnaireNotFoundError(
                "The requested questionnaire was not found."
            )
        assessment = (
            self.db.query(PrescreeningAssessment)
            .filter(
                PrescreeningAssessment.id == assessment_id,
                PrescreeningAssessment.questionnaire_id == questionnaire_id,
            )
            .one_or_none()
        )
        if assessment is None:
            raise AssessmentNotFoundError(
                "The assessment must belong to the selected questionnaire."
            )
        patient = (
            self.db.query(SyntheticPatientProfile)
            .filter(SyntheticPatientProfile.id == questionnaire.synthetic_patient_pk)
            .one_or_none()
        )
        if patient is None or not patient.is_synthetic:
            raise RecruitmentValidationError(
                "Only synthetic patient records may enter this simulated workflow."
            )
        duplicate = (
            self.db.query(RecruitmentTrackingRecord.id)
            .filter(
                RecruitmentTrackingRecord.matching_run_id
                == questionnaire.matching_run_id,
                RecruitmentTrackingRecord.synthetic_patient_id
                == questionnaire.synthetic_patient_id,
            )
            .first()
        )
        if duplicate:
            raise DuplicateRecruitmentRecordError(
                "A recruitment record already exists for this matching result."
            )
        try:
            record = RecruitmentTrackingRecord(
                trial_id=questionnaire.trial_id,
                synthetic_patient_pk=questionnaire.synthetic_patient_pk,
                matching_run_id=questionnaire.matching_run_id,
                questionnaire_id=questionnaire.id,
                assessment_id=assessment.id,
                nct_id=questionnaire.nct_id,
                synthetic_patient_id=questionnaire.synthetic_patient_id,
                cohort_id=patient.cohort_id,
                current_status="IDENTIFIED",
                previous_status=None,
                reviewer_note=reviewer_note,
                consent_readiness="NOT_APPLICABLE_SIMULATION",
            )
            record.history.append(
                RecruitmentStatusHistory(
                    previous_status=None,
                    new_status="IDENTIFIED",
                    reviewer_note=reviewer_note,
                    actor=SYSTEM_ACTOR,
                    transition_reason="Simulated recruitment record created",
                )
            )
            self.db.add(record)
            self.db.commit()
            return self.get(record.id)
        except SQLAlchemyError:
            self.db.rollback()
            raise

    def get(self, record_id: int) -> RecruitmentTrackingRecord:
        record = (
            self.db.query(RecruitmentTrackingRecord)
            .options(
                selectinload(RecruitmentTrackingRecord.history),
            )
            .filter(RecruitmentTrackingRecord.id == record_id)
            .one_or_none()
        )
        if record is None:
            raise RecruitmentNotFoundError(
                "The requested recruitment record was not found."
            )
        return record

    def list(
        self,
        *,
        nct_id: str | None,
        workflow_status: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[RecruitmentTrackingRecord], int]:
        query = self.db.query(RecruitmentTrackingRecord)
        if nct_id:
            query = query.filter(RecruitmentTrackingRecord.nct_id == nct_id.upper())
        if workflow_status:
            query = query.filter(
                RecruitmentTrackingRecord.current_status == workflow_status
            )
        total = query.count()
        return (
            query.order_by(RecruitmentTrackingRecord.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all(),
            total,
        )

    def transition(
        self,
        record_id: int,
        new_status: str,
        reviewer_note: str | None,
        transition_reason: str | None,
    ) -> RecruitmentTrackingRecord:
        validate_reviewer_note(reviewer_note)
        record = self.get(record_id)
        current = record.current_status
        if new_status not in ALLOWED_TRANSITIONS.get(current, set()):
            raise InvalidTransitionError(
                f"The transition from {current} to {new_status} is not permitted."
            )
        if current == "IDENTIFIED" and new_status == "RESEARCH_REVIEW_PENDING":
            if not reviewer_note or not transition_reason:
                raise InvalidTransitionError(
                    "This exception path requires a reviewer note and documented reason."
                )
        if new_status == "PRE_SCREENING_COMPLETED":
            self._require_complete_questionnaire(record.questionnaire_id)
        try:
            record.previous_status = current
            record.current_status = new_status
            record.status_changed_at = utc_now()
            record.reviewer_note = reviewer_note
            record.history.append(
                RecruitmentStatusHistory(
                    previous_status=current,
                    new_status=new_status,
                    reviewer_note=reviewer_note,
                    actor=SYSTEM_ACTOR,
                    transition_reason=transition_reason,
                )
            )
            self.db.commit()
            return self.get(record.id)
        except SQLAlchemyError:
            self.db.rollback()
            raise

    def add_note(self, record_id: int, note_text: str) -> ResearchReviewerNote:
        self.get(record_id)
        validate_reviewer_note(note_text)
        return self._add_note("RECRUITMENT_RECORD", record_id, note_text)

    def add_recorded_note(
        self, resource_type: str, resource_id: int, note_text: str
    ) -> ResearchReviewerNote:
        model = {
            "RESPONSE": PrescreeningResponse,
            "ASSESSMENT": PrescreeningAssessment,
            "RECRUITMENT_RECORD": RecruitmentTrackingRecord,
        }.get(resource_type)
        if model is None or self.db.query(model.id).filter(model.id == resource_id).first() is None:
            raise RecruitmentValidationError("The note target was not found.")
        validate_reviewer_note(note_text)
        return self._add_note(resource_type, resource_id, note_text)

    def notes(self, record_id: int) -> list[ResearchReviewerNote]:
        self.get(record_id)
        return self.resource_notes("RECRUITMENT_RECORD", record_id)

    def resource_notes(
        self, resource_type: str, resource_id: int
    ) -> list[ResearchReviewerNote]:
        return (
            self.db.query(ResearchReviewerNote)
            .filter(
                ResearchReviewerNote.resource_type == resource_type,
                ResearchReviewerNote.resource_id == resource_id,
            )
            .order_by(ResearchReviewerNote.note_version)
            .all()
        )

    def _add_note(
        self, resource_type: str, resource_id: int, note_text: str
    ) -> ResearchReviewerNote:
        current = (
            self.db.query(func.max(ResearchReviewerNote.note_version))
            .filter(
                ResearchReviewerNote.resource_type == resource_type,
                ResearchReviewerNote.resource_id == resource_id,
            )
            .scalar()
            or 0
        )
        try:
            note = ResearchReviewerNote(
                resource_type=resource_type,
                resource_id=resource_id,
                note_version=current + 1,
                note_text=note_text.strip(),
                actor=SYSTEM_ACTOR,
            )
            self.db.add(note)
            self.db.commit()
            self.db.refresh(note)
            return note
        except SQLAlchemyError:
            self.db.rollback()
            raise

    def _require_complete_questionnaire(self, questionnaire_id: int) -> None:
        questionnaire = (
            self.db.query(PrescreeningQuestionnaire)
            .options(
                selectinload(PrescreeningQuestionnaire.questions),
                selectinload(PrescreeningQuestionnaire.responses),
            )
            .populate_existing()
            .filter(PrescreeningQuestionnaire.id == questionnaire_id)
            .one_or_none()
        )
        if questionnaire is None:
            raise InvalidTransitionError(
                "The linked questionnaire is unavailable."
            )
        responses = {
            response.question_id: response for response in questionnaire.responses
        }
        incomplete = [
            question.id
            for question in questionnaire.questions
            if question.is_required
            and (
                question.id not in responses
                or responses[question.id].response_status
                not in {"ANSWERED", "UNKNOWN", "NOT_APPLICABLE"}
            )
        ]
        if incomplete:
            raise InvalidTransitionError(
                "The pre-screening questionnaire is incomplete."
            )


def validate_reviewer_note(note: str | None) -> None:
    if note is None:
        return
    if not note.strip():
        raise RecruitmentValidationError("Reviewer notes cannot be empty.")
    if len(note) > 2000:
        raise RecruitmentValidationError("Reviewer notes cannot exceed 2000 characters.")
    if re.search(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b", note):
        raise RecruitmentValidationError("Direct contact information is not permitted.")
    if re.search(r"(?:\+?\d[\d ()-]{7,}\d)", note):
        raise RecruitmentValidationError("Phone numbers are not permitted.")
    direct_identifier_labels = re.compile(
        r"\b(patient name|medical record number|mrn|postal address|government id|"
        r"contact email|phone number)\b",
        re.IGNORECASE,
    )
    if direct_identifier_labels.search(note):
        raise RecruitmentValidationError(
            "Direct patient identifier fields are not permitted in notes."
        )
