from __future__ import annotations

from collections import Counter
from typing import Any

from sqlalchemy.orm import Session, selectinload

from app.models.criteria import EligibilityCriterion, EligibilityExtraction
from app.models.matching import (
    CriterionMatchingResult,
    MatchingRun,
    PatientMatchingResult,
)
from app.models.prescreening import (
    PrescreeningAssessment,
    PrescreeningQuestionnaire,
    PrescreeningResponse,
)
from app.models.recruitment import RecruitmentTrackingRecord
from app.models.study_intelligence import (
    DiversityAnalysis,
    ProtocolComplexityAnalysis,
    RecruitmentFeasibilityAnalysis,
    SiteReadinessAssessment,
    SiteReadinessProfile,
)
from app.models.synthetic import SyntheticCohort, SyntheticPatientProfile
from app.models.trial import Trial


RULE_VERSION = "1.0"
LATEST_SOURCE_RULE = "Latest matching run by run_timestamp and ID for the NCT ID."


class RecruitmentOperationsError(ValueError):
    code = "recruitment_operations_validation_failed"


class TrialNotFoundError(RecruitmentOperationsError):
    code = "trial_not_found"


class RecordNotFoundError(RecruitmentOperationsError):
    code = "record_not_found"


class InvalidTransitionError(RecruitmentOperationsError):
    code = "invalid_transition"


class RecruitmentOperationsContextService:
    def __init__(self, db: Session):
        self.db = db

    def trial(self, nct_id: str) -> Trial:
        trial = (
            self.db.query(Trial)
            .filter(Trial.nct_id == nct_id.upper())
            .one_or_none()
        )
        if trial is None:
            raise TrialNotFoundError("The requested trial was not found.")
        return trial

    def latest_run(self, trial_id: int) -> MatchingRun | None:
        return (
            self.db.query(MatchingRun)
            .options(
                selectinload(MatchingRun.extraction).selectinload(
                    EligibilityExtraction.criteria
                ),
                selectinload(MatchingRun.patient_results).selectinload(
                    PatientMatchingResult.criterion_results
                ),
            )
            .populate_existing()
            .filter(MatchingRun.trial_id == trial_id)
            .order_by(MatchingRun.run_timestamp.desc(), MatchingRun.id.desc())
            .first()
        )

    def context(self, nct_id: str) -> dict[str, Any]:
        trial = self.trial(nct_id)
        run = self.latest_run(trial.id)
        patients = list(run.patient_results) if run else []
        cohort_ids = sorted(
            {item.synthetic_patient.cohort_id for item in patients}
        )
        cohorts = (
            self.db.query(SyntheticCohort)
            .filter(SyntheticCohort.cohort_id.in_(cohort_ids))
            .all()
            if cohort_ids
            else []
        )
        questionnaires = self._questionnaires(run.id) if run else []
        assessments = self._assessments([item.id for item in questionnaires])
        recruitment = self._recruitment(run.id) if run else []
        warnings = self._source_warnings(
            run, cohorts, questionnaires, assessments, recruitment
        )
        return {
            "trial": trial,
            "run": run,
            "patients": patients,
            "cohorts": cohorts,
            "questionnaires": questionnaires,
            "assessments": assessments,
            "recruitment": recruitment,
            "warnings": warnings,
        }

    def workspace(self, nct_id: str) -> dict[str, Any]:
        context = self.context(nct_id)
        trial: Trial = context["trial"]
        run: MatchingRun | None = context["run"]
        patients: list[PatientMatchingResult] = context["patients"]
        cohorts: list[SyntheticCohort] = context["cohorts"]
        patient_counts = Counter(item.overall_classification for item in patients)
        cohort_count = (
            sum(cohort.generated_patient_count for cohort in cohorts)
            if cohorts
            else 0
        )
        workflow_counts = Counter(item.current_status for item in context["recruitment"])
        site = self.site_summary(trial.id)
        diversity = self._latest_analysis(DiversityAnalysis, trial.id)
        feasibility = self._latest_analysis(RecruitmentFeasibilityAnalysis, trial.id)
        protocol = self._latest_analysis(ProtocolComplexityAnalysis, trial.id)
        return {
            "nct_id": trial.nct_id,
            "scope_rule": LATEST_SOURCE_RULE,
            "generated_at": self._now_iso(),
            "study": {
                "nct_id": trial.nct_id,
                "title": trial.brief_title or trial.official_title,
                "status": trial.recruitment_status,
                "phase": trial.study_phase,
                "study_type": trial.study_type,
                "conditions": trial.conditions,
                "sponsor": self._sponsor(trial),
                "recruitment_status": trial.recruitment_status,
                "last_update_date": (
                    trial.last_update_date.isoformat()
                    if trial.last_update_date
                    else None
                ),
                "trial_record_id": trial.id,
            },
            "synthetic_cohort": {
                "cohort_ids": [item.cohort_id for item in cohorts],
                "record_count": cohort_count,
                "assessed": len({item.patient_id for item in patients}),
                "potential_matches": patient_counts["POTENTIAL_MATCH"],
                "not_matched": patient_counts["NOT_MATCHED"],
                "needs_review": patient_counts["NEEDS_REVIEW"],
                "not_yet_assessed": max(
                    cohort_count - len({item.patient_id for item in patients}), 0
                ),
                "availability": "AVAILABLE" if run and cohorts else "UNAVAILABLE",
            },
            "recruitment_workflow": {
                "mapping": {
                    "NOT_STARTED": "IDENTIFIED",
                    "PRE_SCREENING": [
                        "INVITED_SIMULATED",
                        "PRE_SCREENING_PENDING",
                        "PRE_SCREENING_COMPLETED",
                    ],
                    "UNDER_REVIEW": [
                        "RESEARCH_REVIEW_PENDING",
                        "RESEARCH_REVIEW_COMPLETED",
                    ],
                    "POTENTIALLY_SUITABLE": "No Module 5 status is equivalent.",
                    "NOT_SUITABLE": "NOT_PROCEEDING",
                    "ENROLLED_SIMULATED": "No Module 5 status is supported.",
                },
                "counts": dict(sorted(workflow_counts.items())),
            },
            "site_readiness": site,
            "module_6": {
                "diversity_analysis_id": diversity.id if diversity else None,
                "diversity_summary": diversity.summary if diversity else None,
                "feasibility_analysis_id": feasibility.id if feasibility else None,
                "feasibility_summary": (
                    feasibility.indicators if feasibility else None
                ),
                "protocol_complexity_analysis_id": protocol.id if protocol else None,
                "protocol_complexity_summary": (
                    {
                        "classification": protocol.classification,
                        "metrics": protocol.metrics,
                    }
                    if protocol
                    else None
                ),
            },
            "source_references": self._source_references(context),
            "data_quality_warnings": context["warnings"],
            "safety": {
                "synthetic_only": True,
                "simulated_workflow": True,
                "final_eligibility_decision": False,
                "automatic_enrollment": False,
                "patient_contact": False,
            },
        }

    def funnel(self, nct_id: str) -> dict[str, Any]:
        context = self.context(nct_id)
        run: MatchingRun | None = context["run"]
        patients: list[PatientMatchingResult] = context["patients"]
        questionnaires: list[PrescreeningQuestionnaire] = context["questionnaires"]
        assessments: list[PrescreeningAssessment] = context["assessments"]
        recruitment: list[RecruitmentTrackingRecord] = context["recruitment"]
        patient_ids = {item.patient_id for item in patients}
        completed_questionnaire_ids = {
            item.id for item in questionnaires if self._questionnaire_complete(item)
        }
        assessment_patient_ids = {
            item.questionnaire.synthetic_patient_id for item in assessments
        }
        review_patient_ids = {
            item.synthetic_patient_id
            for item in recruitment
            if item.current_status
            in {
                "RESEARCH_REVIEW_PENDING",
                "RESEARCH_REVIEW_COMPLETED",
            }
        }
        final_statuses = Counter(item.current_status for item in recruitment)
        cohort_count = sum(
            item.generated_patient_count for item in context["cohorts"]
        )
        stages = [
            self._stage(
                "synthetic_profiles_created",
                cohort_count,
                "synthetic_cohorts",
                [item.id for item in context["cohorts"]],
                denominator=None,
            ),
            self._stage(
                "profiles_assessed",
                len(patient_ids),
                "patient_matching_results",
                [item.id for item in patients],
                denominator=cohort_count,
            ),
            self._stage(
                "potential_matches",
                len(
                    {
                        item.patient_id
                        for item in patients
                        if item.overall_classification == "POTENTIAL_MATCH"
                    }
                ),
                "patient_matching_results",
                [
                    item.id
                    for item in patients
                    if item.overall_classification == "POTENTIAL_MATCH"
                ],
                denominator=len(patient_ids),
            ),
            self._stage(
                "questionnaires_generated",
                len({item.synthetic_patient_id for item in questionnaires}),
                "prescreening_questionnaires",
                [item.id for item in questionnaires],
                denominator=len(patient_ids),
            ),
            self._stage(
                "questionnaires_completed",
                len(
                    {
                        item.synthetic_patient_id
                        for item in questionnaires
                        if item.id in completed_questionnaire_ids
                    }
                ),
                "prescreening_questionnaires",
                list(sorted(completed_questionnaire_ids)),
                denominator=len(questionnaires),
            ),
            self._stage(
                "consistency_assessments_completed",
                len(assessment_patient_ids),
                "prescreening_assessments",
                [item.id for item in assessments],
                denominator=len(questionnaires),
            ),
            self._stage(
                "human_review",
                len(review_patient_ids),
                "recruitment_tracking_records",
                [
                    item.id
                    for item in recruitment
                    if item.synthetic_patient_id in review_patient_ids
                ],
                denominator=len(recruitment),
            ),
            self._stage(
                "final_simulated_workflow_status",
                len({item.synthetic_patient_id for item in recruitment}),
                "recruitment_tracking_records",
                [item.id for item in recruitment],
                denominator=len(assessment_patient_ids),
                details=dict(sorted(final_statuses.items())),
            ),
        ]
        return {
            "nct_id": nct_id.upper(),
            "generated_at": self._now_iso(),
            "selection_rule": LATEST_SOURCE_RULE,
            "matching_run_id": run.id if run else None,
            "stages": stages,
            "missing_stages": [
                item["name"]
                for item in stages
                if item["availability"] == "UNKNOWN"
            ],
            "counting_method": (
                "Distinct synthetic patient IDs are counted for patient stages; "
                "questionnaire and assessment stage counts use distinct records and "
                "latest questionnaire versions for the selected matching run."
            ),
            "source_ids": self._source_references(context),
            "data_quality_warnings": context["warnings"],
        }

    def criterion_difficulty(self, nct_id: str) -> dict[str, Any]:
        context = self.context(nct_id)
        run: MatchingRun | None = context["run"]
        results = [
            criterion_result
            for patient in context["patients"]
            for criterion_result in patient.criterion_results
        ]
        grouped: dict[int, list[CriterionMatchingResult]] = {}
        for result in results:
            grouped.setdefault(result.criterion_id, []).append(result)
        items = []
        for criterion_id in sorted(grouped):
            values = grouped[criterion_id]
            outcome = Counter(item.criterion_status for item in values)
            missing = [
                item
                for item in values
                if item.criterion_status in {"UNKNOWN", "NEEDS_REVIEW"}
                and (
                    item.patient_value is None
                    or "missing" in (item.explanation + " " + (item.review_reason or "")).lower()
                )
            ]
            technical_reasons = sorted(
                {
                    item.review_reason
                    or item.evaluation_method
                    for item in values
                    if item.criterion_status in {"UNKNOWN", "NEEDS_REVIEW"}
                }
            )
            items.append(
                {
                    "criterion_id": criterion_id,
                    "original_text": values[0].original_text,
                    "category": values[0].clinical_category,
                    "criterion_type": values[0].criterion_type,
                    "total_evaluated_profiles": len(values),
                    "met_count": outcome["MET"],
                    "not_met_count": outcome["NOT_MET"],
                    "unknown_count": outcome["UNKNOWN"],
                    "needs_review_count": outcome["NEEDS_REVIEW"],
                    "missing_information_frequency": len(missing),
                    "evaluation_coverage": len(values)
                    / len(context["patients"])
                    if context["patients"]
                    else None,
                    "review_frequency": (
                        outcome["UNKNOWN"] + outcome["NEEDS_REVIEW"]
                    )
                    / len(values)
                    if values
                    else None,
                    "technical_difficulty_reasons": technical_reasons,
                    "evidence_record_ids": [item.id for item in values],
                    "clinical_importance_inference": False,
                }
            )
        return {
            "nct_id": nct_id.upper(),
            "matching_run_id": run.id if run else None,
            "items": items,
            "methodology": (
                "Saved criterion-level results from the latest matching run are "
                "aggregated without recalculating eligibility."
            ),
            "generated_at": self._now_iso(),
        }

    def site_summary(self, trial_id: int) -> dict[str, Any]:
        profiles = (
            self.db.query(SiteReadinessProfile)
            .filter(SiteReadinessProfile.trial_id == trial_id)
            .order_by(SiteReadinessProfile.id)
            .all()
        )
        assessments = (
            self.db.query(SiteReadinessAssessment)
            .filter(SiteReadinessAssessment.trial_id == trial_id)
            .order_by(SiteReadinessAssessment.created_at.desc())
            .all()
        )
        latest_profiles = list(
            self._latest_by(profiles, key=lambda item: item.site_key).values()
        )
        latest_assessments = list(
            self._latest_by(
                assessments, key=lambda item: item.site_profile_id
            ).values()
        )
        assessed_profiles = {item.site_profile_id for item in latest_assessments}
        return {
            "availability": "AVAILABLE" if profiles else "UNAVAILABLE",
            "site_profile_count": len(latest_profiles),
            "assessment_count": len(latest_assessments),
            "missing_assessment_count": len(latest_profiles) - len(
                {item.id for item in latest_profiles if item.id in assessed_profiles}
            ),
            "missing_information_count": sum(
                len(item.missing_information) for item in latest_assessments
            ),
            "site_profile_ids": [item.id for item in latest_profiles],
            "assessment_ids": [item.id for item in latest_assessments],
        }

    def _questionnaires(self, run_id: int) -> list[PrescreeningQuestionnaire]:
        records = (
            self.db.query(PrescreeningQuestionnaire)
            .options(
                selectinload(PrescreeningQuestionnaire.questions),
                selectinload(PrescreeningQuestionnaire.responses),
                selectinload(PrescreeningQuestionnaire.assessments).selectinload(
                    PrescreeningAssessment.results
                ),
            )
            .filter(PrescreeningQuestionnaire.matching_run_id == run_id)
            .order_by(PrescreeningQuestionnaire.id)
            .all()
        )
        return list(
            self._latest_by(
                records, key=lambda item: item.synthetic_patient_id
            ).values()
        )

    @staticmethod
    def _latest_by(items: list[Any], *, key: Any) -> dict[Any, Any]:
        latest: dict[Any, Any] = {}
        for item in items:
            item_key = key(item)
            if item_key not in latest or item.id > latest[item_key].id:
                latest[item_key] = item
        return latest

    def _assessments(
        self, questionnaire_ids: list[int]
    ) -> list[PrescreeningAssessment]:
        if not questionnaire_ids:
            return []
        records = (
            self.db.query(PrescreeningAssessment)
            .options(
                selectinload(PrescreeningAssessment.questionnaire),
                selectinload(PrescreeningAssessment.results),
            )
            .filter(PrescreeningAssessment.questionnaire_id.in_(questionnaire_ids))
            .all()
        )
        return list(
            self._latest_by(records, key=lambda item: item.questionnaire_id).values()
        )

    def _recruitment(self, run_id: int) -> list[RecruitmentTrackingRecord]:
        return (
            self.db.query(RecruitmentTrackingRecord)
            .filter(RecruitmentTrackingRecord.matching_run_id == run_id)
            .order_by(RecruitmentTrackingRecord.id)
            .all()
        )

    @staticmethod
    def _questionnaire_complete(
        questionnaire: PrescreeningQuestionnaire,
    ) -> bool:
        responses = {item.question_id: item for item in questionnaire.responses}
        acceptable = {"ANSWERED", "UNKNOWN", "NOT_APPLICABLE"}
        return all(
            not question.is_required
            or (
                question.id in responses
                and responses[question.id].response_status in acceptable
            )
            for question in questionnaire.questions
        )

    def _source_references(self, context: dict[str, Any]) -> dict[str, Any]:
        run = context["run"]
        trial_id = context["trial"].id
        diversity = self._latest_analysis(DiversityAnalysis, trial_id)
        feasibility = self._latest_analysis(
            RecruitmentFeasibilityAnalysis, trial_id
        )
        protocol = self._latest_analysis(ProtocolComplexityAnalysis, trial_id)
        return {
            "trial_id": context["trial"].id,
            "extraction_id": run.extraction_id if run else None,
            "extraction_version": run.extraction_version if run else None,
            "cohort_ids": [item.cohort_id for item in context["cohorts"]],
            "matching_run_ids": [run.id] if run else [],
            "patient_matching_result_ids": [
                item.id for item in context["patients"]
            ],
            "questionnaire_ids": [
                item.id for item in context["questionnaires"]
            ],
            "assessment_ids": [item.id for item in context["assessments"]],
            "recruitment_record_ids": [
                item.id for item in context["recruitment"]
            ],
            "site_assessment_ids": self.site_summary(context["trial"].id)[
                "assessment_ids"
            ],
            "diversity_analysis_id": diversity.id if diversity else None,
            "feasibility_analysis_id": feasibility.id if feasibility else None,
            "protocol_complexity_analysis_id": protocol.id if protocol else None,
        }

    @staticmethod
    def _source_warnings(
        run: MatchingRun | None,
        cohorts: list[SyntheticCohort],
        questionnaires: list[PrescreeningQuestionnaire],
        assessments: list[PrescreeningAssessment],
        recruitment: list[RecruitmentTrackingRecord],
    ) -> list[str]:
        warnings = []
        if run is None:
            warnings.append("No saved matching run is available for this study.")
        if run and not cohorts:
            warnings.append("Synthetic cohort source records are unavailable.")
        if run and not questionnaires:
            warnings.append("No pre-screening questionnaires are available.")
        if questionnaires and not assessments:
            warnings.append("No pre-screening assessments are available.")
        if assessments and not recruitment:
            warnings.append("No simulated recruitment records are available.")
        return warnings

    def _latest_analysis(self, model: Any, trial_id: int) -> Any | None:
        return (
            self.db.query(model)
            .filter(model.trial_id == trial_id)
            .order_by(model.created_at.desc(), model.id.desc())
            .first()
        )

    @staticmethod
    def _stage(
        name: str,
        count: int,
        source_type: str,
        source_ids: list[int],
        *,
        denominator: int | None,
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return {
            "name": name,
            "count": count,
            "availability": "AVAILABLE" if source_ids else "UNKNOWN",
            "source_record_type": source_type,
            "source_record_ids": source_ids,
            "denominator": denominator,
            "percentage": (
                round(count / denominator * 100, 2)
                if denominator and denominator > 0
                else None
            ),
            "details": details or {},
        }

    @staticmethod
    def _sponsor(trial: Trial) -> str | None:
        protocol = trial.original_raw_api_response.get("protocolSection", {})
        sponsor = protocol.get("sponsorCollaboratorsModule", {}).get("leadSponsor", {})
        return sponsor.get("name")

    @staticmethod
    def _now_iso() -> str:
        from datetime import datetime, timezone

        return datetime.now(timezone.utc).isoformat()
