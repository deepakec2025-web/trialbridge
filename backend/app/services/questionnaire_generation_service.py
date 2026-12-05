from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.models.criteria import EligibilityCriterion, EligibilityExtraction
from app.models.matching import MatchingRun, PatientMatchingResult
from app.models.prescreening import (
    PrescreeningQuestion,
    PrescreeningQuestionnaire,
)
from app.models.synthetic import SyntheticPatientProfile
from app.models.trial import Trial


GENERATION_RULES_VERSION = "1.0"
logger = logging.getLogger(__name__)


class QuestionnaireValidationError(ValueError):
    code = "questionnaire_validation_failed"


class TrialNotFoundError(QuestionnaireValidationError):
    code = "trial_not_found"


class SyntheticPatientNotFoundError(QuestionnaireValidationError):
    code = "synthetic_patient_not_found"


class MatchingRunNotFoundError(QuestionnaireValidationError):
    code = "matching_run_not_found"


class ExtractionNotFoundError(QuestionnaireValidationError):
    code = "extraction_not_found"


class DuplicateQuestionnaireError(QuestionnaireValidationError):
    code = "questionnaire_already_exists"


class QuestionnaireNotFoundError(QuestionnaireValidationError):
    code = "questionnaire_not_found"


class QuestionnaireGenerationService:
    def __init__(self, db: Session):
        self.db = db

    def generate(
        self,
        *,
        nct_id: str,
        synthetic_patient_id: str,
        matching_run_id: int,
        extraction_version: int | None,
        new_version: bool,
    ) -> PrescreeningQuestionnaire:
        trial = (
            self.db.query(Trial)
            .filter(Trial.nct_id == nct_id.upper())
            .one_or_none()
        )
        if trial is None:
            raise TrialNotFoundError("The requested trial has not been stored.")

        patient = (
            self.db.query(SyntheticPatientProfile)
            .filter(SyntheticPatientProfile.patient_id == synthetic_patient_id)
            .one_or_none()
        )
        if patient is None:
            raise SyntheticPatientNotFoundError(
                "The requested synthetic patient was not found."
            )
        if not patient.is_synthetic:
            raise SyntheticPatientNotFoundError(
                "Only records explicitly marked as synthetic can be pre-screened."
            )

        run = (
            self.db.query(MatchingRun)
            .options(
                selectinload(MatchingRun.patient_results).selectinload(
                    PatientMatchingResult.criterion_results
                ),
                selectinload(MatchingRun.extraction).selectinload(
                    EligibilityExtraction.criteria
                ),
            )
            .filter(MatchingRun.id == matching_run_id)
            .one_or_none()
        )
        if run is None:
            raise MatchingRunNotFoundError("The requested matching run was not found.")
        if run.trial_id != trial.id:
            raise MatchingRunNotFoundError(
                "The matching run does not belong to the requested trial."
            )
        if extraction_version is not None and extraction_version != run.extraction_version:
            raise ExtractionNotFoundError(
                "The requested extraction version is not the version used by the matching run."
            )
        patient_result = next(
            (item for item in run.patient_results if item.patient_id == patient.patient_id),
            None,
        )
        if patient_result is None:
            raise SyntheticPatientNotFoundError(
                "The synthetic patient is not part of the selected matching run."
            )
        extraction = run.extraction
        if extraction is None or extraction.extraction_version != run.extraction_version:
            raise ExtractionNotFoundError(
                "The exact extraction used by the matching run is unavailable."
            )

        existing = (
            self.db.query(PrescreeningQuestionnaire)
            .filter(
                PrescreeningQuestionnaire.matching_run_id == run.id,
                PrescreeningQuestionnaire.synthetic_patient_pk == patient.id,
            )
            .order_by(PrescreeningQuestionnaire.questionnaire_version.desc())
            .all()
        )
        active = next(
            (item for item in existing if item.questionnaire_status == "ACTIVE"),
            None,
        )
        if active is not None and not new_version:
            raise DuplicateQuestionnaireError(
                "An active questionnaire already exists for this matching result."
            )

        try:
            if active is not None:
                active.questionnaire_status = "ARCHIVED"
            questionnaire = PrescreeningQuestionnaire(
                trial_id=trial.id,
                extraction_id=extraction.id,
                matching_run_id=run.id,
                synthetic_patient_pk=patient.id,
                nct_id=trial.nct_id,
                synthetic_patient_id=patient.patient_id,
                extraction_version=extraction.extraction_version,
                questionnaire_version=(existing[0].questionnaire_version + 1)
                if existing
                else 1,
                generation_rules_version=GENERATION_RULES_VERSION,
            )
            matching_by_criterion = {
                item.criterion_id: item for item in patient_result.criterion_results
            }
            for sequence, criterion in enumerate(extraction.criteria, start=1):
                snapshot = matching_by_criterion.get(criterion.id)
                if snapshot is None:
                    raise ExtractionNotFoundError(
                        "The matching run does not contain a result for every source criterion."
                    )
                questionnaire.questions.append(
                    self._question(questionnaire, criterion, snapshot, sequence)
                )
            self.db.add(questionnaire)
            self.db.commit()
            return self.get(questionnaire.id)
        except (SQLAlchemyError, QuestionnaireValidationError):
            self.db.rollback()
            raise
        except IntegrityError as exc:
            self.db.rollback()
            logger.error(
                "Database constraint failed during questionnaire generation (error type: %s).",
                type(exc).__name__,
            )
            raise
        except Exception:
            self.db.rollback()
            raise

    def get(self, questionnaire_id: int) -> PrescreeningQuestionnaire:
        record = self._query().filter(
            PrescreeningQuestionnaire.id == questionnaire_id
        ).one_or_none()
        if record is None:
            raise QuestionnaireNotFoundError(
                "The requested questionnaire was not found."
            )
        return record

    def list(
        self,
        *,
        nct_id: str | None,
        patient_id: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[PrescreeningQuestionnaire], int]:
        query = self._query()
        if nct_id:
            query = query.filter(PrescreeningQuestionnaire.nct_id == nct_id.upper())
        if patient_id:
            query = query.filter(
                PrescreeningQuestionnaire.synthetic_patient_id == patient_id
            )
        total = query.count()
        return (
            query.order_by(PrescreeningQuestionnaire.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all(),
            total,
        )

    def _query(self):
        return self.db.query(PrescreeningQuestionnaire).options(
            selectinload(PrescreeningQuestionnaire.questions)
        )

    @staticmethod
    def _question(
        questionnaire: PrescreeningQuestionnaire,
        criterion: EligibilityCriterion,
        matching_snapshot: Any,
        sequence: int,
    ) -> PrescreeningQuestion:
        manual = (
            criterion.review_status in {"NEEDS_REVIEW", "REJECTED"}
            or matching_snapshot.criterion_status == "NEEDS_REVIEW"
            or criterion.criterion_type == "UNKNOWN"
            or criterion.logical_relationship in {"AND", "OR", "NOT"}
        )
        response_type, options, prompt, reason = (
            QuestionnaireGenerationService._question_shape(criterion)
        )
        if manual:
            reason = reason or (
                matching_snapshot.review_reason
                or criterion.review_reason
                or "The source criterion requires human research review."
            )
            response_type = "TEXT"
            options = None
        elif reason is not None:
            manual = True
            response_type = "TEXT"
            options = None
        return PrescreeningQuestion(
            criterion_id=criterion.id,
            sequence=sequence,
            criterion_type=criterion.criterion_type,
            category=criterion.category,
            original_criterion_text=criterion.original_text,
            display_question=prompt,
            response_type=response_type,
            response_options=options,
            is_required=criterion.criterion_type != "UNKNOWN",
            manual_review_required=manual,
            review_reason=reason,
            extraction_version=criterion.extraction_version,
            questionnaire_version=questionnaire.questionnaire_version,
        )

    @staticmethod
    def _question_shape(
        criterion: EligibilityCriterion,
    ) -> tuple[str, list[str] | None, str, str | None]:
        category = criterion.category
        text = criterion.original_text.strip()
        if category == "AGE":
            return (
                "YES_NO_UNKNOWN",
                ["YES", "NO", "UNKNOWN"],
                f"Is the synthetic participant within the stated age requirement: {text}?",
                None,
            )
        if category in {"LABORATORY", "ORGAN_FUNCTION", "BODY_MEASUREMENTS"}:
            return (
                "NUMERIC",
                None,
                f"What synthetic {category.lower().replace('_', ' ')} value is available "
                f"for this criterion: {text}?",
                None,
            )
        if category in {
            "DIAGNOSIS",
            "MEDICATION",
            "MEDICAL_HISTORY",
            "COMORBIDITY",
            "PREGNANCY",
            "BREASTFEEDING",
            "DISEASE_SEVERITY",
        }:
            return (
                "YES_NO_UNKNOWN",
                ["YES", "NO", "UNKNOWN"],
                f"Does the synthetic participant meet the following documented "
                f"condition: {text}?",
                None,
            )
        return (
            "TEXT",
            None,
            f"Provide the synthetic-data information relevant to this criterion: {text}",
            "The category is not represented safely by a structured response template.",
        )
