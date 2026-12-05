from app.services.study_intelligence_service import StudyIntelligenceService


def analyses(records):
    service = StudyIntelligenceService(records["db"])
    diversity = service.analyze_diversity(
        nct_id=records["trial"].nct_id,
        cohort_id=records["cohort"].cohort_id,
        matching_run_id=records["run"].id,
    )
    feasibility = service.analyze_feasibility(
        nct_id=records["trial"].nct_id,
        cohort_id=records["cohort"].cohort_id,
        matching_run_id=records["run"].id,
    )
    protocol = service.analyze_protocol(
        nct_id=records["trial"].nct_id,
        extraction_version=1,
        matching_run_id=records["run"].id,
    )
    return service, diversity, feasibility, protocol


def generate(records):
    service, diversity, feasibility, protocol = analyses(records)
    return service.generate_insights(
        nct_id=records["trial"].nct_id,
        diversity_analysis_id=diversity.id,
        feasibility_analysis_id=feasibility.id,
        protocol_analysis_id=protocol.id,
    )


def test_insights_include_diversity(module6_records):
    assert any(item.category == "DIVERSITY_OBSERVATION" for item in generate(module6_records))


def test_insights_include_feasibility(module6_records):
    assert any(item.category == "RECRUITMENT_FEASIBILITY" for item in generate(module6_records))


def test_insights_include_complexity(module6_records):
    assert any(item.category == "PROTOCOL_COMPLEXITY" for item in generate(module6_records))


def test_insights_are_evidence_linked(module6_records):
    assert all(item.evidence_records for item in generate(module6_records))


def test_insights_store_source_modules(module6_records):
    assert all(item.source_module for item in generate(module6_records))


def test_insights_store_source_ids(module6_records):
    assert all(item.source_record_ids for item in generate(module6_records))


def test_insights_include_limitations(module6_records):
    assert all(item.limitations for item in generate(module6_records))


def test_insights_do_not_claim_validation(module6_records):
    assert all("not clinical validation" in " ".join(item.limitations) for item in generate(module6_records))


def test_insights_are_historically_preserved(module6_records):
    first = generate(module6_records)
    second = generate(module6_records)
    assert first[0].generation_version == 1
    assert any(item.generation_version == 2 for item in second)


def test_dashboard_combines_latest_snapshots(module6_records):
    analyses(module6_records)
    dashboard = StudyIntelligenceService(module6_records["db"]).dashboard(
        module6_records["trial"].nct_id
    )
    assert dashboard["diversity_analysis"]
    assert dashboard["recruitment_feasibility"]
    assert dashboard["protocol_complexity"]
