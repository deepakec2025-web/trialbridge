import pytest

from app.services.recruitment_dashboard_service import (
    DashboardFilterError,
    RecruitmentDashboardService,
)
from app.services.recruitment_tracking_service import RecruitmentTrackingService


def create_record(records):
    return RecruitmentTrackingService(records["db"]).create(
        records["questionnaire"].id,
        records["assessment"].id,
        None,
    )


def test_empty_dashboard_uses_stored_records(matching_records):
    summary = RecruitmentDashboardService(matching_records["db"]).summary()
    assert summary["identified"] == 0
    assert summary["questionnaires_pending"] == 0


def test_dashboard_counts_actual_record(module5_records):
    create_record(module5_records)
    summary = RecruitmentDashboardService(module5_records["db"]).summary()
    assert summary["identified"] == 1
    assert summary["assessments_requiring_review"] == 1


def test_dashboard_filters_by_trial(module5_records):
    create_record(module5_records)
    service = RecruitmentDashboardService(module5_records["db"])
    assert service.summary(nct_id="NCT12345678")["identified"] == 1
    assert service.summary(nct_id="NCT99999999")["identified"] == 0


def test_dashboard_filters_by_workflow_status(module5_records):
    record = create_record(module5_records)
    RecruitmentTrackingService(module5_records["db"]).transition(
        record.id, "INVITED_SIMULATED", None, None
    )
    summary = RecruitmentDashboardService(module5_records["db"]).summary(
        workflow_status="INVITED_SIMULATED"
    )
    assert summary["invitations_simulated"] == 1
    assert summary["identified"] == 0


def test_dashboard_filters_by_assessment_status(module5_records):
    create_record(module5_records)
    matching = RecruitmentDashboardService(module5_records["db"]).summary(
        assessment_status="INCOMPLETE_INFORMATION"
    )
    unrelated = RecruitmentDashboardService(module5_records["db"]).summary(
        assessment_status="POTENTIAL_DISCREPANCY"
    )
    assert matching["identified"] == 1
    assert unrelated["identified"] == 0


def test_dashboard_filters_by_cohort(module5_records):
    create_record(module5_records)
    summary = RecruitmentDashboardService(module5_records["db"]).summary(
        cohort_id=module5_records["cohort"].cohort_id
    )
    assert summary["identified"] == 1


def test_dashboard_rejects_invalid_dates(module5_records):
    with pytest.raises(DashboardFilterError):
        RecruitmentDashboardService(module5_records["db"]).summary(
            start_date=module5_records["assessment"].assessed_at.replace(year=2030),
            end_date=module5_records["assessment"].assessed_at.replace(year=2020),
        )


def test_dashboard_api_returns_simulation_warning(module5_client):
    client, records = module5_client
    client.post(
        "/api/recruitment/records",
        json={
            "questionnaire_id": records["questionnaire"].id,
            "assessment_id": records["assessment"].id,
        },
    )
    response = client.get("/api/recruitment/dashboard/trials/NCT12345678")
    assert response.status_code == 200
    assert response.json()["identified"] == 1
    assert "perform actual patient recruitment" in response.json()["disclaimer"]


def test_dashboard_counts_change_after_transition(module5_records):
    record = create_record(module5_records)
    service = RecruitmentDashboardService(module5_records["db"])
    assert service.summary()["identified"] == 1
    RecruitmentTrackingService(module5_records["db"]).transition(
        record.id, "NOT_PROCEEDING", None, "Simulation concluded"
    )
    summary = service.summary()
    assert summary["identified"] == 0
    assert summary["not_proceeding"] == 1
