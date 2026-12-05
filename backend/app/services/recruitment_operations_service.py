from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.models.prescreening import (
    PrescreeningAssessmentResult,
    PrescreeningQuestionnaire,
)
from app.models.recruitment_operations import (
    RecruitmentAction,
    RecruitmentActionHistory,
    RecruitmentBottleneckAnalysis,
    RecruitmentBottleneckResult,
    RecruitmentReviewHistory,
    RecruitmentReviewQueueItem,
)
from app.models.study_intelligence import SiteReadinessProfile
from app.models.trial import utc_now
from app.services.recruitment_operations_context_service import (
    InvalidTransitionError,
    RecordNotFoundError,
    RecruitmentOperationsContextService,
    RecruitmentOperationsError,
)
from app.services.recruitment_tracking_service import (
    SYSTEM_ACTOR,
    validate_reviewer_note,
)


BOTTLENECK_RULES_VERSION = "1.0"
ACTION_TRANSITIONS = {
    "OPEN": {"IN_PROGRESS", "CANCELLED"},
    "IN_PROGRESS": {"COMPLETED", "CANCELLED"},
    "COMPLETED": set(),
    "CANCELLED": set(),
}
REVIEW_TRANSITIONS = {
    "OPEN": {"REVIEWED", "FURTHER_INVESTIGATION"},
    "REVIEWED": {"FURTHER_INVESTIGATION"},
    "FURTHER_INVESTIGATION": {"REVIEWED"},
}


class RecruitmentOperationsService:
    def __init__(self, db: Session):
        self.db = db
        self.context_service = RecruitmentOperationsContextService(db)

    def analyze_bottlenecks(
        self, nct_id: str, configuration: dict[str, int]
    ) -> RecruitmentBottleneckAnalysis:
        context = self.context_service.context(nct_id)
        trial = context["trial"]
        definitions = self._bottleneck_definitions(context, configuration)
        try:
            analysis = RecruitmentBottleneckAnalysis(
                trial_id=trial.id,
                nct_id=trial.nct_id,
                matching_run_id=context["run"].id if context["run"] else None,
                rules_version=BOTTLENECK_RULES_VERSION,
                configuration=configuration,
                source_scope=self.context_service._source_references(context),
            )
            for definition in definitions:
                analysis.results.append(
                    RecruitmentBottleneckResult(
                        nct_id=trial.nct_id,
                        **definition,
                    )
                )
            self.db.add(analysis)
            self.db.commit()
            self.db.refresh(analysis)
            self.synchronize_review_queue(trial.nct_id)
            return self.get_bottleneck_analysis(analysis.id)
        except SQLAlchemyError:
            self.db.rollback()
            raise

    def get_bottleneck_analysis(
        self, analysis_id: int
    ) -> RecruitmentBottleneckAnalysis:
        record = (
            self.db.query(RecruitmentBottleneckAnalysis)
            .options(selectinload(RecruitmentBottleneckAnalysis.results))
            .filter(RecruitmentBottleneckAnalysis.id == analysis_id)
            .one_or_none()
        )
        if record is None:
            raise RecordNotFoundError("The bottleneck analysis was not found.")
        return record

    def list_bottleneck_analyses(
        self, nct_id: str, page: int, page_size: int
    ) -> tuple[list[RecruitmentBottleneckAnalysis], int]:
        self.context_service.trial(nct_id)
        query = (
            self.db.query(RecruitmentBottleneckAnalysis)
            .options(selectinload(RecruitmentBottleneckAnalysis.results))
            .filter(RecruitmentBottleneckAnalysis.nct_id == nct_id.upper())
        )
        total = query.count()
        return (
            query.order_by(RecruitmentBottleneckAnalysis.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all(),
            total,
        )

    def get_bottleneck(self, bottleneck_id: int) -> RecruitmentBottleneckResult:
        record = (
            self.db.query(RecruitmentBottleneckResult)
            .filter(RecruitmentBottleneckResult.id == bottleneck_id)
            .one_or_none()
        )
        if record is None:
            raise RecordNotFoundError("The bottleneck result was not found.")
        return record

    def synchronize_review_queue(self, nct_id: str) -> list[RecruitmentReviewQueueItem]:
        context = self.context_service.context(nct_id)
        candidates = self._queue_candidates(context)
        created = False
        for candidate in candidates:
            existing = (
                self.db.query(RecruitmentReviewQueueItem)
                .filter(
                    RecruitmentReviewQueueItem.nct_id == candidate["nct_id"],
                    RecruitmentReviewQueueItem.item_category
                    == candidate["item_category"],
                    RecruitmentReviewQueueItem.source_record_type
                    == candidate["source_record_type"],
                    RecruitmentReviewQueueItem.source_record_id
                    == candidate["source_record_id"],
                )
                .one_or_none()
            )
            if existing is None:
                item = RecruitmentReviewQueueItem(**candidate)
                item.history.append(
                    RecruitmentReviewHistory(
                        previous_status=None,
                        new_status="OPEN",
                        note="Queue item created from saved source evidence.",
                        actor=SYSTEM_ACTOR,
                    )
                )
                self.db.add(item)
                created = True
        try:
            if created:
                self.db.commit()
        except SQLAlchemyError:
            self.db.rollback()
            raise
        return (
            self.db.query(RecruitmentReviewQueueItem)
            .filter(RecruitmentReviewQueueItem.nct_id == nct_id.upper())
            .order_by(
                RecruitmentReviewQueueItem.review_status,
                RecruitmentReviewQueueItem.priority,
                RecruitmentReviewQueueItem.id,
            )
            .all()
        )

    def list_review_queue(
        self,
        *,
        nct_id: str | None,
        review_status: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[RecruitmentReviewQueueItem], int]:
        if nct_id:
            self.synchronize_review_queue(nct_id)
        query = self.db.query(RecruitmentReviewQueueItem)
        if nct_id:
            query = query.filter(
                RecruitmentReviewQueueItem.nct_id == nct_id.upper()
            )
        if review_status:
            query = query.filter(
                RecruitmentReviewQueueItem.review_status == review_status
            )
        total = query.count()
        return (
            query.order_by(
                RecruitmentReviewQueueItem.review_status,
                RecruitmentReviewQueueItem.id.desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all(),
            total,
        )

    def get_queue_item(self, item_id: int) -> RecruitmentReviewQueueItem:
        record = (
            self.db.query(RecruitmentReviewQueueItem)
            .options(selectinload(RecruitmentReviewQueueItem.history))
            .populate_existing()
            .filter(RecruitmentReviewQueueItem.id == item_id)
            .one_or_none()
        )
        if record is None:
            raise RecordNotFoundError("The review queue item was not found.")
        return record

    def update_queue_status(
        self, item_id: int, new_status: str, note: str | None
    ) -> RecruitmentReviewQueueItem:
        validate_reviewer_note(note)
        item = self.get_queue_item(item_id)
        if new_status not in REVIEW_TRANSITIONS[item.review_status]:
            raise InvalidTransitionError(
                f"The review transition from {item.review_status} to "
                f"{new_status} is not permitted."
            )
        try:
            previous = item.review_status
            item.review_status = new_status
            item.review_notes = note
            item.updated_at = utc_now()
            item.history.append(
                RecruitmentReviewHistory(
                    previous_status=previous,
                    new_status=new_status,
                    note=note,
                    actor=SYSTEM_ACTOR,
                )
            )
            self.db.commit()
            return self.get_queue_item(item.id)
        except SQLAlchemyError:
            self.db.rollback()
            raise

    def add_queue_note(
        self, item_id: int, note: str
    ) -> RecruitmentReviewHistory:
        validate_reviewer_note(note)
        item = self.get_queue_item(item_id)
        try:
            history = RecruitmentReviewHistory(
                queue_item_id=item.id,
                previous_status=item.review_status,
                new_status=item.review_status,
                note=note.strip(),
                actor=SYSTEM_ACTOR,
            )
            self.db.add(history)
            item.review_notes = note.strip()
            item.updated_at = utc_now()
            self.db.commit()
            self.db.refresh(history)
            return history
        except SQLAlchemyError:
            self.db.rollback()
            raise

    def create_action(self, values: dict[str, Any]) -> RecruitmentAction:
        trial = self.context_service.trial(values["nct_id"])
        if values.get("bottleneck_result_id"):
            bottleneck = self.get_bottleneck(values["bottleneck_result_id"])
            if bottleneck.nct_id != trial.nct_id:
                raise RecruitmentOperationsError(
                    "The bottleneck and action must belong to the same study."
                )
        if values.get("queue_item_id"):
            queue_item = self.get_queue_item(values["queue_item_id"])
            if queue_item.nct_id != trial.nct_id:
                raise RecruitmentOperationsError(
                    "The queue item and action must belong to the same study."
                )
        assigned = values.pop("assigned_reviewer", None)
        try:
            action = RecruitmentAction(
                trial_id=trial.id,
                **values,
                assigned_reviewer=assigned,
            )
            action.history.append(
                RecruitmentActionHistory(
                    previous_status=None,
                    new_status="OPEN",
                    note="Operational action created.",
                    actor=SYSTEM_ACTOR,
                )
            )
            self.db.add(action)
            self.db.commit()
            return self.get_action(action.id)
        except SQLAlchemyError:
            self.db.rollback()
            raise

    def list_actions(
        self,
        *,
        nct_id: str | None,
        status: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[RecruitmentAction], int]:
        query = self.db.query(RecruitmentAction)
        if nct_id:
            self.context_service.trial(nct_id)
            query = query.filter(RecruitmentAction.nct_id == nct_id.upper())
        if status:
            query = query.filter(RecruitmentAction.status == status)
        total = query.count()
        return (
            query.order_by(RecruitmentAction.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all(),
            total,
        )

    def get_action(self, action_id: int) -> RecruitmentAction:
        action = (
            self.db.query(RecruitmentAction)
            .options(selectinload(RecruitmentAction.history))
            .populate_existing()
            .filter(RecruitmentAction.id == action_id)
            .one_or_none()
        )
        if action is None:
            raise RecordNotFoundError("The recruitment action was not found.")
        return action

    def update_action_status(
        self, action_id: int, new_status: str, note: str | None
    ) -> RecruitmentAction:
        validate_reviewer_note(note)
        action = self.get_action(action_id)
        if new_status not in ACTION_TRANSITIONS[action.status]:
            raise InvalidTransitionError(
                f"The action transition from {action.status} to {new_status} "
                "is not permitted."
            )
        try:
            previous = action.status
            action.status = new_status
            action.updated_at = utc_now()
            if new_status == "COMPLETED":
                action.completion_date = utc_now()
            action.history.append(
                RecruitmentActionHistory(
                    previous_status=previous,
                    new_status=new_status,
                    note=note,
                    actor=SYSTEM_ACTOR,
                )
            )
            self.db.commit()
            return self.get_action(action.id)
        except SQLAlchemyError:
            self.db.rollback()
            raise

    def _bottleneck_definitions(
        self, context: dict[str, Any], config: dict[str, int]
    ) -> list[dict[str, Any]]:
        patients = context["patients"]
        criteria = [
            item
            for patient in patients
            for item in patient.criterion_results
        ]
        definitions: list[dict[str, Any]] = []
        grouped = {
            status: [item for item in criteria if item.criterion_status == status]
            for status in ("UNKNOWN", "NEEDS_REVIEW")
        }
        for status, minimum_key, category in (
            ("UNKNOWN", "unknown_min_count", "MISSING_MATCHING_INFORMATION"),
            ("NEEDS_REVIEW", "needs_review_min_count", "HUMAN_REVIEW_WORKLOAD"),
        ):
            records = grouped[status]
            if len(records) >= config[minimum_key]:
                definitions.append(
                    self._bottleneck(
                        bottleneck_key=f"criterion_{status.lower()}",
                        category=category,
                        description=(
                            f"{len(records)} saved criterion-level results are "
                            f"{status} in the selected matching run."
                        ),
                        evidence=[item.id for item in records],
                        criteria=list(
                            sorted({item.criterion_id for item in records})
                        ),
                        source_module="Module 4",
                        rule=f"{status} count >= {config[minimum_key]}",
                        action=(
                            "Review whether the synthetic profile information and "
                            "documented criterion extraction are sufficient."
                        ),
                    )
                )
        not_matched = [
            item
            for item in patients
            if item.overall_classification == "NOT_MATCHED"
        ]
        if len(not_matched) >= config["not_matched_min_count"]:
            definitions.append(
                self._bottleneck(
                    bottleneck_key="not_matched",
                    category="NON_PROGRESSING_PROFILES",
                    description=(
                        f"{len(not_matched)} synthetic profiles have a saved "
                        "NOT_MATCHED classification."
                    ),
                    evidence=[item.id for item in not_matched],
                    criteria=list(
                        sorted(
                            {
                                criterion.criterion_id
                                for patient in not_matched
                                for criterion in patient.criterion_results
                                if criterion.criterion_status == "NOT_MET"
                            }
                        )
                    ),
                    source_module="Module 4",
                    rule=f"NOT_MATCHED count >= {config['not_matched_min_count']}",
                    action="Review the recorded reasons; do not alter matching rules to change results.",
                )
            )
        incomplete = [
            item
            for item in context["questionnaires"]
            if not self.context_service._questionnaire_complete(item)
        ]
        if len(incomplete) >= config["incomplete_questionnaire_min_count"]:
            definitions.append(
                self._bottleneck(
                    bottleneck_key="incomplete_questionnaires",
                    category="INCOMPLETE_PRESCREENING",
                    description=f"{len(incomplete)} questionnaires are incomplete.",
                    evidence=[item.id for item in incomplete],
                    criteria=[],
                    source_module="Module 5",
                    rule=(
                        "Incomplete questionnaire count >= "
                        f"{config['incomplete_questionnaire_min_count']}"
                    ),
                    action="Review missing or not-yet-answered simulated questionnaire items.",
                )
            )
        assessment_results = [
            result
            for assessment in context["assessments"]
            for result in assessment.results
            if result.review_required
        ]
        if assessment_results:
            definitions.append(
                self._bottleneck(
                    bottleneck_key="assessment_review",
                    category="ASSESSMENT_CONSISTENCY",
                    description=(
                        f"{len(assessment_results)} pre-screening assessment "
                        "results require review."
                    ),
                    evidence=[item.id for item in assessment_results],
                    criteria=list(
                        sorted({item.criterion_id for item in assessment_results})
                    ),
                    source_module="Module 5",
                    rule="Saved assessment review_required is true.",
                    action="Review the discrepancy or incomplete-information evidence.",
                )
            )
        pending = [
            item
            for item in context["recruitment"]
            if item.current_status
            in {"RESEARCH_REVIEW_PENDING", "PRE_SCREENING_PENDING"}
        ]
        if len(pending) >= config["high_workload_min_count"]:
            definitions.append(
                self._bottleneck(
                    bottleneck_key="review_workload",
                    category="REVIEW_WORKLOAD",
                    description=f"{len(pending)} workflow records are awaiting review work.",
                    evidence=[item.id for item in pending],
                    criteria=[],
                    source_module="Module 5",
                    rule=f"Pending workflow count >= {config['high_workload_min_count']}",
                    action="Prioritize the saved simulated review queue.",
                )
            )
        site = self.context_service.site_summary(context["trial"].id)
        missing_sites = site["missing_assessment_count"] + (
            1 if site["missing_information_count"] > 0 else 0
        )
        if missing_sites >= config["missing_site_readiness_min_count"]:
            definitions.append(
                self._bottleneck(
                    bottleneck_key="missing_site_readiness",
                    category="MISSING_SITE_READINESS",
                    description=(
                        f"{site['missing_assessment_count']} site profiles lack "
                        f"an assessment and {site['missing_information_count']} "
                        "readiness fields are missing."
                    ),
                    evidence=site["site_profile_ids"] + site["assessment_ids"],
                    criteria=[],
                    source_module="Module 6",
                    rule=(
                        "Missing site profiles/information count >= "
                        f"{config['missing_site_readiness_min_count']}"
                    ),
                    action="Review and complete site readiness information without making operational promises.",
                    limitations=[
                        "Missing fields are operational information gaps, not site performance conclusions."
                    ],
                )
            )
        unsupported = [
            item
            for item in criteria
            if item.evaluation_method == "human_review_required"
            or item.criterion_status == "NEEDS_REVIEW"
        ]
        if unsupported:
            definitions.append(
                self._bottleneck(
                    bottleneck_key="unsupported_criterion_logic",
                    category="CRITERION_EVALUATION_DIFFICULTY",
                    description=(
                        f"{len(unsupported)} saved results require human review "
                        "because the deterministic evaluator did not resolve them."
                    ),
                    evidence=[item.id for item in unsupported],
                    criteria=list(
                        sorted({item.criterion_id for item in unsupported})
                    ),
                    source_module="Module 4",
                    rule="Saved evaluation_method is human_review_required or status is NEEDS_REVIEW.",
                    action="Review technical evaluation support; do not infer that the criterion is clinically inappropriate.",
                )
            )
        return definitions

    @staticmethod
    def _bottleneck(
        *,
        bottleneck_key: str,
        category: str,
        description: str,
        evidence: list[int],
        criteria: list[int],
        source_module: str,
        rule: str,
        action: str,
        limitations: list[str] | None = None,
    ) -> dict[str, Any]:
        evidence_count = len(set(evidence))
        severity = "HIGH" if evidence_count >= 5 else "MODERATE" if evidence_count >= 2 else "LOW"
        return {
            "bottleneck_key": bottleneck_key,
            "category": category,
            "description": description,
            "severity": severity,
            "evidence_count": evidence_count,
            "supporting_record_ids": sorted(set(evidence)),
            "criterion_ids": criteria,
            "source_module": source_module,
            "detection_rule": rule,
            "suggested_human_action": action,
            "limitations": limitations
            or [
                "This prototype threshold is configurable and does not establish clinical significance or recruitment performance."
            ],
        }

    def _queue_candidates(self, context: dict[str, Any]) -> list[dict[str, Any]]:
        trial = context["trial"]
        candidates: list[dict[str, Any]] = []
        for patient in context["patients"]:
            if patient.overall_classification in {"NEEDS_REVIEW"}:
                candidates.append(
                    self._queue_candidate(
                        trial,
                        patient.patient_id,
                        "MATCHING_REVIEW",
                        "HIGH",
                        "Saved patient matching result requires human review.",
                        "PatientMatchingResult",
                        patient.id,
                        "Module 4",
                    )
                )
            elif patient.unknown_count > 0:
                candidates.append(
                    self._queue_candidate(
                        trial,
                        patient.patient_id,
                        "UNKNOWN_MATCHING_OUTCOME",
                        "MEDIUM",
                        "The saved matching result contains UNKNOWN criterion evaluations.",
                        "PatientMatchingResult",
                        patient.id,
                        "Module 4",
                    )
                )
        for questionnaire in context["questionnaires"]:
            if not self.context_service._questionnaire_complete(questionnaire):
                candidates.append(
                    self._queue_candidate(
                        trial,
                        questionnaire.synthetic_patient_id,
                        "INCOMPLETE_QUESTIONNAIRE",
                        "MEDIUM",
                        "The selected synthetic questionnaire has incomplete required responses.",
                        "PrescreeningQuestionnaire",
                        questionnaire.id,
                        "Module 5",
                    )
                )
        for assessment in context["assessments"]:
            if any(item.review_required for item in assessment.results):
                candidates.append(
                    self._queue_candidate(
                        trial,
                        assessment.questionnaire.synthetic_patient_id,
                        "ASSESSMENT_REVIEW",
                        "HIGH",
                        "The saved consistency assessment contains review-required results.",
                        "PrescreeningAssessment",
                        assessment.id,
                        "Module 5",
                    )
                )
        for record in context["recruitment"]:
            if record.current_status == "RESEARCH_REVIEW_PENDING":
                candidates.append(
                    self._queue_candidate(
                        trial,
                        record.synthetic_patient_id,
                        "RECRUITMENT_REVIEW",
                        "HIGH",
                        "The simulated workflow record is awaiting research review.",
                        "RecruitmentTrackingRecord",
                        record.id,
                        "Module 5",
                    )
                )
        latest_analysis = (
            self.db.query(RecruitmentBottleneckAnalysis)
            .options(selectinload(RecruitmentBottleneckAnalysis.results))
            .filter(RecruitmentBottleneckAnalysis.nct_id == trial.nct_id)
            .order_by(
                RecruitmentBottleneckAnalysis.created_at.desc(),
                RecruitmentBottleneckAnalysis.id.desc(),
            )
            .first()
        )
        for bottleneck in latest_analysis.results if latest_analysis else []:
            candidates.append(
                self._queue_candidate(
                    trial,
                    None,
                    "RECRUITMENT_BOTTLENECK",
                    self._queue_priority(bottleneck.severity),
                    bottleneck.description,
                    "RecruitmentBottleneckResult",
                    bottleneck.id,
                    "Module 7",
                )
            )
        profiles = (
            self.db.query(SiteReadinessProfile)
            .filter(SiteReadinessProfile.trial_id == trial.id)
            .order_by(SiteReadinessProfile.id)
            .all()
        )
        for profile in profiles:
            if not profile.assessments:
                candidates.append(
                    self._queue_candidate(
                        trial,
                        None,
                        "MISSING_SITE_READINESS",
                        "MEDIUM",
                        "The saved site profile has no readiness assessment.",
                        "SiteReadinessProfile",
                        profile.id,
                        "Module 6",
                    )
                )
        return candidates

    @staticmethod
    def _queue_candidate(
        trial: Any,
        synthetic_patient_id: str | None,
        category: str,
        priority: str,
        reason: str,
        record_type: str,
        record_id: int,
        module: str,
    ) -> dict[str, Any]:
        return {
            "trial_id": trial.id,
            "nct_id": trial.nct_id,
            "synthetic_patient_id": synthetic_patient_id,
            "item_category": category,
            "priority": priority,
            "reason": reason,
            "source_record_type": record_type,
            "source_record_id": record_id,
            "source_module": module,
            "review_status": "OPEN",
            "assigned_reviewer": None,
            "review_notes": None,
        }

    @staticmethod
    def _queue_priority(severity: str) -> str:
        return "HIGH" if severity == "HIGH" else "MEDIUM"
