from __future__ import annotations

import math
from typing import Any

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.models.matching import CriterionMatchingResult, PatientMatchingResult
from app.models.prescreening import (
    PrescreeningAssessment,
    PrescreeningAssessmentResult,
    PrescreeningQuestionnaire,
    PrescreeningResponse,
)


ASSESSMENT_RULES_VERSION = "1.0"


class AssessmentValidationError(ValueError):
    code = "assessment_validation_failed"


class AssessmentNotFoundError(AssessmentValidationError):
    code = "assessment_not_found"


class QuestionnaireNotFoundError(AssessmentValidationError):
    code = "questionnaire_not_found"


class PrescreeningAssessmentService:
    def __init__(self, db: Session):
        self.db = db

    def assess(self, questionnaire_id: int) -> PrescreeningAssessment:
        questionnaire = self._questionnaire(questionnaire_id)
        matching_results = self._matching_results(questionnaire)
        responses = {
            item.question_id: item
            for item in questionnaire.responses
        }
        current_version = (
            self.db.query(func.max(PrescreeningAssessment.assessment_version))
            .filter(
                PrescreeningAssessment.questionnaire_id == questionnaire.id
            )
            .scalar()
            or 0
        )
        try:
            assessment = PrescreeningAssessment(
                questionnaire_id=questionnaire.id,
                matching_run_id=questionnaire.matching_run_id,
                extraction_id=questionnaire.extraction_id,
                questionnaire_version=questionnaire.questionnaire_version,
                extraction_version=questionnaire.extraction_version,
                assessment_version=current_version + 1,
                assessment_rules_version=ASSESSMENT_RULES_VERSION,
                response_versions={
                    str(question_id): response.response_version
                    for question_id, response in responses.items()
                },
            )
            for question in questionnaire.questions:
                matching = matching_results.get(question.criterion_id)
                if matching is None:
                    raise AssessmentValidationError(
                        "The matching snapshot is incomplete for this questionnaire."
                    )
                assessment.results.append(
                    self._result(
                        assessment,
                        question,
                        responses.get(question.id),
                        matching,
                    )
                )
            self.db.add(assessment)
            self.db.commit()
            return self.get(assessment.id)
        except (SQLAlchemyError, AssessmentValidationError):
            self.db.rollback()
            raise

    def get(self, assessment_id: int) -> PrescreeningAssessment:
        record = self._query().filter(
            PrescreeningAssessment.id == assessment_id
        ).one_or_none()
        if record is None:
            raise AssessmentNotFoundError(
                "The requested pre-screening assessment was not found."
            )
        return record

    def list(
        self,
        *,
        nct_id: str | None,
        status: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[PrescreeningAssessment], int]:
        query = self._query()
        if nct_id:
            query = query.join(PrescreeningAssessment.questionnaire).filter(
                PrescreeningQuestionnaire.nct_id == nct_id.upper()
            )
        if status:
            query = query.join(PrescreeningAssessment.results).filter(
                PrescreeningAssessmentResult.assessment_status == status
            )
        query = query.distinct()
        total = query.count()
        return (
            query.order_by(PrescreeningAssessment.assessed_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all(),
            total,
        )

    def _query(self):
        return self.db.query(PrescreeningAssessment).options(
            selectinload(PrescreeningAssessment.results)
        )

    def _questionnaire(
        self, questionnaire_id: int
    ) -> PrescreeningQuestionnaire:
        record = (
            self.db.query(PrescreeningQuestionnaire)
            .options(
                selectinload(PrescreeningQuestionnaire.questions),
                selectinload(PrescreeningQuestionnaire.responses).selectinload(
                    PrescreeningResponse.history
                ),
                selectinload(PrescreeningQuestionnaire.assessments),
            )
            .populate_existing()
            .filter(PrescreeningQuestionnaire.id == questionnaire_id)
            .one_or_none()
        )
        if record is None:
            raise QuestionnaireNotFoundError(
                "The requested questionnaire was not found."
            )
        return record

    def _matching_results(
        self, questionnaire: PrescreeningQuestionnaire
    ) -> dict[int, CriterionMatchingResult]:
        patient_result = (
            self.db.query(PatientMatchingResult)
            .options(selectinload(PatientMatchingResult.criterion_results))
            .filter(
                PatientMatchingResult.matching_run_id
                == questionnaire.matching_run_id,
                PatientMatchingResult.synthetic_patient_pk
                == questionnaire.synthetic_patient_pk,
            )
            .one_or_none()
        )
        if patient_result is None:
            raise AssessmentValidationError(
                "The matching result is unavailable for this synthetic patient."
            )
        return {
            item.criterion_id: item for item in patient_result.criterion_results
        }

    @staticmethod
    def _result(
        assessment: PrescreeningAssessment,
        question: Any,
        response: PrescreeningResponse | None,
        matching: CriterionMatchingResult,
    ) -> PrescreeningAssessmentResult:
        if question.manual_review_required or matching.criterion_status == "NEEDS_REVIEW":
            status = "MANUAL_REVIEW_REQUIRED"
            explanation = (
                "The source criterion or matching result requires human research "
                "review; the response does not replace that review."
            )
            review = True
        elif response is None or response.response_status in {
            "NOT_ANSWERED",
            "NEEDS_CLARIFICATION",
        }:
            status = "INCOMPLETE_INFORMATION"
            explanation = "No usable pre-screening response is recorded for this question."
            review = True
        elif response.response_status in {"UNKNOWN", "NOT_APPLICABLE"}:
            status = "INCOMPLETE_INFORMATION"
            explanation = (
                f"The submitted response is {response.response_status}; it is not "
                "treated as NO or as evidence of consistency."
            )
            review = True
        elif matching.criterion_status == "UNKNOWN":
            status = "NOT_ASSESSABLE"
            explanation = (
                "The matching engine has no available synthetic evidence. A "
                "questionnaire response cannot establish a new eligibility result."
            )
            review = True
        else:
            consistent = PrescreeningAssessmentService._is_consistent(
                question, response.response_value, matching
            )
            if consistent is None:
                status = "NOT_ASSESSABLE"
                explanation = (
                    "This response type cannot be compared safely with the stored "
                    "matching evidence."
                )
                review = True
            elif consistent:
                status = "CONSISTENT_WITH_MATCHING"
                explanation = (
                    "The simulated response is consistent with the stored matching "
                    "evidence only; this is not proof of clinical eligibility."
                )
                review = False
            else:
                status = "POTENTIAL_DISCREPANCY"
                explanation = (
                    "The simulated response conflicts with the stored matching "
                    "evidence and requires human review. The Module 4 result is unchanged."
                )
                review = True

        return PrescreeningAssessmentResult(
            question_id=question.id,
            criterion_id=question.criterion_id,
            original_criterion_text=question.original_criterion_text,
            submitted_response=response.response_value if response else None,
            submitted_response_status=response.response_status if response else None,
            matching_status=matching.criterion_status,
            assessment_status=status,
            explanation=explanation,
            review_required=review,
            source_extraction_version=question.extraction_version,
            matching_run_id=assessment.matching_run_id,
            response_version=response.response_version if response else None,
            reviewer_note=response.reviewer_note if response else None,
        )

    @staticmethod
    def _is_consistent(
        question: Any,
        value: Any,
        matching: CriterionMatchingResult,
    ) -> bool | None:
        response_type = question.response_type
        if response_type == "YES_NO_UNKNOWN" and value in {"YES", "NO"}:
            expected = {
                "INCLUSION": "YES" if matching.criterion_status == "MET" else "NO",
                "EXCLUSION": "NO" if matching.criterion_status == "MET" else "YES",
            }.get(question.criterion_type)
            return expected == value
        if response_type == "NUMERIC" and matching.patient_value is not None:
            try:
                submitted = float(value)
                existing = float(matching.patient_value)
                return math.isclose(submitted, existing, rel_tol=0, abs_tol=1e-9)
            except (TypeError, ValueError):
                return None
        return None
