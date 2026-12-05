import pytest
from fastapi.testclient import TestClient

from app.db.database import get_db
from app.db.base import Base
from app.main import app
from app.models import RecruitmentAction, RecruitmentReviewQueueItem  # noqa: F401
from app.models.recruitment import RecruitmentTrackingRecord
from app.services.recruitment_operations_context_service import (
    RecruitmentOperationsContextService,
)
from app.services.recruitment_operations_service import (
    RecruitmentOperationsService,
)
from app.services.recruitment_snapshot_service import RecruitmentSnapshotService
from app.services.recruitment_tracking_service import RecruitmentTrackingService


@pytest.fixture
def module7_client(module5_records):
    db = module5_records["db"]

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        yield client, module5_records
    app.dependency_overrides.clear()


def _analyze(records, **overrides):
    config = {
        "unknown_min_count": 1,
        "needs_review_min_count": 1,
        "not_matched_min_count": 3,
        "high_workload_min_count": 1,
        "incomplete_questionnaire_min_count": 1,
        "missing_site_readiness_min_count": 1,
    }
    config.update(overrides)
    return RecruitmentOperationsService(records["db"]).analyze_bottlenecks(
        records["trial"].nct_id, config
    )


def test_workspace_uses_saved_latest_matching_run(module5_records):
    workspace = RecruitmentOperationsContextService(
        module5_records["db"]
    ).workspace("NCT12345678")

    assert workspace["synthetic_cohort"]["assessed"] == 1
    assert workspace["synthetic_cohort"]["not_yet_assessed"] == 1
    assert workspace["source_references"]["matching_run_ids"] == [
        module5_records["run"].id
    ]
    assert workspace["source_references"]["questionnaire_ids"] == [
        module5_records["questionnaire"].id
    ]
    assert workspace["safety"]["final_eligibility_decision"] is False


def test_workspace_without_matching_run_is_partial(matching_records):
    workspace = RecruitmentOperationsContextService(
        matching_records["db"]
    ).workspace("NCT12345678")

    assert workspace["synthetic_cohort"]["availability"] == "UNAVAILABLE"
    assert workspace["synthetic_cohort"]["assessed"] == 0
    assert "No saved matching run" in workspace["data_quality_warnings"][0]


def test_workspace_rejects_missing_study(db_session):
    with pytest.raises(Exception) as exc:
        RecruitmentOperationsContextService(db_session[0]).workspace("NCT99999999")
    assert exc.value.code == "trial_not_found"


def test_funnel_deduplicates_and_does_not_calculate_zero_rates(module5_records):
    funnel = RecruitmentOperationsContextService(
        module5_records["db"]
    ).funnel("NCT12345678")
    stages = {item["name"]: item for item in funnel["stages"]}

    assert stages["profiles_assessed"]["count"] == 1
    assert stages["questionnaires_generated"]["count"] == 1
    assert stages["questionnaires_completed"]["count"] == 0
    assert stages["human_review"]["percentage"] is None
    assert funnel["source_ids"]["questionnaire_ids"] == [
        module5_records["questionnaire"].id
    ]


def test_bottleneck_analysis_is_evidence_linked_and_configurable(module5_records):
    analysis = _analyze(module5_records)

    assert analysis.matching_run_id == module5_records["run"].id
    assert analysis.results
    assert all(item.evidence_count == len(set(item.supporting_record_ids)) for item in analysis.results)
    assert all(item.detection_rule for item in analysis.results)
    assert any(item.category == "INCOMPLETE_PRESCREENING" for item in analysis.results)
    limited = _analyze(module5_records, incomplete_questionnaire_min_count=1000)
    assert not any(
        item.category == "INCOMPLETE_PRESCREENING" for item in limited.results
    )


def test_bottleneck_analysis_can_return_no_results(module5_records):
    analysis = _analyze(
        module5_records,
        unknown_min_count=1000,
        needs_review_min_count=1000,
        not_matched_min_count=1000,
        high_workload_min_count=1000,
        incomplete_questionnaire_min_count=1000,
        missing_site_readiness_min_count=1000,
    )
    categories = {item.category for item in analysis.results}
    assert "INCOMPLETE_PRESCREENING" not in categories
    assert "HUMAN_REVIEW_WORKLOAD" not in categories


def test_criterion_difficulty_preserves_saved_outcomes(module5_records):
    difficulty = RecruitmentOperationsContextService(
        module5_records["db"]
    ).criterion_difficulty("NCT12345678")

    assert difficulty["matching_run_id"] == module5_records["run"].id
    assert sum(item["total_evaluated_profiles"] for item in difficulty["items"]) == 3
    assert all(item["clinical_importance_inference"] is False for item in difficulty["items"])
    assert all(
        {
            "met_count",
            "not_met_count",
            "unknown_count",
            "needs_review_count",
        }.issubset(item)
        for item in difficulty["items"]
    )


def test_review_queue_prevents_duplicates_and_preserves_history(module5_records):
    service = RecruitmentOperationsService(module5_records["db"])
    _analyze(module5_records)
    first = service.synchronize_review_queue("NCT12345678")
    second = service.synchronize_review_queue("NCT12345678")

    assert [item.id for item in first] == [item.id for item in second]
    assert first
    item = first[0]
    history = service.add_queue_note(item.id, "Review synthetic evidence only.")
    updated = service.update_queue_status(
        item.id, "FURTHER_INVESTIGATION", "More synthetic information is needed."
    )
    refreshed = service.get_queue_item(item.id)

    assert history.queue_item_id == item.id
    assert updated.review_status == "FURTHER_INVESTIGATION"
    assert len(refreshed.history) >= 3


def test_review_queue_rejects_invalid_transition(module5_records):
    service = RecruitmentOperationsService(module5_records["db"])
    item = service.synchronize_review_queue("NCT12345678")[0]
    with pytest.raises(Exception) as exc:
        service.update_queue_status(item.id, "OPEN", None)
    assert exc.value.code == "invalid_transition"


def test_review_queue_rejects_contact_information(module5_records):
    item = RecruitmentOperationsService(
        module5_records["db"]
    ).synchronize_review_queue("NCT12345678")[0]
    with pytest.raises(ValueError):
        RecruitmentOperationsService(module5_records["db"]).add_queue_note(
            item.id, "Send email to person@example.com"
        )


def test_action_state_machine_audits_completion_only(module5_records):
    record = RecruitmentTrackingService(module5_records["db"]).create(
        module5_records["questionnaire"].id,
        module5_records["assessment"].id,
        None,
    )
    original_status = record.current_status
    service = RecruitmentOperationsService(module5_records["db"])
    action = service.create_action(
        {
            "nct_id": "NCT12345678",
            "bottleneck_result_id": None,
            "queue_item_id": None,
            "title": "Review synthetic cohort",
            "description": "Validate whether synthetic fields cover the exercise.",
            "priority": "MEDIUM",
            "assigned_reviewer": None,
            "due_date": None,
            "evidence_references": [
                {"type": "questionnaire", "id": module5_records["questionnaire"].id}
            ],
        }
    )
    action = service.update_action_status(action.id, "IN_PROGRESS", "Started.")
    action = service.update_action_status(action.id, "COMPLETED", "Reviewed.")

    assert action.completion_date is not None
    assert [item.new_status for item in action.history] == [
        "OPEN",
        "IN_PROGRESS",
        "COMPLETED",
    ]
    assert (
        module5_records["db"]
        .query(RecruitmentTrackingRecord)
        .filter(RecruitmentTrackingRecord.id == record.id)
        .one()
        .current_status
        == original_status
    )
    with pytest.raises(Exception):
        service.update_action_status(action.id, "OPEN", None)


def test_snapshot_is_append_only_and_comparable(module5_records):
    _analyze(module5_records)
    service = RecruitmentSnapshotService(module5_records["db"])
    first = service.create_snapshot("NCT12345678", "first")
    second = service.create_snapshot("NCT12345678", "second")
    comparison = service.compare(first.id, second.id)

    assert first.id != second.id
    assert (
        first.payload["workspace"]["synthetic_cohort"]
        == second.payload["workspace"]["synthetic_cohort"]
    )
    assert first.payload["funnel"]["generated_at"] != second.payload["funnel"][
        "generated_at"
    ]
    assert first.source_references["snapshot_label"] == "first"
    assert any(item["direction"] == "unchanged" for item in comparison.metrics)
    assert all(
        item["percentage_change"] is None
        for item in comparison.metrics
        if item["previous_value"] == 0
    )
    assert any("do not prove" in item for item in comparison.limitations)
    assert service.compare(first.id, second.id).id == comparison.id


def test_snapshot_compare_api_returns_saved_comparison(module7_client):
    client, _ = module7_client
    first = client.post(
        "/api/recruitment-operations/studies/NCT12345678/snapshots",
        json={"label": "first"},
    ).json()["data"]["id"]
    second = client.post(
        "/api/recruitment-operations/studies/NCT12345678/snapshots",
        json={"label": "second"},
    ).json()["data"]["id"]
    response = client.post(
        "/api/recruitment-operations/snapshots/compare",
        json={
            "previous_snapshot_id": first,
            "current_snapshot_id": second,
        },
    )
    assert response.status_code == 201
    assert response.json()["data"]["previous_snapshot_id"] == first
    assert response.json()["data"]["current_snapshot_id"] == second


def test_report_contains_partial_and_source_information(module5_records):
    report = RecruitmentSnapshotService(module5_records["db"]).report(
        "NCT12345678"
    )

    assert report["study_overview"]["nct_id"] == "NCT12345678"
    assert report["eligibility_criterion_difficulty"]
    assert report["data_quality_warnings"]
    assert report["source_references"]["matching_run_ids"] == [
        module5_records["run"].id
    ]
    assert "Matching is not independently recalculated." in report[
        "methodology_and_limitations"
    ]


def test_module7_api_health_workspace_report_and_validation(module7_client):
    client, records = module7_client

    health = client.get("/api/recruitment-operations/health")
    workspace = client.get(
        "/api/recruitment-operations/studies/NCT12345678/workspace"
    )
    report = client.get(
        "/api/recruitment-operations/studies/NCT12345678/report"
    )
    missing = client.get(
        "/api/recruitment-operations/studies/NCT99999999/workspace"
    )
    invalid = client.get(
        "/api/recruitment-operations/studies/not-an-nct/workspace"
    )

    assert health.status_code == 200
    assert health.json()["synthetic_patient_data_only"] is True
    assert workspace.json()["data"]["nct_id"] == records["trial"].nct_id
    assert report.status_code == 200
    assert missing.status_code == 404
    assert invalid.status_code == 400


def test_all_module7_routes_are_in_openapi_and_models_initialize(module7_client):
    client, _ = module7_client
    schema = client.get("/openapi.json").json()
    expected_suffixes = {
        "/workspace",
        "/funnel",
        "/bottlenecks/analyze",
        "/criterion-difficulty",
        "/review-queue",
        "/actions",
        "/snapshots",
        "/report",
        "/health",
    }
    paths = {
        path
        for path in schema["paths"]
        if path.startswith("/api/recruitment-operations")
    }
    assert all(
        any(path.endswith(suffix) or suffix in path for path in paths)
        for suffix in expected_suffixes
    )
    tables = {
        "recruitment_workspace_snapshots",
        "recruitment_bottleneck_analyses",
        "recruitment_bottleneck_results",
        "recruitment_review_queue_items",
        "recruitment_review_history",
        "recruitment_actions",
        "recruitment_action_history",
        "recruitment_snapshot_comparisons",
    }
    assert tables.issubset(Base.metadata.tables)
