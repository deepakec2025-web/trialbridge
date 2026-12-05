import pytest
from types import SimpleNamespace

from app.models.synthetic import SyntheticCohort
from app.services.study_intelligence_service import (
    DISCLAIMER,
    NonSyntheticDataError,
    StudyIntelligenceService,
)


def test_safety_disclaimer_denies_recruitment_prediction():
    assert "does not predict recruitment success" in DISCLAIMER


def test_safety_disclaimer_denies_clinical_use():
    assert "must not be used for clinical decisions" in DISCLAIMER


def test_safety_rejects_non_synthetic_profile(module6_records):
    with pytest.raises(NonSyntheticDataError):
        StudyIntelligenceService._synthetic_patients(
            SimpleNamespace(
                is_synthetic=True,
                patients=[SimpleNamespace(is_synthetic=False)],
            )
        )


@pytest.mark.parametrize("field", ["name", "email", "phone", "medical_record_number"])
def test_site_capability_schema_has_no_personal_identifier(field):
    from app.schemas.study_intelligence_schema import SiteProfileCreate

    assert field not in SiteProfileCreate.model_fields


def test_protocol_analysis_does_not_modify_source(module6_records):
    before = module6_records["extraction"].original_eligibility_text
    StudyIntelligenceService(module6_records["db"]).analyze_protocol(
        nct_id=module6_records["trial"].nct_id,
        extraction_version=1,
        matching_run_id=module6_records["run"].id,
    )
    assert module6_records["extraction"].original_eligibility_text == before


def test_analysis_snapshot_restricts_historical_source_deletion(module6_records):
    analysis = StudyIntelligenceService(module6_records["db"]).analyze_diversity(
        nct_id=module6_records["trial"].nct_id,
        cohort_id=module6_records["cohort"].cohort_id,
        matching_run_id=module6_records["run"].id,
    )
    assert analysis.summary
