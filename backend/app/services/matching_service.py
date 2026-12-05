from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone
import logging
from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.models.criteria import EligibilityExtraction
from app.models.matching import (
    CriterionMatchingResult,
    MatchingRun,
    PatientMatchingResult,
)
from app.models.synthetic import SyntheticPatientProfile
from app.models.trial import Trial
from app.services.criterion_evaluator import CriterionEvaluator, CriterionEvaluation
from app.services.matching_explanation_service import explain_evaluation


MATCHING_ENGINE_VERSION = "1.0"
logger = logging.getLogger(__name__)


class MatchingValidationError(ValueError):
    code = "matching_validation_failed"


class TrialNotFoundError(MatchingValidationError):
    code = "trial_not_found"


class ExtractionNotFoundError(MatchingValidationError):
    code = "extraction_not_found"


class PatientNotFoundError(MatchingValidationError):
    code = "synthetic_patient_not_found"


class NonSyntheticPatientError(MatchingValidationError):
    code = "non_synthetic_patient"


class MatchingRunNotFoundError(MatchingValidationError):
    code = "matching_run_not_found"


class NoCriteriaError(MatchingValidationError):
    code = "no_criteria_found"


class MatchingService:
    def __init__(self, db: Session, evaluator: CriterionEvaluator | None = None):
        self.db = db
        self.evaluator = evaluator or CriterionEvaluator()

    def run_matching(
        self, nct_id: str, extraction_version: int, patient_ids: list[str]
    ) -> MatchingRun:
        trial = (
            self.db.query(Trial).filter(Trial.nct_id == nct_id.upper()).one_or_none()
        )
        if trial is None:
            raise TrialNotFoundError("The requested trial has not been stored in TrialBridge.")

        extraction = (
            self.db.query(EligibilityExtraction)
            .options(selectinload(EligibilityExtraction.criteria))
            .filter(
                EligibilityExtraction.trial_id == trial.id,
                EligibilityExtraction.extraction_version == extraction_version,
            )
            .one_or_none()
        )
        if extraction is None:
            exists = (
                self.db.query(EligibilityExtraction.id)
                .filter(EligibilityExtraction.trial_id == trial.id)
                .first()
                is not None
            )
            message = (
                "The requested extraction version does not exist for this trial."
                if exists
                else "Run Module 2 eligibility extraction before matching this trial."
            )
            raise ExtractionNotFoundError(message)
        if not extraction.criteria:
            raise NoCriteriaError("The selected extraction contains no criteria to evaluate.")

        profiles = self._load_patients(patient_ids)
        try:
            run = MatchingRun(
                trial_id=trial.id,
                extraction_id=extraction.id,
                nct_id=trial.nct_id,
                extraction_version=extraction.extraction_version,
                matching_engine_version=MATCHING_ENGINE_VERSION,
                patient_count=len(profiles),
                criteria_count=len(extraction.criteria),
                run_metadata={
                    "trial_title": trial.brief_title,
                    "evaluation_scope": "synthetic_profiles_only",
                    "clinical_decision": False,
                },
            )
            for profile in profiles:
                evaluations = [
                    self.evaluator.evaluate(criterion, profile)
                    for criterion in extraction.criteria
                ]
                patient_result = self._patient_result(profile, evaluations)
                patient_result.criterion_results = [
                    self._criterion_result(criterion, evaluation, profile)
                    for criterion, evaluation in zip(
                        extraction.criteria, evaluations, strict=True
                    )
                ]
                run.patient_results.append(patient_result)
            run.run_metadata["overall_counts"] = self.overall_counts(run.patient_results)
            self.db.add(run)
            self.db.commit()
            return self.get_run(run.id)
        except SQLAlchemyError as exc:
            logger.error(
                "Database operation failed while storing matching run for %s "
                "(error type: %s).",
                nct_id,
                type(exc).__name__,
            )
            self.db.rollback()
            raise

    def get_run(self, run_id: int) -> MatchingRun:
        run = (
            self._run_query()
            .filter(MatchingRun.id == run_id)
            .one_or_none()
        )
        if run is None:
            raise MatchingRunNotFoundError("The requested matching run was not found.")
        return run

    def get_patient_result(
        self, run_id: int, patient_id: str
    ) -> tuple[MatchingRun, PatientMatchingResult]:
        run = self.get_run(run_id)
        result = next(
            (item for item in run.patient_results if item.patient_id == patient_id),
            None,
        )
        if result is None:
            raise PatientNotFoundError(
                "The requested synthetic patient is not part of this matching run."
            )
        return run, result

    def list_runs(
        self,
        *,
        nct_id: str | None,
        patient_id: str | None,
        classification: str | None,
        start: datetime | None,
        end: datetime | None,
        page: int,
        page_size: int,
    ) -> tuple[list[MatchingRun], int]:
        query = self._run_query()
        if nct_id:
            query = query.filter(MatchingRun.nct_id == nct_id.upper())
        if patient_id or classification:
            query = query.join(PatientMatchingResult).filter(
                *(
                    [
                        PatientMatchingResult.patient_id == patient_id
                        if patient_id
                        else True,
                        (
                            PatientMatchingResult.overall_classification
                            == classification
                            if classification
                            else True
                        ),
                    ]
                )
            )
        if start:
            query = query.filter(MatchingRun.run_timestamp >= start)
        if end:
            query = query.filter(MatchingRun.run_timestamp <= end)
        query = query.distinct()
        return self._paginate(query.order_by(MatchingRun.run_timestamp.desc()), page, page_size)

    def patient_history(
        self, patient_id: str, *, page: int, page_size: int
    ) -> tuple[list[MatchingRun], int]:
        if (
            self.db.query(SyntheticPatientProfile.id)
            .filter(SyntheticPatientProfile.patient_id == patient_id)
            .first()
            is None
        ):
            raise PatientNotFoundError("The requested synthetic patient was not found.")
        return self.list_runs(
            nct_id=None,
            patient_id=patient_id,
            classification=None,
            start=None,
            end=None,
            page=page,
            page_size=page_size,
        )

    def trial_summary(self, nct_id: str) -> dict[str, Any]:
        runs = (
            self._run_query()
            .filter(MatchingRun.nct_id == nct_id.upper())
            .order_by(MatchingRun.run_timestamp.desc())
            .all()
        )
        if not runs:
            trial_exists = (
                self.db.query(Trial.id)
                .filter(Trial.nct_id == nct_id.upper())
                .first()
                is not None
            )
            if not trial_exists:
                raise TrialNotFoundError("The requested trial was not found.")
            return {
                "nct_id": nct_id.upper(),
                "synthetic_patients_assessed": 0,
                "overall_counts": {
                    "POTENTIAL_MATCH": 0,
                    "NEEDS_REVIEW": 0,
                    "NOT_MATCHED": 0,
                },
                "criterion_status_totals": {
                    "MET": 0,
                    "NOT_MET": 0,
                    "UNKNOWN": 0,
                    "NEEDS_REVIEW": 0,
                },
                "extraction_versions": [],
                "matching_run_count": 0,
            }

        patients = [
            patient_result
            for run in runs
            for patient_result in run.patient_results
        ]
        criterion_results = [
            criterion_result
            for patient_result in patients
            for criterion_result in patient_result.criterion_results
        ]
        overall_counts = self.overall_counts(patients)
        status_counts = {
            status: sum(item.criterion_status == status for item in criterion_results)
            for status in ("MET", "NOT_MET", "UNKNOWN", "NEEDS_REVIEW")
        }
        return {
            "nct_id": nct_id.upper(),
            "synthetic_patients_assessed": len({item.patient_id for item in patients}),
            "overall_counts": overall_counts,
            "criterion_status_totals": status_counts,
            "extraction_versions": sorted({run.extraction_version for run in runs}),
            "matching_run_count": len(runs),
        }

    @staticmethod
    def overall_counts(
        patient_results: Sequence[PatientMatchingResult],
    ) -> dict[str, int]:
        return {
            classification: sum(
                item.overall_classification == classification
                for item in patient_results
            )
            for classification in (
                "POTENTIAL_MATCH",
                "NEEDS_REVIEW",
                "NOT_MATCHED",
            )
        }

    def _load_patients(
        self, patient_ids: list[str]
    ) -> list[SyntheticPatientProfile]:
        records = (
            self.db.query(SyntheticPatientProfile)
            .options(
                selectinload(SyntheticPatientProfile.diagnoses),
                selectinload(SyntheticPatientProfile.laboratory_measurements),
                selectinload(SyntheticPatientProfile.medications),
            )
            .filter(SyntheticPatientProfile.patient_id.in_(patient_ids))
            .populate_existing()
            .all()
        )
        by_id = {record.patient_id: record for record in records}
        missing = [patient_id for patient_id in patient_ids if patient_id not in by_id]
        if missing:
            raise PatientNotFoundError(
                f"The following synthetic patient IDs were not found: {', '.join(missing)}."
            )
        non_synthetic = [
            patient_id
            for patient_id in patient_ids
            if not by_id[patient_id].is_synthetic
        ]
        if non_synthetic:
            raise NonSyntheticPatientError(
                "Only records explicitly marked as synthetic can be matched."
            )
        return [by_id[patient_id] for patient_id in patient_ids]

    def _patient_result(
        self,
        patient: SyntheticPatientProfile,
        evaluations: list[CriterionEvaluation],
    ) -> PatientMatchingResult:
        statuses = [item.status for item in evaluations]
        return PatientMatchingResult(
            synthetic_patient_pk=patient.id,
            patient_id=patient.patient_id,
            overall_classification=self.evaluator.classify_overall(evaluations),
            met_count=statuses.count("MET"),
            not_met_count=statuses.count("NOT_MET"),
            unknown_count=statuses.count("UNKNOWN"),
            needs_review_count=statuses.count("NEEDS_REVIEW"),
            evaluation_timestamp=datetime.now(timezone.utc),
        )

    @staticmethod
    def _criterion_result(
        criterion: Any,
        evaluation: CriterionEvaluation,
        patient: SyntheticPatientProfile,
    ) -> CriterionMatchingResult:
        return CriterionMatchingResult(
            criterion_id=criterion.id,
            criterion_status=evaluation.status,
            original_text=criterion.original_text,
            normalized_text=criterion.normalized_text,
            criterion_type=criterion.criterion_type,
            clinical_category=criterion.category,
            patient_value=evaluation.patient_value,
            patient_unit=evaluation.patient_unit,
            criterion_threshold=evaluation.criterion_threshold,
            comparison_operator=evaluation.comparison_operator,
            explanation=explain_evaluation(evaluation),
            review_reason=evaluation.review_reason,
            evaluation_method=evaluation.evaluation_method,
            matching_engine_version=MATCHING_ENGINE_VERSION,
            source_extraction_version=criterion.extraction_version,
            provenance={
                "source_criterion_id": criterion.id,
                "source_extraction_id": criterion.extraction_id,
                "source_extraction_version": criterion.extraction_version,
                "synthetic_patient_id": patient.patient_id,
                "synthetic_patient_generator_version": patient.generator_version,
                "synthetic_only": True,
            },
        )

    @staticmethod
    def _paginate(query: Any, page: int, page_size: int) -> tuple[list[Any], int]:
        total = query.count()
        return (
            query.offset((page - 1) * page_size).limit(page_size).all(),
            total,
        )

    def _run_query(self):
        return self.db.query(MatchingRun).options(
            selectinload(MatchingRun.patient_results).selectinload(
                PatientMatchingResult.criterion_results
            )
        )
