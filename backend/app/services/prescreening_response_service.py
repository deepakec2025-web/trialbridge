from __future__ import annotations

from datetime import date
import math
import re
from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.models.prescreening import (
    PrescreeningQuestion,
    PrescreeningQuestionnaire,
    PrescreeningResponse,
    PrescreeningResponseHistory,
)
from app.services.recruitment_tracking_service import (
    RecruitmentValidationError,
    validate_reviewer_note,
)


class ResponseValidationError(ValueError):
    code = "response_validation_failed"


class ResponseNotFoundError(ResponseValidationError):
    code = "response_not_found"


class QuestionNotFoundError(ResponseValidationError):
    code = "question_not_found"


class QuestionnaireNotFoundError(ResponseValidationError):
    code = "questionnaire_not_found"


class DuplicateResponseError(ResponseValidationError):
    code = "response_already_exists"


TEXT_MAX_LENGTH = 2000


class PrescreeningResponseService:
    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        questionnaire_id: int,
        *,
        question_id: int,
        response_status: str,
        response_value: Any | None,
        reviewer_note: str | None,
        change_reason: str | None,
    ) -> PrescreeningResponse:
        questionnaire = self._questionnaire(questionnaire_id)
        question = next(
            (item for item in questionnaire.questions if item.id == question_id),
            None,
        )
        if question is None:
            raise QuestionNotFoundError(
                "The requested question does not belong to this questionnaire."
            )
        self._validate_reviewer_note(reviewer_note)
        existing = (
            self.db.query(PrescreeningResponse.id)
            .filter(
                PrescreeningResponse.questionnaire_id == questionnaire_id,
                PrescreeningResponse.question_id == question_id,
            )
            .first()
        )
        if existing is not None:
            raise DuplicateResponseError(
                "A response already exists for this question; update it instead."
            )
        validated = self._validate(question, response_status, response_value)
        provenance = {
            "source": "simulated_research_workflow",
            "synthetic_only": True,
            "questionnaire_id": questionnaire.id,
            "question_id": question.id,
            "actor": "SYSTEM_DEMO_REVIEWER",
        }
        try:
            response = PrescreeningResponse(
                questionnaire_id=questionnaire.id,
                question_id=question.id,
                synthetic_patient_id=questionnaire.synthetic_patient_id,
                response_status=response_status,
                response_value=validated,
                reviewer_note=reviewer_note,
                response_version=1,
                provenance=provenance,
            )
            response.history.append(
                self._history(
                    response,
                    response_version=1,
                    change_reason=change_reason or "Initial simulated response",
                )
            )
            self.db.add(response)
            self.db.commit()
            return self.get(response.id)
        except SQLAlchemyError:
            self.db.rollback()
            raise

    def update(
        self,
        response_id: int,
        *,
        response_status: str,
        response_value: Any | None,
        reviewer_note: str | None,
        change_reason: str | None,
    ) -> PrescreeningResponse:
        response = self.get(response_id)
        question = response.question
        self._validate_reviewer_note(reviewer_note)
        validated = self._validate(question, response_status, response_value)
        try:
            response.response_status = response_status
            response.response_value = validated
            response.reviewer_note = reviewer_note
            response.response_version += 1
            response.provenance = {
                **response.provenance,
                "last_change": "simulated_response_update",
            }
            response.history.append(
                self._history(
                    response,
                    response_version=response.response_version,
                    change_reason=change_reason,
                )
            )
            self.db.commit()
            return self.get(response.id)
        except SQLAlchemyError:
            self.db.rollback()
            raise

    def get(self, response_id: int) -> PrescreeningResponse:
        record = (
            self.db.query(PrescreeningResponse)
            .options(
                selectinload(PrescreeningResponse.question),
                selectinload(PrescreeningResponse.history),
            )
            .filter(PrescreeningResponse.id == response_id)
            .one_or_none()
        )
        if record is None:
            raise ResponseNotFoundError("The requested response was not found.")
        return record

    def list(
        self, questionnaire_id: int, *, page: int, page_size: int
    ) -> tuple[list[PrescreeningResponse], int]:
        self._questionnaire(questionnaire_id)
        query = (
            self.db.query(PrescreeningResponse)
            .options(
                selectinload(PrescreeningResponse.question),
                selectinload(PrescreeningResponse.history),
            )
            .filter(PrescreeningResponse.questionnaire_id == questionnaire_id)
        )
        total = query.count()
        return (
            query.order_by(PrescreeningResponse.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all(),
            total,
        )

    def _questionnaire(self, questionnaire_id: int) -> PrescreeningQuestionnaire:
        record = (
            self.db.query(PrescreeningQuestionnaire)
            .options(selectinload(PrescreeningQuestionnaire.questions))
            .filter(PrescreeningQuestionnaire.id == questionnaire_id)
            .one_or_none()
        )
        if record is None:
            raise QuestionnaireNotFoundError(
                "The requested questionnaire was not found."
            )
        return record

    @staticmethod
    def _history(
        response: PrescreeningResponse,
        *,
        response_version: int,
        change_reason: str | None,
    ) -> PrescreeningResponseHistory:
        return PrescreeningResponseHistory(
            response_value=response.response_value,
            response_status=response.response_status,
            reviewer_note=response.reviewer_note,
            response_version=response_version,
            provenance=dict(response.provenance),
            change_reason=change_reason,
        )

    @staticmethod
    def _validate(
        question: PrescreeningQuestion,
        status_value: str,
        value: Any | None,
    ) -> Any | None:
        status_without_value = {
            "UNKNOWN",
            "NOT_ANSWERED",
            "NOT_APPLICABLE",
            "NEEDS_CLARIFICATION",
        }
        if status_value in status_without_value:
            if value not in (None, "UNKNOWN", "NOT_APPLICABLE"):
                raise ResponseValidationError(
                    f"{status_value} responses cannot contain a clinical value."
                )
            return None
        if status_value != "ANSWERED":
            raise ResponseValidationError("Unsupported response status.")
        if value is None or (isinstance(value, str) and not value.strip()):
            raise ResponseValidationError("An answered response requires a value.")

        if question.response_type == "YES_NO_UNKNOWN":
            if value not in {"YES", "NO", "UNKNOWN"}:
                raise ResponseValidationError(
                    "YES_NO_UNKNOWN accepts only YES, NO, or UNKNOWN."
                )
            if value == "UNKNOWN":
                raise ResponseValidationError(
                    "Use the UNKNOWN response status instead of an ANSWERED UNKNOWN value."
                )
            return value
        if question.response_type == "NUMERIC":
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ResponseValidationError("NUMERIC requires a JSON number.")
            if not math.isfinite(float(value)):
                raise ResponseValidationError("NUMERIC requires a finite number.")
            return float(value)
        if question.response_type == "SINGLE_SELECT":
            if not isinstance(value, str) or value not in (question.response_options or []):
                raise ResponseValidationError(
                    "SINGLE_SELECT value is not one of the configured choices."
                )
            return value
        if question.response_type == "MULTI_SELECT":
            if (
                not isinstance(value, list)
                or not value
                or len(value) != len(set(value))
                or any(item not in (question.response_options or []) for item in value)
            ):
                raise ResponseValidationError(
                    "MULTI_SELECT requires unique configured choices."
                )
            return value
        if question.response_type == "DATE":
            if not isinstance(value, str):
                raise ResponseValidationError("DATE requires an ISO YYYY-MM-DD string.")
            try:
                date.fromisoformat(value)
            except ValueError as exc:
                raise ResponseValidationError(
                    "DATE requires a valid ISO YYYY-MM-DD date."
                ) from exc
            return value
        if question.response_type == "TEXT":
            if not isinstance(value, str) or len(value) > TEXT_MAX_LENGTH:
                raise ResponseValidationError(
                    f"TEXT must be a string of at most {TEXT_MAX_LENGTH} characters."
                )
            if re.search(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b", value):
                raise ResponseValidationError("Email addresses are not permitted.")
            if re.search(r"(?:\+?\d[\d ()-]{7,}\d)", value):
                raise ResponseValidationError("Phone numbers are not permitted.")
            return value.strip()
        if question.response_type == "NOT_APPLICABLE":
            raise ResponseValidationError(
                "Use NOT_APPLICABLE response status for this question."
            )
        raise ResponseValidationError("The question response type cannot be assessed.")

    @staticmethod
    def _validate_reviewer_note(note: str | None) -> None:
        try:
            validate_reviewer_note(note)
        except RecruitmentValidationError as exc:
            raise ResponseValidationError(str(exc)) from exc
