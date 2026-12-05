import pytest

from app.services.study_intelligence_service import (
    SiteProfileNotFoundError,
    StudyIntelligenceService,
)


def create(records, **changes):
    values = {
        "nct_id": records["trial"].nct_id,
        "facility_name": "Synthetic Research Site",
        "provenance": "SYNTHETIC_CONFIGURED",
    }
    values.update(changes)
    return StudyIntelligenceService(records["db"]).create_site_profile(**values)


def test_site_profile_defaults_capabilities_unknown(module6_records):
    profile = create(module6_records)
    assert all(value == "UNKNOWN" for value in profile.capabilities.values())


def test_site_profile_can_use_public_provenance(module6_records):
    profile = create(module6_records, provenance="PUBLIC_SOURCE")
    assert profile.provenance == "PUBLIC_SOURCE"


def test_site_profile_copies_public_location_snapshot(module6_records):
    module6_records["trial"].study_locations = [{"facility": "Public Site"}]
    module6_records["db"].commit()
    profile = create(module6_records, source_site_index=0)
    assert profile.source_snapshot == {"facility": "Public Site"}


@pytest.mark.parametrize(
    "field",
    [
        "city",
        "region",
        "country",
        "source_recruitment_status",
        "participant_access_information",
    ],
)
def test_site_profile_optional_information(module6_records, field):
    profile = create(module6_records, **{field: "AVAILABLE"})
    assert getattr(profile, field) == "AVAILABLE"


def test_site_insufficient_without_information(module6_records):
    profile = create(module6_records)
    assessment = StudyIntelligenceService(module6_records["db"]).assess_site(profile.id)
    assert assessment.status == "INFORMATION_INSUFFICIENT"


def test_site_complete_information(module6_records):
    caps = {
        "research_coordinator_availability": "AVAILABLE",
        "research_staff_availability": "AVAILABLE",
        "laboratory_capability": "AVAILABLE",
        "imaging_capability": "AVAILABLE",
        "required_equipment_availability": "AVAILABLE",
        "regulatory_documentation_readiness": "AVAILABLE",
        "ethics_committee_approval_status": "AVAILABLE",
    }
    profile = create(
        module6_records,
        capabilities=caps,
        participant_access_information="AVAILABLE",
        source_recruitment_status="RECRUITING",
    )
    assessment = StudyIntelligenceService(module6_records["db"]).assess_site(profile.id)
    assert assessment.status == "INFORMATION_COMPLETE"
    assert assessment.completeness_percentage == 100


def test_site_partial_information_requires_review(module6_records):
    profile = create(
        module6_records,
        capabilities={
            "research_coordinator_availability": "AVAILABLE",
            "research_staff_availability": "AVAILABLE",
            "laboratory_capability": "AVAILABLE",
            "imaging_capability": "AVAILABLE",
            "required_equipment_availability": "AVAILABLE",
        },
    )
    assessment = StudyIntelligenceService(module6_records["db"]).assess_site(profile.id)
    assert assessment.status == "MANUAL_REVIEW_REQUIRED"


def test_site_update_preserves_old_version(module6_records):
    first = create(module6_records)
    second = StudyIntelligenceService(module6_records["db"]).update_site_profile(
        first.id, {"review_notes": "Review completed"}
    )
    assert first.profile_version == 1
    assert second.profile_version == 2


def test_site_comparison_returns_latest_profile(module6_records):
    create(module6_records, facility_name="Site A")
    create(module6_records, facility_name="Site B")
    comparison = StudyIntelligenceService(module6_records["db"]).compare_sites(
        module6_records["trial"].nct_id
    )
    assert len(comparison) == 2


def test_site_invalid_profile(module6_records):
    with pytest.raises(SiteProfileNotFoundError):
        StudyIntelligenceService(module6_records["db"]).get_site_profile(99999)
