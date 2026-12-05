from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.models.prescreening import (
    PrescreeningAssessment,
    PrescreeningAssessmentResult,
)
from app.models.recruitment import RecruitmentTrackingRecord


class DashboardFilterError(ValueError):
    code = "invalid_dashboard_filter"


class RecruitmentDashboardService:
    def __init__(self, db: Session):
        self.db = db

    def summary(
        self,
        *,
        nct_id: str | None = None,
        workflow_status: str | None = None,
        assessment_status: str | None = None,
        cohort_id: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> dict[str, Any]:
        if start_date and end_date and start_date > end_date:
            raise DashboardFilterError("start_date must not be after end_date.")
        records = self.db.query(RecruitmentTrackingRecord)
        if nct_id:
            records = records.filter(RecruitmentTrackingRecord.nct_id == nct_id.upper())
        if workflow_status:
            records = records.filter(
                RecruitmentTrackingRecord.current_status == workflow_status
            )
        if cohort_id:
            records = records.filter(RecruitmentTrackingRecord.cohort_id == cohort_id)
        if start_date:
            records = records.filter(RecruitmentTrackingRecord.created_at >= start_date)
        if end_date:
            records = records.filter(RecruitmentTrackingRecord.created_at <= end_date)
        record_list = records.all()
        assessment_ids = {item.assessment_id for item in record_list}
        assessment_results = (
            self.db.query(PrescreeningAssessmentResult)
            .filter(PrescreeningAssessmentResult.assessment_id.in_(assessment_ids))
            .all()
            if assessment_ids
            else []
        )
        if assessment_status:
            matching_assessment_ids = {
                item.assessment_id
                for item in assessment_results
                if item.assessment_status == assessment_status
            }
            record_list = [
                item for item in record_list if item.assessment_id in matching_assessment_ids
            ]
            assessment_ids = {item.assessment_id for item in record_list}
            assessment_results = [
                item for item in assessment_results if item.assessment_id in assessment_ids
            ]

        statuses = [item.current_status for item in record_list]
        return {
            "identified": statuses.count("IDENTIFIED"),
            "invitations_simulated": statuses.count("INVITED_SIMULATED"),
            "questionnaires_pending": statuses.count("PRE_SCREENING_PENDING"),
            "questionnaires_completed": statuses.count("PRE_SCREENING_COMPLETED"),
            "assessments_requiring_review": len(
                {
                    item.assessment_id
                    for item in assessment_results
                    if item.review_required
                }
            ),
            "potential_discrepancies": sum(
                item.assessment_status == "POTENTIAL_DISCREPANCY"
                for item in assessment_results
            ),
            "not_proceeding": statuses.count("NOT_PROCEEDING"),
            "withdrawn_from_simulation": statuses.count(
                "WITHDRAWN_FROM_SIMULATION"
            ),
            "filters": {
                "nct_id": nct_id.upper() if nct_id else None,
                "workflow_status": workflow_status,
                "assessment_status": assessment_status,
                "cohort_id": cohort_id,
                "start_date": start_date.isoformat() if start_date else None,
                "end_date": end_date.isoformat() if end_date else None,
            },
        }
