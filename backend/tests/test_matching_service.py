from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.models.criteria import EligibilityExtraction
from app.models.matching import (
    CriterionMatchingResult,
    MatchingRun,
    PatientMatchingResult,
)
from app.models.synthetic import SyntheticPatientProfile
from app.services.matching_service import (
    ExtractionNotFoundError,
    MatchingRunNotFoundError,
    MatchingService,
    NoCriteriaError,
    PatientNotFoundError,
    TrialNotFoundError,
)


def start(records, patients=None):
    return MatchingService(records["db"]).run_matching(
        "NCT12345678",
        1,
        patients
        or [
            records["patients"][0].patient_id,
            records["patients"][1].patient_id,
        ],
    )


def test_matching_run_creation_and_multiple_patient_results(matching_records):
    run = start(matching_records)
    assert run.patient_count == 2
    assert len(run.patient_results) == 2
    assert run.criteria_count == 3


def test_criterion_results_are_persisted(matching_records):
    run = start(matching_records)
    assert matching_records["db"].query(CriterionMatchingResult).count() == 6
    assert all(item.explanation for patient in run.patient_results for item in patient.criterion_results)


def test_extraction_version_is_preserved(matching_records):
    run = start(matching_records)
    assert run.extraction_version == 1
    assert all(
        item.source_extraction_version == 1
        for patient in run.patient_results
        for item in patient.criterion_results
    )


def test_matching_counts_are_calculated_from_results(matching_records):
    run = start(matching_records)
    first, second = run.patient_results
    assert (first.met_count, first.unknown_count, first.needs_review_count) == (2, 0, 1)
    assert second.not_met_count == 1
    assert first.overall_classification == "NEEDS_REVIEW"
    assert second.overall_classification == "NOT_MATCHED"


def test_history_preserves_multiple_matching_runs(matching_records):
    first = start(matching_records)
    second = start(matching_records)
    assert second.id != first.id
    assert matching_records["db"].query(MatchingRun).count() == 2
    assert matching_records["db"].query(PatientMatchingResult).count() == 4


def test_run_retrieval_and_patient_result(matching_records):
    run = start(matching_records)
    retrieved = MatchingService(matching_records["db"]).get_run(run.id)
    _, patient_result = MatchingService(
        matching_records["db"]
    ).get_patient_result(run.id, matching_records["patients"][0].patient_id)
    assert retrieved.id == run.id
    assert patient_result.patient_id == matching_records["patients"][0].patient_id


def test_unknown_run_is_rejected(matching_records):
    with pytest.raises(MatchingRunNotFoundError):
        MatchingService(matching_records["db"]).get_run(9999)


def test_missing_patient_is_rejected(matching_records):
    with pytest.raises(PatientNotFoundError):
        start(matching_records, ["SYN-PAT-UNKNOWN"])
    assert matching_records["db"].query(MatchingRun).count() == 0


def test_missing_trial_is_rejected(matching_records):
    with pytest.raises(TrialNotFoundError):
        MatchingService(matching_records["db"]).run_matching(
            "NCT99999999", 1, [matching_records["patients"][0].patient_id]
        )


def test_missing_extraction_is_rejected(matching_records):
    with pytest.raises(ExtractionNotFoundError):
        MatchingService(matching_records["db"]).run_matching(
            "NCT12345678", 8, [matching_records["patients"][0].patient_id]
        )


def test_no_extraction_explains_module_two_requirement(matching_records):
    matching_records["db"].delete(matching_records["extraction"])
    matching_records["db"].commit()
    with pytest.raises(ExtractionNotFoundError, match="Module 2"):
        start(matching_records, [matching_records["patients"][0].patient_id])


def test_empty_extraction_criteria_are_rejected(matching_records):
    matching_records["extraction"].criteria = []
    matching_records["db"].commit()
    with pytest.raises(NoCriteriaError):
        start(matching_records, [matching_records["patients"][0].patient_id])


def test_list_runs_filters_and_paginates(matching_records):
    start(matching_records)
    start(matching_records)
    runs, total = MatchingService(matching_records["db"]).list_runs(
        nct_id="NCT12345678",
        patient_id=matching_records["patients"][0].patient_id,
        classification="NEEDS_REVIEW",
        start=datetime.now(timezone.utc) - timedelta(minutes=1),
        end=datetime.now(timezone.utc) + timedelta(minutes=1),
        page=2,
        page_size=1,
    )
    assert total == 2
    assert len(runs) == 1


def test_patient_history(matching_records):
    start(matching_records)
    start(matching_records)
    runs, total = MatchingService(matching_records["db"]).patient_history(
        matching_records["patients"][0].patient_id, page=1, page_size=20
    )
    assert total == 2
    assert all(
        any(
            item.patient_id == matching_records["patients"][0].patient_id
            for item in run.patient_results
        )
        for run in runs
    )


def test_trial_summary_aggregates_actual_results(matching_records):
    start(matching_records)
    start(matching_records)
    summary = MatchingService(matching_records["db"]).trial_summary("NCT12345678")
    assert summary["synthetic_patients_assessed"] == 2
    assert summary["matching_run_count"] == 2
    assert summary["overall_counts"]["NEEDS_REVIEW"] == 2
    assert summary["overall_counts"]["NOT_MATCHED"] == 2
    assert summary["criterion_status_totals"]["NEEDS_REVIEW"] == 4


def test_trial_summary_without_runs(matching_records):
    summary = MatchingService(matching_records["db"]).trial_summary("NCT12345678")
    assert summary["synthetic_patients_assessed"] == 0
    assert summary["matching_run_count"] == 0


def test_matching_service_rolls_back_database_failure(matching_records, monkeypatch):
    service = MatchingService(matching_records["db"])
    monkeypatch.setattr(
        service.db,
        "commit",
        lambda: (_ for _ in ()).throw(SQLAlchemyError("forced failure")),
    )
    with pytest.raises(SQLAlchemyError):
        service.run_matching(
            "NCT12345678",
            1,
            [matching_records["patients"][0].patient_id],
        )
    assert matching_records["db"].query(MatchingRun).count() == 0


def test_matching_run_deletion_cascades_only_matching_children(matching_records):
    run = start(matching_records)
    matching_records["db"].delete(run)
    matching_records["db"].commit()
    assert matching_records["db"].query(MatchingRun).count() == 0
    assert matching_records["db"].query(PatientMatchingResult).count() == 0
    assert matching_records["db"].query(CriterionMatchingResult).count() == 0
    assert matching_records["db"].query(SyntheticPatientProfile).count() == 2
    assert matching_records["db"].query(EligibilityExtraction).count() == 1


def test_foreign_key_constraints_are_declared(matching_records):
    criterion_fk = CriterionMatchingResult.__table__.foreign_keys
    patient_fk = PatientMatchingResult.__table__.foreign_keys
    assert any(item.ondelete == "RESTRICT" for item in criterion_fk)
    assert any(item.ondelete == "RESTRICT" for item in patient_fk)


def test_matching_history_prevents_source_patient_deletion(matching_records):
    start(matching_records)
    db = matching_records["db"]
    db.commit()
    db.execute(text("PRAGMA foreign_keys=ON"))
    db.delete(matching_records["patients"][0])
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    assert db.query(SyntheticPatientProfile).count() == 2
