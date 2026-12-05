from __future__ import annotations

from collections import Counter
from typing import Any

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.recruitment_operations import (
    RecruitmentAction,
    RecruitmentReviewQueueItem,
    RecruitmentSnapshotComparison,
    RecruitmentWorkspaceSnapshot,
)
from app.services.recruitment_operations_context_service import (
    RULE_VERSION,
    RecordNotFoundError,
    RecruitmentOperationsContextService,
    RecruitmentOperationsError,
)
from app.services.recruitment_operations_service import (
    BOTTLENECK_RULES_VERSION,
    RecruitmentOperationsService,
)


class SnapshotComparisonError(RecruitmentOperationsError):
    code = "invalid_snapshot_comparison"


class RecruitmentSnapshotService:
    def __init__(self, db: Session):
        self.db = db
        self.context_service = RecruitmentOperationsContextService(db)
        self.operations = RecruitmentOperationsService(db)

    def create_snapshot(
        self, nct_id: str, label: str | None = None
    ) -> RecruitmentWorkspaceSnapshot:
        context = self.context_service.context(nct_id)
        workspace = self.context_service.workspace(nct_id)
        funnel = self.context_service.funnel(nct_id)
        criterion_difficulty = self.context_service.criterion_difficulty(nct_id)
        analyses, _ = self.operations.list_bottleneck_analyses(
            nct_id, page=1, page_size=1
        )
        latest_analysis = analyses[0] if analyses else None
        queue_items = self.operations.synchronize_review_queue(nct_id)
        actions = (
            self.db.query(RecruitmentAction)
            .filter(RecruitmentAction.nct_id == nct_id.upper())
            .all()
        )
        source_references = dict(workspace["source_references"])
        source_references["bottleneck_analysis_ids"] = (
            [latest_analysis.id] if latest_analysis else []
        )
        source_references["bottleneck_result_ids"] = (
            [item.id for item in latest_analysis.results]
            if latest_analysis
            else []
        )
        source_references["review_queue_item_ids"] = [item.id for item in queue_items]
        source_references["action_ids"] = [item.id for item in actions]
        source_references["snapshot_label"] = label
        payload = {
            "workspace": workspace,
            "funnel": funnel,
            "criterion_difficulty": criterion_difficulty,
            "bottleneck_analysis": (
                self.analysis_payload(latest_analysis)
                if latest_analysis
                else {"availability": "UNAVAILABLE", "items": []}
            ),
            "review_queue_summary": self.queue_summary(queue_items),
            "action_summary": self.action_summary(actions),
            "methodology": {
                "immutable": True,
                "selection_rule": workspace["scope_rule"],
                "bottleneck_rules_version": BOTTLENECK_RULES_VERSION,
                "synthetic_and_simulated_only": True,
            },
        }
        try:
            snapshot = RecruitmentWorkspaceSnapshot(
                trial_id=context["trial"].id,
                nct_id=context["trial"].nct_id,
                rule_version=RULE_VERSION,
                source_references=source_references,
                payload=payload,
                synthetic_data_label="SYNTHETIC_AND_SIMULATED_DATA_ONLY",
            )
            self.db.add(snapshot)
            self.db.commit()
            self.db.refresh(snapshot)
            return snapshot
        except SQLAlchemyError:
            self.db.rollback()
            raise

    def list_snapshots(
        self, nct_id: str, page: int, page_size: int
    ) -> tuple[list[RecruitmentWorkspaceSnapshot], int]:
        self.context_service.trial(nct_id)
        query = self.db.query(RecruitmentWorkspaceSnapshot).filter(
            RecruitmentWorkspaceSnapshot.nct_id == nct_id.upper()
        )
        total = query.count()
        return (
            query.order_by(
                RecruitmentWorkspaceSnapshot.created_at.desc(),
                RecruitmentWorkspaceSnapshot.id.desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all(),
            total,
        )

    def get_snapshot(self, snapshot_id: int) -> RecruitmentWorkspaceSnapshot:
        snapshot = (
            self.db.query(RecruitmentWorkspaceSnapshot)
            .filter(RecruitmentWorkspaceSnapshot.id == snapshot_id)
            .one_or_none()
        )
        if snapshot is None:
            raise RecordNotFoundError("The recruitment snapshot was not found.")
        return snapshot

    def compare(
        self, previous_id: int, current_id: int
    ) -> RecruitmentSnapshotComparison:
        previous = self.get_snapshot(previous_id)
        current = self.get_snapshot(current_id)
        if previous.nct_id != current.nct_id:
            raise SnapshotComparisonError(
                "Snapshots from different studies cannot be compared."
            )
        if previous.created_at > current.created_at:
            raise SnapshotComparisonError(
                "The current snapshot must not predate the previous snapshot."
            )
        metrics = []
        for definition in self._comparison_definitions():
            before = self._nested_value(previous.payload, definition["path"])
            after = self._nested_value(current.payload, definition["path"])
            metrics.append(self._comparison_metric(definition["name"], before, after))
        previous_workflow = (
            previous.payload.get("workspace", {})
            .get("recruitment_workflow", {})
            .get("counts", {})
        )
        current_workflow = (
            current.payload.get("workspace", {})
            .get("recruitment_workflow", {})
            .get("counts", {})
        )
        for workflow_status in sorted(
            set(previous_workflow) | set(current_workflow)
        ):
            metrics.append(
                self._comparison_metric(
                    f"workflow_{workflow_status.lower()}",
                    previous_workflow.get(workflow_status, 0),
                    current_workflow.get(workflow_status, 0),
                )
            )
        previous_sources = previous.source_references
        current_sources = current.source_references
        limitations = [
            "Snapshot changes describe saved synthetic and simulated records; they do not prove recruitment performance improved.",
            "Snapshots can use different matching runs, source versions, cohorts, or optional analyses.",
        ]
        if (
            previous_sources.get("cohort_ids")
            != current_sources.get("cohort_ids")
            or previous_sources.get("extraction_version")
            != current_sources.get("extraction_version")
            or previous_sources.get("matching_run_ids")
            != current_sources.get("matching_run_ids")
        ):
            limitations.append(
                "Source scope differs between the snapshots; comparisons should be interpreted as descriptive only."
            )
        comparison = (
            self.db.query(RecruitmentSnapshotComparison)
            .filter(
                RecruitmentSnapshotComparison.previous_snapshot_id == previous_id,
                RecruitmentSnapshotComparison.current_snapshot_id == current_id,
            )
            .one_or_none()
        )
        if comparison is not None:
            return comparison
        try:
            comparison = RecruitmentSnapshotComparison(
                previous_snapshot_id=previous.id,
                current_snapshot_id=current.id,
                rule_version=RULE_VERSION,
                metrics=metrics,
                limitations=limitations,
            )
            self.db.add(comparison)
            self.db.commit()
            self.db.refresh(comparison)
            return comparison
        except IntegrityError:
            self.db.rollback()
            comparison = (
                self.db.query(RecruitmentSnapshotComparison)
                .filter(
                    RecruitmentSnapshotComparison.previous_snapshot_id
                    == previous_id,
                    RecruitmentSnapshotComparison.current_snapshot_id
                    == current_id,
                )
                .one()
            )
            return comparison
        except SQLAlchemyError:
            self.db.rollback()
            raise

    def report(self, nct_id: str) -> dict[str, Any]:
        workspace = self.context_service.workspace(nct_id)
        funnel = self.context_service.funnel(nct_id)
        difficulty = self.context_service.criterion_difficulty(nct_id)
        analyses, _ = self.operations.list_bottleneck_analyses(
            nct_id, page=1, page_size=1
        )
        queue = self.operations.synchronize_review_queue(nct_id)
        actions = (
            self.db.query(RecruitmentAction)
            .filter(
                RecruitmentAction.nct_id == nct_id.upper(),
                RecruitmentAction.status.in_(("OPEN", "IN_PROGRESS")),
            )
            .all()
        )
        latest = analyses[0] if analyses else None
        return {
            "nct_id": nct_id.upper(),
            "generated_at": workspace["generated_at"],
            "study_overview": workspace["study"],
            "synthetic_cohort_overview": workspace["synthetic_cohort"],
            "matching_outcome_distribution": {
                key: workspace["synthetic_cohort"][key]
                for key in (
                    "potential_matches",
                    "not_matched",
                    "needs_review",
                    "not_yet_assessed",
                )
            },
            "recruitment_funnel": funnel,
            "prescreening_status": self._prescreening_summary(funnel),
            "recruitment_workflow_distribution": workspace[
                "recruitment_workflow"
            ]["counts"],
            "eligibility_criterion_difficulty": difficulty["items"],
            "recruitment_bottlenecks": (
                self.analysis_payload(latest)["items"]
                if latest
                else []
            ),
            "human_review_workload": self.queue_summary(queue),
            "open_operational_actions": [
                {
                    "action_id": item.id,
                    "title": item.title,
                    "priority": item.priority,
                    "status": item.status,
                    "evidence_references": item.evidence_references,
                }
                for item in actions
            ],
            "site_readiness_summary": workspace["site_readiness"],
            "module_6_summary": workspace["module_6"],
            "data_quality_warnings": workspace["data_quality_warnings"],
            "source_references": {
                **workspace["source_references"],
                "bottleneck_analysis_id": latest.id if latest else None,
                "review_queue_item_ids": [item.id for item in queue],
                "open_action_ids": [item.id for item in actions],
            },
            "methodology_and_limitations": [
                workspace["scope_rule"],
                "All metrics use saved synthetic and simulated records.",
                "Matching is not independently recalculated.",
                "POTENTIAL_MATCH is not confirmed eligibility.",
                "Missing optional analyses are reported as unavailable rather than fabricated.",
                "No recruitment-performance or clinical-improvement conclusion is produced.",
            ],
        }

    @staticmethod
    def analysis_payload(analysis: Any) -> dict[str, Any]:
        return {
            "analysis_id": analysis.id,
            "matching_run_id": analysis.matching_run_id,
            "rules_version": analysis.rules_version,
            "configuration": analysis.configuration,
            "created_at": analysis.created_at.isoformat(),
            "items": [
                {
                    "bottleneck_id": item.id,
                    "nct_id": item.nct_id,
                    "category": item.category,
                    "description": item.description,
                    "severity": item.severity,
                    "evidence_count": item.evidence_count,
                    "supporting_record_ids": item.supporting_record_ids,
                    "criterion_ids": item.criterion_ids,
                    "source_module": item.source_module,
                    "detection_rule": item.detection_rule,
                    "suggested_human_action": item.suggested_human_action,
                    "limitations": item.limitations,
                    "generated_at": item.generated_at.isoformat(),
                }
                for item in analysis.results
            ],
        }

    @staticmethod
    def queue_summary(items: list[RecruitmentReviewQueueItem]) -> dict[str, Any]:
        status = Counter(item.review_status for item in items)
        priority = Counter(item.priority for item in items)
        return {
            "total": len(items),
            "by_review_status": dict(sorted(status.items())),
            "by_priority": dict(sorted(priority.items())),
        }

    @staticmethod
    def action_summary(items: list[RecruitmentAction]) -> dict[str, Any]:
        status = Counter(item.status for item in items)
        return {
            "total": len(items),
            "open": status["OPEN"],
            "in_progress": status["IN_PROGRESS"],
            "completed": status["COMPLETED"],
            "cancelled": status["CANCELLED"],
        }

    @staticmethod
    def _comparison_definitions() -> list[dict[str, Any]]:
        return [
            {"name": "assessed_profiles", "path": ["workspace", "synthetic_cohort", "assessed"]},
            {"name": "potential_matches", "path": ["workspace", "synthetic_cohort", "potential_matches"]},
            {"name": "not_matched", "path": ["workspace", "synthetic_cohort", "not_matched"]},
            {"name": "needs_review", "path": ["workspace", "synthetic_cohort", "needs_review"]},
            {"name": "questionnaires_completed", "path": ["funnel_stage", "questionnaires_completed"]},
            {"name": "bottleneck_count", "path": ["bottleneck_analysis", "items"]},
            {"name": "review_queue_count", "path": ["review_queue_summary", "total"]},
            {"name": "open_actions", "path": ["action_summary", "open"]},
            {"name": "completed_actions", "path": ["action_summary", "completed"]},
            {"name": "site_missing_information", "path": ["workspace", "site_readiness", "missing_information_count"]},
        ]

    @staticmethod
    def _nested_value(payload: dict[str, Any], path: list[str]) -> Any:
        if path[0] == "funnel_stage":
            stage = next(
                (
                    item
                    for item in payload["funnel"]["stages"]
                    if item["name"] == path[1]
                ),
                None,
            )
            return stage["count"] if stage else None
        value: Any = payload
        for part in path:
            if not isinstance(value, dict) or part not in value:
                return None
            value = value[part]
        return len(value) if path[-1] == "items" and isinstance(value, list) else value

    @staticmethod
    def _comparison_metric(name: str, previous: Any, current: Any) -> dict[str, Any]:
        comparable = isinstance(previous, (int, float)) and isinstance(
            current, (int, float)
        )
        change = current - previous if comparable else None
        percentage = (
            round(change / previous * 100, 2)
            if comparable and previous != 0
            else None
        )
        direction = (
            "increase"
            if comparable and change > 0
            else "decrease"
            if comparable and change < 0
            else "unchanged"
            if comparable
            else "unavailable"
        )
        return {
            "metric": name,
            "previous_value": previous,
            "current_value": current,
            "absolute_change": change,
            "percentage_change": percentage,
            "direction": direction,
        }

    @staticmethod
    def _prescreening_summary(funnel: dict[str, Any]) -> dict[str, Any]:
        stages = {item["name"]: item for item in funnel["stages"]}
        return {
            "questionnaires_generated": stages["questionnaires_generated"]["count"],
            "questionnaires_completed": stages["questionnaires_completed"]["count"],
            "assessments_completed": stages[
                "consistency_assessments_completed"
            ]["count"],
        }
