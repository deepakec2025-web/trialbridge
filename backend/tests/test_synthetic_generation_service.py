from copy import deepcopy
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.schemas.synthetic_schema import CohortGenerationRequest
from app.services.synthetic_generation_service import (
    LAB_UNITS,
    SyntheticProfileGenerator,
)
from app.services.synthetic_validation_service import SyntheticProfileValidator


FIXED_TIME = datetime(2030, 1, 2, 3, 4, 5, tzinfo=timezone.utc)


def generate(
    *,
    count: int = 1,
    scenario: str = "T2DM",
    profile_type: str = "COMPLETE",
    seed: int = 42,
    include_missing: bool = False,
):
    request = CohortGenerationRequest(
        scenario=scenario,
        profile_type=profile_type,
        patient_count=count,
        random_seed=seed,
        include_missing_values=include_missing,
    )
    return SyntheticProfileGenerator().generate_cohort(
        request,
        generated_at=FIXED_TIME,
        cohort_token="FIXED-TOKEN",
    )


@pytest.mark.parametrize("count", [1, 10, 50, 500])
def test_generates_requested_cohort_sizes(count):
    _, _, profiles, _ = generate(count=count)
    assert len(profiles) == count
    assert len({profile.patient_id for profile in profiles}) == count


def test_request_rejects_cohort_larger_than_maximum():
    with pytest.raises(ValidationError):
        CohortGenerationRequest(
            scenario="T2DM",
            patient_count=501,
        )


@pytest.mark.parametrize("scenario", ["T2DM", "CKD", "HYPERTENSION", "GENERAL_COHORT"])
def test_generates_every_scenario(scenario):
    _, _, profiles, _ = generate(scenario=scenario)
    result = SyntheticProfileValidator().validate_cohort(profiles)
    assert result.is_valid, result.errors
    assert profiles[0].diagnoses


@pytest.mark.parametrize(
    "profile_type",
    [
        "BASIC",
        "COMPLETE",
        "INCOMPLETE",
        "MULTIPLE_COMORBIDITY",
        "BOUNDARY_VALUE",
        "COMPLEX",
    ],
)
def test_generates_every_profile_type(profile_type):
    _, _, profiles, _ = generate(profile_type=profile_type)
    assert SyntheticProfileValidator().validate_cohort(profiles).is_valid


def test_every_profile_is_synthetic_and_unique():
    _, _, profiles, _ = generate(count=20)
    assert all(profile.is_synthetic is True for profile in profiles)
    assert len({profile.patient_id for profile in profiles}) == 20


def test_same_seed_configuration_is_reproducible():
    first = generate(seed=123)[2]
    second = generate(seed=123)[2]
    assert [item.model_dump() for item in first] == [
        item.model_dump() for item in second
    ]


def test_different_seeds_change_generated_profiles():
    first = generate(seed=123)[2][0]
    second = generate(seed=456)[2][0]
    assert first.age != second.age or first.anthropometrics != second.anthropometrics


def test_incomplete_profile_preserves_explicit_missing_values():
    profiles = generate(profile_type="INCOMPLETE", count=10, include_missing=True)[2]
    missing = [
        lab
        for profile in profiles
        for lab in profile.laboratory_measurements
        if lab.is_missing
    ]
    assert missing
    assert all(lab.value is None and lab.provenance.provenance == "MISSING" for lab in missing)


@pytest.mark.parametrize("parameter", ["HbA1c", "eGFR"])
def test_missing_laboratory_parameter_remains_null(parameter):
    profiles = generate(
        profile_type="INCOMPLETE",
        count=50,
        include_missing=True,
    )[2]
    matching = [
        lab
        for profile in profiles
        for lab in profile.laboratory_measurements
        if lab.parameter == parameter and lab.is_missing
    ]
    assert matching
    assert all(lab.value is None for lab in matching)


def test_unknown_history_is_not_converted_to_no():
    profile = generate()[2][0]
    payload = profile.model_dump()
    payload["medical_history"]["smoking_status"] = "UNKNOWN"
    original = deepcopy(payload)
    SyntheticProfileValidator().validate_profile(payload)
    assert payload == original
    assert payload["medical_history"]["smoking_status"] == "UNKNOWN"


def test_bmi_is_calculated_from_valid_height_and_weight():
    profile = generate()[2][0]
    expected = profile.anthropometrics["weight_kg"] / (
        (profile.anthropometrics["height_cm"] / 100) ** 2
    )
    assert profile.anthropometrics["bmi"] == pytest.approx(expected, abs=0.1)
    assert profile.anthropometrics["bmi_provenance"]["provenance"] == "DERIVED"


def test_bmi_remains_missing_for_basic_profile_without_anthropometrics():
    profile = generate(profile_type="BASIC")[2][0]
    assert profile.anthropometrics["height_cm"] is None
    assert profile.anthropometrics["weight_kg"] is None
    assert profile.anthropometrics["bmi"] is None


def test_supplied_bmi_is_not_overwritten_by_validation():
    profile = generate()[2][0].model_dump()
    profile["anthropometrics"]["bmi"] = 24.6
    profile["anthropometrics"]["bmi_provenance"]["provenance"] = "CONFIGURED"
    before = deepcopy(profile)
    SyntheticProfileValidator().validate_profile(profile)
    assert profile == before


def test_incompatible_units_are_rejected_without_conversion():
    profile = generate()[2][0].model_dump()
    profile["laboratory_measurements"][0]["unit"] = "mmol/L"
    before = deepcopy(profile)
    result = SyntheticProfileValidator().validate_profile(profile)
    assert not result.is_valid
    assert profile == before


def test_supported_units_and_diagnosis_categories_are_used():
    profile = generate()[2][0]
    assert all(lab.unit == LAB_UNITS[lab.parameter] for lab in profile.laboratory_measurements)
    assert all(item.category in {
        "ENDOCRINE",
        "CARDIOVASCULAR",
        "RENAL",
        "RESPIRATORY",
        "METABOLIC",
    } for item in profile.diagnoses)


def test_medication_statuses_use_allowed_values():
    profiles = generate(count=20)[2]
    allowed = {
        "SYNTHETIC_CURRENT",
        "SYNTHETIC_HISTORICAL",
        "UNKNOWN",
        "MISSING",
    }
    assert all(
        medication.status in allowed
        for profile in profiles
        for medication in profile.medications
    )


def test_invalid_age_is_rejected():
    profile = generate()[2][0].model_dump()
    profile["age"] = 150
    result = SyntheticProfileValidator().validate_profile(profile)
    assert "Age is outside" in " ".join(result.errors)


@pytest.mark.parametrize("field,value", [("height_cm", -1), ("weight_kg", 0)])
def test_impossible_anthropometrics_are_rejected(field, value):
    profile = generate()[2][0].model_dump()
    profile["anthropometrics"][field] = value
    result = SyntheticProfileValidator().validate_profile(profile)
    assert not result.is_valid


def test_every_generated_section_has_provenance():
    profile = generate()[2][0]
    assert profile.field_provenance
    assert all(item.provenance for item in profile.diagnoses)
    assert all(item.provenance for item in profile.laboratory_measurements)
    assert all(item.provenance for item in profile.medications)
    assert profile.anthropometrics["height_provenance"]
    assert profile.anthropometrics["weight_provenance"]
    assert profile.anthropometrics["bmi_provenance"]
    assert profile.medical_history["history_provenance"]


def test_personal_identifier_fields_are_rejected():
    profile = generate()[2][0].model_dump()
    profile["email"] = "not-generated@example.test"
    assert "Personal or contact" in " ".join(
        SyntheticProfileValidator().validate_profile(profile).errors
    )


def test_duplicate_patient_ids_invalidate_a_cohort():
    profile = generate()[2][0]
    result = SyntheticProfileValidator().validate_cohort([profile, profile])
    assert not result.is_valid
    assert "unique within a cohort" in " ".join(result.errors)
