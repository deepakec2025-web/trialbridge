from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Iterable

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.models.criteria import EligibilityCriterion, EligibilityExtraction
from app.models.matching import (
    CriterionMatchingResult,
    MatchingRun,
    PatientMatchingResult,
)
from app.models.prescreening import (
    PrescreeningAssessment,
    PrescreeningAssessmentResult,
    PrescreeningQuestionnaire,
)
from app.models.recruitment import RecruitmentTrackingRecord
from app.models.study_intelligence import (
    DiversityAnalysis,
    DiversityCategoryResult,
    ProtocolComplexityAnalysis,
    ProtocolStressTestResult,
    RecruitmentBarrierResult,
    RecruitmentFeasibilityAnalysis,
    SiteReadinessAssessment,
    SiteReadinessProfile,
    StudyIntelligenceAnalysisSnapshot,
    StudyIntelligenceInsight,
)
from app.models.synthetic import SyntheticCohort, SyntheticPatientProfile
from app.models.trial import Trial


ANALYSIS_RULES_VERSION = "1.0"
CONFIGURATION_VERSION = "1.0"
DISCLAIMER = (
    "Study Intelligence is deterministic research support based on public trial "
    "information and synthetic simulation data. It is not clinically validated, "
    "does not predict recruitment success, and must not be used for clinical decisions."
)
DEFAULT_AGE_BANDS = (
    ("Under 18", 0, 17),
    ("18-29", 18, 29),
    ("30-44", 30, 44),
    ("45-59", 45, 59),
    ("60-74", 60, 74),
    ("75 and above", 75, 999),
    ("Unknown", None, None),
)
COMPLEXITY_THRESHOLDS = {
    "moderate_criteria": 8,
    "high_criteria": 16,
    "moderate_review_percentage": 25,
    "high_review_percentage": 50,
}
SITE_CAPABILITY_KEYS = (
    "research_coordinator_availability",
    "research_staff_availability",
    "laboratory_capability",
    "imaging_capability",
    "required_equipment_availability",
    "regulatory_documentation_readiness",
    "ethics_committee_approval_status",
)


class StudyIntelligenceValidationError(ValueError):
    code = "study_intelligence_validation_failed"


class TrialNotFoundError(StudyIntelligenceValidationError):
    code = "trial_not_found"


class CohortNotFoundError(StudyIntelligenceValidationError):
    code = "synthetic_cohort_not_found"


class MatchingRunNotFoundError(StudyIntelligenceValidationError):
    code = "matching_run_not_found"


class ExtractionNotFoundError(StudyIntelligenceValidationError):
    code = "extraction_not_found"


class AnalysisNotFoundError(StudyIntelligenceValidationError):
    code = "analysis_not_found"


class SiteProfileNotFoundError(StudyIntelligenceValidationError):
    code = "site_profile_not_found"


class NonSyntheticDataError(StudyIntelligenceValidationError):
    code = "non_synthetic_data"


class StudyIntelligenceService:
    def __init__(self, db: Session):
        self.db = db

    def analyze_diversity(
        self,
        *,
        nct_id: str,
        cohort_id: str,
        matching_run_id: int,
        dimensions: list[str] | None = None,
        age_bands: list[dict[str, Any]] | None = None,
    ) -> DiversityAnalysis:
        trial, cohort, run = self._scope(nct_id, cohort_id, matching_run_id)
        dimension_names = dimensions or [
            "AGE_GROUP",
            "SEX_RECORDED",
            "GENDER_IDENTITY",
            "BROAD_REGION",
        ]
        allowed = {"AGE_GROUP", "SEX_RECORDED", "GENDER_IDENTITY", "BROAD_REGION"}
        if invalid := sorted(set(dimension_names) - allowed):
            raise StudyIntelligenceValidationError(
                f"Unsupported demographic dimensions: {', '.join(invalid)}."
            )
        bands = self._age_bands(age_bands)
        patients = self._synthetic_patients(cohort)
        results_by_id = {
            item.synthetic_patient_pk: item for item in run.patient_results
        }
        evaluated = [patient for patient in patients if patient.id in results_by_id]
        dimension_results: dict[str, list[dict[str, Any]]] = {}
        for dimension in dimension_names:
            rows: list[dict[str, Any]] = []
            categories = self._categories(patients, dimension, bands)
            for category in categories:
                cohort_members = [
                    item
                    for item in patients
                    if self._category(item, dimension, bands) == category
                ]
                evaluated_members = [
                    item for item in evaluated
                    if self._category(item, dimension, bands) == category
                ]
                classifications = Counter(
                    results_by_id[item.id].overall_classification
                    for item in evaluated_members
                )
                cohort_pct = self._percentage(len(cohort_members), len(patients))
                potential_pct = self._percentage(
                    classifications["POTENTIAL_MATCH"],
                    len(evaluated),
                )
                rows.append(
                    {
                        "dimension": dimension,
                        "category": category,
                        "cohort_count": len(cohort_members),
                        "cohort_percentage": cohort_pct,
                        "evaluated_count": len(evaluated_members),
                        "potential_match_count": classifications["POTENTIAL_MATCH"],
                        "needs_review_count": classifications["NEEDS_REVIEW"],
                        "not_matched_count": classifications["NOT_MATCHED"],
                        "representation_difference": (
                            None
                            if cohort_pct is None or potential_pct is None
                            else round(potential_pct - cohort_pct, 4)
                        ),
                        "denominator": len(patients),
                        "evidence": {
                            "cohort_patient_ids": [
                                item.patient_id for item in cohort_members
                            ],
                            "evaluated_patient_result_ids": [
                                results_by_id[item.id].id for item in evaluated_members
                            ],
                            "percentage_formula": (
                                "category_count / total_applicable_records * 100"
                            ),
                        },
                    }
                )
            dimension_results[dimension] = rows

        version = self._next_version(
            DiversityAnalysis.analysis_version,
            DiversityAnalysis.nct_id == trial.nct_id,
            DiversityAnalysis.cohort_id == cohort.cohort_id,
            DiversityAnalysis.matching_run_id == run.id,
        )
        summary = {
            "synthetic_cohort_size": len(patients),
            "evaluated_count": len(evaluated),
            "matching_coverage_percentage": self._percentage(
                len(evaluated), len(patients)
            ),
            "missing_by_dimension": {
                dimension: sum(
                    row["category"] == "Unknown" for row in rows
                )
                for dimension, rows in dimension_results.items()
            },
            "dimensions": dimension_results,
            "denominator_definitions": {
                "cohort_percentage": "All synthetic patients in the selected cohort.",
                "potential_match_percentage": (
                    "All evaluated synthetic patients in the selected matching run."
                ),
            },
        }
        analysis = DiversityAnalysis(
            trial_id=trial.id,
            cohort_pk=cohort.id,
            matching_run_id=run.id,
            extraction_id=run.extraction_id,
            nct_id=trial.nct_id,
            cohort_id=cohort.cohort_id,
            extraction_version=run.extraction_version,
            analysis_version=version,
            source_versions=self._source_versions(run, cohort),
            selection_scope={
                "matching_run_id": run.id,
                "cohort_id": cohort.cohort_id,
                "synthetic_patient_ids": [item.patient_id for item in evaluated],
                "dimensions": dimension_names,
                "age_bands": [list(item) for item in bands],
            },
            summary=summary,
            limitations=[
                "Demographic patterns describe only the selected synthetic cohort.",
                "Representation differences do not establish causation or clinical suitability.",
                "No sex-to-gender, ethnicity, or race values were inferred.",
            ],
            analysis_rules_version=ANALYSIS_RULES_VERSION,
            configuration_version=CONFIGURATION_VERSION,
        )
        for rows in dimension_results.values():
            analysis.results.extend(DiversityCategoryResult(**row) for row in rows)
        return self._persist_analysis(analysis, "DIVERSITY", summary)

    def analyze_feasibility(
        self,
        *,
        nct_id: str,
        cohort_id: str,
        matching_run_id: int,
    ) -> RecruitmentFeasibilityAnalysis:
        trial, cohort, run = self._scope(nct_id, cohort_id, matching_run_id)
        patients = self._synthetic_patients(cohort)
        patient_ids = {item.id for item in patients}
        evaluated = [
            item for item in run.patient_results if item.synthetic_patient_pk in patient_ids
        ]
        questionnaires = (
            self.db.query(PrescreeningQuestionnaire)
            .options(
                selectinload(PrescreeningQuestionnaire.questions),
                selectinload(PrescreeningQuestionnaire.responses),
                selectinload(PrescreeningQuestionnaire.assessments).selectinload(
                    PrescreeningAssessment.results
                ),
            )
            .filter(
                PrescreeningQuestionnaire.matching_run_id == run.id,
                PrescreeningQuestionnaire.synthetic_patient_pk.in_(patient_ids),
            )
            .all()
        )
        unique_questionnaires = self._latest_by(
            questionnaires,
            key=lambda item: item.synthetic_patient_pk,
        )
        completed = [
            item
            for item in unique_questionnaires.values()
            if self._questionnaire_complete(item)
        ]
        assessments = [
            max(item.assessments, key=lambda assessment: assessment.assessment_version)
            for item in unique_questionnaires.values()
            if item.assessments
        ]
        assessment_results = [
            result for assessment in assessments for result in assessment.results
        ]
        recruitment = (
            self.db.query(RecruitmentTrackingRecord)
            .filter(
                RecruitmentTrackingRecord.matching_run_id == run.id,
                RecruitmentTrackingRecord.synthetic_patient_pk.in_(patient_ids),
            )
            .all()
        )
        classifications = Counter(item.overall_classification for item in evaluated)
        criterion_results = [
            result
            for patient in evaluated
            for result in patient.criterion_results
        ]
        barriers = self._recruitment_barriers(criterion_results, assessment_results)
        indicators = {
            "synthetic_cohort_size": len(patients),
            "matching_coverage": len(evaluated),
            "matching_coverage_percentage": self._percentage(
                len(evaluated), len(patients)
            ),
            "potential_match_count": classifications["POTENTIAL_MATCH"],
            "review_required_count": classifications["NEEDS_REVIEW"],
            "not_matched_count": classifications["NOT_MATCHED"],
            "questionnaires_generated": len(unique_questionnaires),
            "pre_screening_completed": len(completed),
            "pre_screening_completion_percentage": self._percentage(
                len(completed), len(unique_questionnaires)
            ),
            "unresolved_discrepancy_count": sum(
                item.assessment_status == "POTENTIAL_DISCREPANCY"
                for item in assessment_results
            ),
            "research_review_workload": sum(
                item.review_required for item in assessment_results
            ),
            "recruitment_workflow_distribution": {
                status: sum(item.current_status == status for item in recruitment)
                for status in (
                    "IDENTIFIED",
                    "INVITED_SIMULATED",
                    "PRE_SCREENING_PENDING",
                    "PRE_SCREENING_COMPLETED",
                    "RESEARCH_REVIEW_PENDING",
                    "RESEARCH_REVIEW_COMPLETED",
                    "NOT_PROCEEDING",
                    "WITHDRAWN_FROM_SIMULATION",
                )
            },
            "trial_recruitment_status": trial.recruitment_status,
        }
        funnel = [
            self._funnel_stage("Synthetic cohort created", len(patients)),
            self._funnel_stage("Synthetic patients evaluated", len(evaluated)),
            self._funnel_stage(
                "Potential matches identified", classifications["POTENTIAL_MATCH"]
            ),
            self._funnel_stage("Questionnaires generated", len(unique_questionnaires)),
            self._funnel_stage("Pre-screening completed", len(completed)),
            self._funnel_stage(
                "Research review completed",
                sum(
                    item.current_status == "RESEARCH_REVIEW_COMPLETED"
                    for item in recruitment
                ),
            ),
            self._funnel_stage(
                "Simulated workflow not proceeding",
                sum(item.current_status == "NOT_PROCEEDING" for item in recruitment),
            ),
            self._funnel_stage(
                "Withdrawn from simulation",
                sum(
                    item.current_status == "WITHDRAWN_FROM_SIMULATION"
                    for item in recruitment
                ),
            ),
        ]
        version = self._next_version(
            RecruitmentFeasibilityAnalysis.analysis_version,
            RecruitmentFeasibilityAnalysis.nct_id == trial.nct_id,
            RecruitmentFeasibilityAnalysis.cohort_id == cohort.cohort_id,
            RecruitmentFeasibilityAnalysis.matching_run_id == run.id,
        )
        analysis = RecruitmentFeasibilityAnalysis(
            trial_id=trial.id,
            cohort_pk=cohort.id,
            matching_run_id=run.id,
            extraction_id=run.extraction_id,
            nct_id=trial.nct_id,
            cohort_id=cohort.cohort_id,
            extraction_version=run.extraction_version,
            analysis_version=version,
            source_versions={
                **self._source_versions(run, cohort),
                "assessment_ids": [item.id for item in assessments],
                "assessment_versions": [item.assessment_version for item in assessments],
                "recruitment_record_ids": [item.id for item in recruitment],
            },
            selection_scope={
                "cohort_id": cohort.cohort_id,
                "matching_run_id": run.id,
                "questionnaire_scope": (
                    "latest version per synthetic patient for the selected matching run"
                ),
            },
            indicators=indicators,
            funnel=funnel,
            limitations=[
                "Indicators describe stored synthetic simulation records only.",
                "Funnel stages are descriptive, may overlap, and are not a prediction.",
                "Repeated questionnaire versions were collapsed to the latest per patient.",
            ],
            analysis_rules_version=ANALYSIS_RULES_VERSION,
            configuration_version=CONFIGURATION_VERSION,
        )
        for barrier in barriers:
            analysis.barriers.append(RecruitmentBarrierResult(**barrier))
        payload = {"indicators": indicators, "funnel": funnel}
        return self._persist_analysis(analysis, "RECRUITMENT_FEASIBILITY", payload)

    def create_site_profile(
        self,
        *,
        nct_id: str,
        facility_name: str,
        city: str | None = None,
        region: str | None = None,
        country: str | None = None,
        source_recruitment_status: str | None = None,
        capabilities: dict[str, str] | None = None,
        participant_access_information: str = "UNKNOWN",
        provenance: str = "SYNTHETIC_CONFIGURED",
        review_notes: str | None = None,
        source_site_index: int | None = None,
    ) -> SiteReadinessProfile:
        trial = self._trial(nct_id)
        merged = {key: "UNKNOWN" for key in SITE_CAPABILITY_KEYS}
        merged.update(capabilities or {})
        source_snapshot: dict[str, Any] = {}
        if source_site_index is not None:
            locations = trial.study_locations or []
            if source_site_index < 0 or source_site_index >= len(locations):
                raise StudyIntelligenceValidationError(
                    "The selected public trial location does not exist."
                )
            source_snapshot = dict(locations[source_site_index])
        site_key = "|".join(
            value.lower().strip()
            for value in (facility_name, city or "", country or "")
        )
        profile = SiteReadinessProfile(
            trial_id=trial.id,
            nct_id=trial.nct_id,
            site_key=site_key,
            facility_name=facility_name,
            city=city,
            region=region,
            country=country,
            source_recruitment_status=source_recruitment_status,
            capabilities=merged,
            participant_access_information=participant_access_information,
            provenance=provenance,
            review_notes=review_notes,
            profile_version=1,
            last_review_date=datetime.now(timezone.utc),
            source_snapshot=source_snapshot,
        )
        self._commit(profile)
        return profile

    def update_site_profile(
        self, site_profile_id: int, changes: dict[str, Any]
    ) -> SiteReadinessProfile:
        current = self.get_site_profile(site_profile_id)
        values = {
            "facility_name": current.facility_name,
            "city": current.city,
            "region": current.region,
            "country": current.country,
            "source_recruitment_status": current.source_recruitment_status,
            "capabilities": dict(current.capabilities),
            "participant_access_information": current.participant_access_information,
            "provenance": current.provenance,
            "review_notes": current.review_notes,
        }
        values.update(changes)
        values["site_key"] = current.site_key
        profile = SiteReadinessProfile(
            trial_id=current.trial_id,
            nct_id=current.nct_id,
            profile_version=current.profile_version + 1,
            last_review_date=datetime.now(timezone.utc),
            source_snapshot=dict(current.source_snapshot),
            **values,
        )
        self._commit(profile)
        return profile

    def assess_site(self, site_profile_id: int) -> SiteReadinessAssessment:
        profile = self.get_site_profile(site_profile_id)
        dimension_sources = {
            "staffing_information": (
                "research_coordinator_availability",
                "research_staff_availability",
            ),
            "laboratory_capability": ("laboratory_capability",),
            "equipment_information": ("required_equipment_availability",),
            "regulatory_documentation": ("regulatory_documentation_readiness",),
            "ethics_approval": ("ethics_committee_approval_status",),
            "participant_access": ("participant_access_information",),
            "imaging_capability": ("imaging_capability",),
            "recruitment_status": ("source_recruitment_status",),
        }
        dimensions: dict[str, dict[str, Any]] = {}
        missing: list[str] = []
        available: list[str] = []
        for name, fields in dimension_sources.items():
            values = [self._site_value(profile, field) for field in fields]
            known = [value not in {None, "", "UNKNOWN"} for value in values]
            status = (
                "AVAILABLE"
                if all(known)
                else "PARTIAL"
                if any(known)
                else "UNKNOWN"
            )
            dimensions[name] = {"status": status, "values": values}
            (available if status == "AVAILABLE" else missing).append(name)
        total = len(dimensions)
        complete = sum(
            item["status"] == "AVAILABLE" for item in dimensions.values()
        )
        percentage = round(complete / total * 100, 4)
        manual_reasons = [
            name
            for name, item in dimensions.items()
            if item["status"] in {"UNKNOWN", "PARTIAL"}
        ]
        if complete == total:
            status = "INFORMATION_COMPLETE"
        elif complete > 0:
            status = "INFORMATION_PARTIAL"
        else:
            status = "INFORMATION_INSUFFICIENT"
        if manual_reasons and percentage >= 50:
            status = "MANUAL_REVIEW_REQUIRED"
        assessment = SiteReadinessAssessment(
            site_profile_id=profile.id,
            trial_id=profile.trial_id,
            nct_id=profile.nct_id,
            profile_version=profile.profile_version,
            dimensions=dimensions,
            missing_information=missing,
            available_information=available,
            status=status,
            completeness_percentage=percentage,
            manual_review_reasons=manual_reasons,
            analysis_rules_version=ANALYSIS_RULES_VERSION,
        )
        self._commit(assessment)
        return assessment

    def analyze_protocol(
        self,
        *,
        nct_id: str,
        extraction_version: int,
        matching_run_id: int | None = None,
        thresholds: dict[str, int] | None = None,
    ) -> ProtocolComplexityAnalysis:
        trial = self._trial(nct_id)
        extraction = (
            self.db.query(EligibilityExtraction)
            .options(selectinload(EligibilityExtraction.criteria))
            .filter(
                EligibilityExtraction.trial_id == trial.id,
                EligibilityExtraction.extraction_version == extraction_version,
            )
            .one_or_none()
        )
        if extraction is None:
            raise ExtractionNotFoundError(
                "The requested eligibility extraction version was not found."
            )
        run = self._matching_run(matching_run_id) if matching_run_id else None
        if run and (
            run.trial_id != trial.id
            or run.extraction_id != extraction.id
        ):
            raise StudyIntelligenceValidationError(
                "The matching run must reference the selected trial and extraction."
            )
        configured = dict(COMPLEXITY_THRESHOLDS)
        configured.update(thresholds or {})
        criteria = extraction.criteria
        total = len(criteria)
        category_counts = Counter(item.category for item in criteria)
        review_count = sum(
            item.review_status in {"NEEDS_REVIEW", "UNKNOWN"} for item in criteria
        )
        review_percentage = self._percentage(review_count, total)
        logic_counts = Counter(item.logical_relationship for item in criteria)
        numeric_count = sum(
            item.extracted_value is not None
            or item.lower_bound is not None
            or item.upper_bound is not None
            for item in criteria
        )
        temporal_count = self._temporal_count(criteria)
        dependent_categories = {
            "LABORATORY",
            "MEDICATION",
            "MEDICAL_HISTORY",
            "DISEASE_STAGE",
        }
        dependency_count = sum(item.category in dependent_categories for item in criteria)
        metrics = {
            "total_inclusion_criteria": sum(
                item.criterion_type == "INCLUSION" for item in criteria
            ),
            "total_exclusion_criteria": sum(
                item.criterion_type == "EXCLUSION" for item in criteria
            ),
            "total_criteria": total,
            "criteria_by_category": dict(category_counts),
            "criteria_requiring_manual_review": review_count,
            "criteria_with_unknown_extraction_status": sum(
                item.review_status == "UNKNOWN" for item in criteria
            ),
            "numeric_criteria_count": numeric_count,
            "medication_related_count": category_counts["MEDICATION"],
            "laboratory_related_count": category_counts["LABORATORY"],
            "disease_stage_count": category_counts["DISEASE_STAGE"],
            "medical_history_count": category_counts["MEDICAL_HISTORY"],
            "pregnancy_related_count": category_counts["PREGNANCY"],
            "logical_and_count": logic_counts["AND"],
            "logical_or_count": logic_counts["OR"],
            "logical_not_count": logic_counts["NOT"],
            "ambiguous_logical_relationship_count": sum(
                item.logical_relationship in {"UNKNOWN", "AMBIGUOUS"}
                for item in criteria
            ),
            "temporal_requirement_count": temporal_count,
            "multiple_clinical_concepts_count": 0,
        }
        indicators = {
            "criteria_volume": total,
            "category_diversity": len(category_counts),
            "review_burden": review_count,
            "review_burden_percentage": review_percentage,
            "logical_complexity": (
                logic_counts["OR"] + logic_counts["NOT"] + logic_counts["AMBIGUOUS"]
            ),
            "numeric_threshold_burden": numeric_count,
            "temporal_requirement_burden": temporal_count,
            "data_dependency_burden": dependency_count,
        }
        if total == 0:
            classification = "INSUFFICIENT_INFORMATION"
            rule = "No extracted criteria were available."
        elif (
            total >= configured["high_criteria"]
            or (review_percentage or 0) >= configured["high_review_percentage"]
        ):
            classification = "HIGH_STRUCTURAL_COMPLEXITY"
            rule = (
                "High if criteria count or manual-review percentage meets its "
                "configured high threshold."
            )
        elif (
            total >= configured["moderate_criteria"]
            or (review_percentage or 0)
            >= configured["moderate_review_percentage"]
        ):
            classification = "MODERATE_STRUCTURAL_COMPLEXITY"
            rule = (
                "Moderate if criteria count or manual-review percentage meets its "
                "configured moderate threshold."
            )
        else:
            classification = "LOWER_STRUCTURAL_COMPLEXITY"
            rule = "Neither configured moderate threshold was met."
        version = self._next_version(
            ProtocolComplexityAnalysis.analysis_version,
            ProtocolComplexityAnalysis.nct_id == trial.nct_id,
            ProtocolComplexityAnalysis.extraction_id == extraction.id,
        )
        analysis = ProtocolComplexityAnalysis(
            trial_id=trial.id,
            extraction_id=extraction.id,
            matching_run_id=run.id if run else None,
            nct_id=trial.nct_id,
            extraction_version=extraction.extraction_version,
            analysis_version=version,
            metrics=metrics,
            indicators=indicators,
            classification=classification,
            classification_rule=rule,
            thresholds=configured,
            source_versions={
                "trial_retrieval_timestamp": trial.retrieval_timestamp.isoformat(),
                "extraction_id": extraction.id,
                "extraction_version": extraction.extraction_version,
                "matching_run_id": run.id if run else None,
                "matching_engine_version": run.matching_engine_version if run else None,
            },
            limitations=[
                "The classification describes structural source criteria only.",
                "The label is not clinically or scientifically validated.",
                "Multiple clinical concepts were not inferred when the extraction "
                "did not explicitly provide that property.",
            ],
            analysis_rules_version=ANALYSIS_RULES_VERSION,
            configuration_version=CONFIGURATION_VERSION,
        )
        if run:
            for criterion in criteria:
                criterion_results = [
                    result
                    for patient in run.patient_results
                    for result in patient.criterion_results
                    if result.criterion_id == criterion.id
                ]
                stress = self._stress_result(criterion, criterion_results)
                analysis.stress_results.append(ProtocolStressTestResult(**stress))
        payload = {
            "metrics": metrics,
            "indicators": indicators,
            "classification": classification,
            "thresholds": configured,
        }
        return self._persist_analysis(analysis, "PROTOCOL_COMPLEXITY", payload)

    def generate_insights(
        self,
        *,
        nct_id: str,
        diversity_analysis_id: int | None = None,
        feasibility_analysis_id: int | None = None,
        protocol_analysis_id: int | None = None,
        site_assessment_ids: list[int] | None = None,
    ) -> list[StudyIntelligenceInsight]:
        trial = self._trial(nct_id)
        diversity = self._latest_or_get(
            DiversityAnalysis,
            diversity_analysis_id,
            trial.nct_id,
            DiversityAnalysis.nct_id == trial.nct_id,
        )
        feasibility = self._latest_or_get(
            RecruitmentFeasibilityAnalysis,
            feasibility_analysis_id,
            trial.nct_id,
            RecruitmentFeasibilityAnalysis.nct_id == trial.nct_id,
        )
        protocol = self._latest_or_get(
            ProtocolComplexityAnalysis,
            protocol_analysis_id,
            trial.nct_id,
            ProtocolComplexityAnalysis.nct_id == trial.nct_id,
        )
        assessments = (
            self.db.query(SiteReadinessAssessment)
            .filter(
                SiteReadinessAssessment.nct_id == trial.nct_id,
                SiteReadinessAssessment.id.in_(site_assessment_ids),
            )
            .all()
            if site_assessment_ids
            else []
        )
        generation = (
            self.db.query(func.max(StudyIntelligenceInsight.generation_version))
            .filter(StudyIntelligenceInsight.nct_id == trial.nct_id)
            .scalar()
            or 0
        ) + 1
        insights: list[StudyIntelligenceInsight] = []
        if diversity:
            difference_rows = [
                row
                for dimension in diversity.summary.get("dimensions", {}).values()
                for row in dimension
                if row["representation_difference"] is not None
            ]
            if difference_rows:
                largest = max(
                    difference_rows,
                    key=lambda row: abs(row["representation_difference"]),
                )
                insights.append(
                    self._insight(
                        trial,
                        generation,
                        key=f"diversity:{diversity.id}:{largest['dimension']}",
                        category="DIVERSITY_OBSERVATION",
                        title="Synthetic cohort representation differs in matching outcomes",
                        description=(
                            f"{largest['category']} has a {largest['representation_difference']}"
                            " percentage-point difference between cohort and "
                            "potential-match representation."
                        ),
                        severity=(
                            "MODERATE"
                            if abs(largest["representation_difference"]) >= 10
                            else "LOW"
                        ),
                        evidence=[{"record_type": "DiversityCategoryResult", **largest}],
                        method="Potential-match percentage minus cohort percentage.",
                        source_module="MODULE_6_DIVERSITY",
                        source_ids=[diversity.id],
                        extraction_version=diversity.extraction_version,
                        matching_run_id=diversity.matching_run_id,
                    )
                )
        if feasibility:
            review = feasibility.indicators["research_review_workload"]
            discrepancies = feasibility.indicators["unresolved_discrepancy_count"]
            severity = (
                "MANUAL_REVIEW_REQUIRED" if discrepancies else "MODERATE" if review else "LOW"
            )
            insights.append(
                self._insight(
                    trial,
                    generation,
                    key=f"feasibility:{feasibility.id}",
                    category="RECRUITMENT_FEASIBILITY",
                    title="Synthetic recruitment research workload",
                    description=(
                        f"{review} assessment results require research review; "
                        f"{discrepancies} potential discrepancies remain unresolved."
                    ),
                    severity=severity,
                    evidence=[{"record_type": "RecruitmentFeasibilityAnalysis", **feasibility.indicators}],
                    method="Counts of stored latest assessment results and recruitment records.",
                    source_module="MODULES_4_5",
                    source_ids=[feasibility.id],
                    extraction_version=feasibility.extraction_version,
                    matching_run_id=feasibility.matching_run_id,
                )
            )
            for barrier in feasibility.barriers:
                insights.append(
                    self._insight(
                        trial,
                        generation,
                        key=f"barrier:{feasibility.id}:{barrier.category}",
                        category="SCREENING_BARRIER",
                        title=f"Screening evidence gap: {barrier.category}",
                        description=barrier.explanation,
                        severity="MODERATE" if barrier.percentage and barrier.percentage >= 25 else "LOW",
                        evidence=[{"record_ids": barrier.evidence_record_ids}],
                        method="Distinct affected synthetic profiles / applicable profiles.",
                        source_module="MODULES_4_5",
                        source_ids=[barrier.id],
                        extraction_version=feasibility.extraction_version,
                        matching_run_id=feasibility.matching_run_id,
                        action=barrier.research_action,
                    )
                )
        if protocol:
            insights.append(
                self._insight(
                    trial,
                    generation,
                    key=f"protocol:{protocol.id}",
                    category="PROTOCOL_COMPLEXITY",
                    title="Protocol structural complexity",
                    description=(
                        f"The stored extraction has {protocol.metrics['total_criteria']} "
                        f"criteria and classification {protocol.classification}."
                    ),
                    severity=(
                        "MANUAL_REVIEW_REQUIRED"
                        if protocol.indicators["review_burden"] > 0
                        else "INFORMATIONAL"
                    ),
                    evidence=[{"record_type": "ProtocolComplexityAnalysis", **protocol.metrics}],
                    method=protocol.classification_rule,
                    source_module="MODULE_2",
                    source_ids=[protocol.id],
                    extraction_version=protocol.extraction_version,
                    matching_run_id=protocol.matching_run_id,
                )
            )
        for assessment in assessments:
            if assessment.status != "INFORMATION_COMPLETE":
                insights.append(
                    self._insight(
                        trial,
                        generation,
                        key=f"site:{assessment.id}",
                        category="SITE_INFORMATION_GAP",
                        title="Site readiness information is incomplete",
                        description=(
                            f"Assessment completeness is {assessment.completeness_percentage}% "
                            f"with status {assessment.status}."
                        ),
                        severity="MANUAL_REVIEW_REQUIRED",
                        evidence=[{"missing": assessment.missing_information}],
                        method="Known dimensions / all readiness dimensions * 100.",
                        source_module="MODULE_6_SITE_READINESS",
                        source_ids=[assessment.id],
                    )
                )
        if not insights:
            raise StudyIntelligenceValidationError(
                "No stored Module 6 evidence is available to generate insights."
            )
        self._commit(*insights)
        return insights

    def dashboard(self, nct_id: str) -> dict[str, Any]:
        trial = self._trial(nct_id)
        diversity = self._latest(
            DiversityAnalysis, DiversityAnalysis.nct_id == trial.nct_id
        )
        feasibility = self._latest(
            RecruitmentFeasibilityAnalysis,
            RecruitmentFeasibilityAnalysis.nct_id == trial.nct_id,
        )
        protocol = self._latest(
            ProtocolComplexityAnalysis,
            ProtocolComplexityAnalysis.nct_id == trial.nct_id,
        )
        site_assessments = (
            self.db.query(SiteReadinessAssessment)
            .filter(SiteReadinessAssessment.nct_id == trial.nct_id)
            .order_by(SiteReadinessAssessment.created_at.desc())
            .all()
        )
        insights = (
            self.db.query(StudyIntelligenceInsight)
            .filter(StudyIntelligenceInsight.nct_id == trial.nct_id)
            .order_by(StudyIntelligenceInsight.created_at.desc())
            .limit(100)
            .all()
        )
        return {
            "nct_id": trial.nct_id,
            "trial": {
                "brief_title": trial.brief_title,
                "recruitment_status": trial.recruitment_status,
                "study_type": trial.study_type,
                "study_phase": trial.study_phase,
                "retrieval_timestamp": trial.retrieval_timestamp,
            },
            "diversity_analysis": self._analysis_dict(diversity),
            "recruitment_feasibility": self._analysis_dict(feasibility),
            "site_readiness": [self._analysis_dict(item) for item in site_assessments],
            "protocol_complexity": self._analysis_dict(protocol),
            "protocol_stress_test": (
                [self._analysis_dict(item) for item in protocol.stress_results]
                if protocol
                else []
            ),
            "research_insights": [self._analysis_dict(item) for item in insights],
            "data_quality_warnings": self._dashboard_warnings(
                diversity, feasibility, protocol
            ),
            "disclaimer": DISCLAIMER,
        }

    def get_analysis(self, model: type[Any], analysis_id: int) -> Any:
        record = self.db.get(model, analysis_id)
        if record is None:
            raise AnalysisNotFoundError("The requested analysis was not found.")
        return record

    def list_analyses(
        self,
        model: type[Any],
        *,
        nct_id: str | None = None,
        cohort_id: str | None = None,
        extraction_version: int | None = None,
        matching_run_id: int | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Any], int]:
        query = self.db.query(model)
        if nct_id and hasattr(model, "nct_id"):
            query = query.filter(model.nct_id == nct_id.upper())
        if cohort_id and hasattr(model, "cohort_id"):
            query = query.filter(model.cohort_id == cohort_id)
        if extraction_version and hasattr(model, "extraction_version"):
            query = query.filter(model.extraction_version == extraction_version)
        if matching_run_id and hasattr(model, "matching_run_id"):
            query = query.filter(model.matching_run_id == matching_run_id)
        date_column = getattr(model, "created_at", None)
        if start and date_column is not None:
            query = query.filter(date_column >= start)
        if end and date_column is not None:
            query = query.filter(date_column <= end)
        query = query.order_by(model.id.desc())
        return query.offset((page - 1) * page_size).limit(page_size).all(), query.count()

    def list_site_profiles(
        self, *, nct_id: str | None, page: int, page_size: int
    ) -> tuple[list[SiteReadinessProfile], int]:
        query = self.db.query(SiteReadinessProfile)
        if nct_id:
            query = query.filter(SiteReadinessProfile.nct_id == nct_id.upper())
        query = query.order_by(SiteReadinessProfile.updated_at.desc())
        return query.offset((page - 1) * page_size).limit(page_size).all(), query.count()

    def get_site_profile(self, site_profile_id: int) -> SiteReadinessProfile:
        profile = self.db.get(SiteReadinessProfile, site_profile_id)
        if profile is None:
            raise SiteProfileNotFoundError("The requested site readiness profile was not found.")
        return profile

    def get_site_assessment(self, assessment_id: int) -> SiteReadinessAssessment:
        assessment = self.db.get(SiteReadinessAssessment, assessment_id)
        if assessment is None:
            raise AnalysisNotFoundError("The requested site assessment was not found.")
        return assessment

    def compare_sites(self, nct_id: str) -> list[dict[str, Any]]:
        trial = self._trial(nct_id)
        profiles = (
            self.db.query(SiteReadinessProfile)
            .filter(SiteReadinessProfile.nct_id == trial.nct_id)
            .all()
        )
        latest_profiles = list(
            self._latest_by(profiles, key=lambda item: item.site_key).values()
        )
        output = []
        for profile in latest_profiles:
            assessment = (
                self.db.query(SiteReadinessAssessment)
                .filter(
                    SiteReadinessAssessment.site_profile_id == profile.id
                )
                .order_by(SiteReadinessAssessment.created_at.desc())
                .first()
            )
            output.append(
                {
                    "site_profile": self._analysis_dict(profile),
                    "latest_assessment": self._analysis_dict(assessment),
                }
            )
        return output

    def list_insights(
        self, nct_id: str, page: int, page_size: int
    ) -> tuple[list[StudyIntelligenceInsight], int]:
        return self.list_analyses(
            StudyIntelligenceInsight,
            nct_id=nct_id,
            page=page,
            page_size=page_size,
        )

    def _scope(
        self, nct_id: str, cohort_id: str, matching_run_id: int
    ) -> tuple[Trial, SyntheticCohort, MatchingRun]:
        trial = self._trial(nct_id)
        cohort = (
            self.db.query(SyntheticCohort)
            .options(selectinload(SyntheticCohort.patients))
            .filter(SyntheticCohort.cohort_id == cohort_id)
            .one_or_none()
        )
        if cohort is None:
            raise CohortNotFoundError("The requested synthetic cohort was not found.")
        if not cohort.is_synthetic:
            raise NonSyntheticDataError("Only synthetic cohorts can be analyzed.")
        run = self._matching_run(matching_run_id)
        if run.trial_id != trial.id:
            raise StudyIntelligenceValidationError(
                "The matching run must belong to the requested trial."
            )
        cohort_patient_ids = {item.id for item in cohort.patients}
        if any(
            item.synthetic_patient_pk not in cohort_patient_ids
            for item in run.patient_results
        ):
            raise StudyIntelligenceValidationError(
                "The matching run includes synthetic patients outside the selected cohort."
            )
        return trial, cohort, run

    def _trial(self, nct_id: str) -> Trial:
        trial = (
            self.db.query(Trial)
            .filter(Trial.nct_id == nct_id.upper())
            .one_or_none()
        )
        if trial is None:
            raise TrialNotFoundError("The requested trial was not found.")
        return trial

    def _matching_run(self, matching_run_id: int) -> MatchingRun:
        run = (
            self.db.query(MatchingRun)
            .options(
                selectinload(MatchingRun.patient_results).selectinload(
                    PatientMatchingResult.criterion_results
                )
            )
            .filter(MatchingRun.id == matching_run_id)
            .one_or_none()
        )
        if run is None:
            raise MatchingRunNotFoundError("The requested matching run was not found.")
        return run

    @staticmethod
    def _synthetic_patients(cohort: SyntheticCohort) -> list[SyntheticPatientProfile]:
        if not cohort.is_synthetic or any(not item.is_synthetic for item in cohort.patients):
            raise NonSyntheticDataError(
                "Study Intelligence accepts only explicitly synthetic patients."
            )
        return cohort.patients

    def _persist_analysis(
        self, analysis: Any, analysis_type: str, payload: dict[str, Any]
    ) -> Any:
        try:
            self.db.add(analysis)
            self.db.flush()
            snapshot = StudyIntelligenceAnalysisSnapshot(
                trial_id=analysis.trial_id,
                nct_id=analysis.nct_id,
                analysis_type=analysis_type,
                analysis_record_id=analysis.id,
                analysis_version=analysis.analysis_version,
                source_versions=analysis.source_versions,
                selection_scope=(
                    analysis.selection_scope
                    if hasattr(analysis, "selection_scope")
                    else {"extraction_id": analysis.extraction_id}
                ),
                payload=payload,
                analysis_rules_version=analysis.analysis_rules_version,
                configuration_version=analysis.configuration_version,
            )
            self.db.add(snapshot)
            self.db.commit()
            self.db.refresh(analysis)
            return analysis
        except SQLAlchemyError:
            self.db.rollback()
            raise

    def _commit(self, *records: Any) -> None:
        try:
            self.db.add_all(records)
            self.db.commit()
            for record in records:
                self.db.refresh(record)
        except SQLAlchemyError:
            self.db.rollback()
            raise

    def _next_version(self, column: Any, *conditions: Any) -> int:
        return (
            self.db.query(func.max(column)).filter(*conditions).scalar()
            or 0
        ) + 1

    def _recruitment_barriers(
        self,
        criterion_results: list[CriterionMatchingResult],
        assessments: list[PrescreeningAssessmentResult],
    ) -> list[dict[str, Any]]:
        affected: dict[str, set[int]] = defaultdict(set)
        result_ids: dict[str, set[int]] = defaultdict(set)
        criterion_ids: dict[str, set[int]] = defaultdict(set)
        for item in criterion_results:
            if item.criterion_status == "UNKNOWN":
                category = self._barrier_category(item)
                affected[category].add(item.patient_result.synthetic_patient_pk)
                result_ids[category].add(item.id)
                criterion_ids[category].add(item.criterion_id)
            elif item.criterion_status == "NEEDS_REVIEW":
                affected["AMBIGUOUS_ELIGIBILITY_CRITERION"].add(
                    item.patient_result.synthetic_patient_pk
                )
                result_ids["AMBIGUOUS_ELIGIBILITY_CRITERION"].add(item.id)
                criterion_ids["AMBIGUOUS_ELIGIBILITY_CRITERION"].add(
                    item.criterion_id
                )
        for item in assessments:
            if item.assessment_status == "POTENTIAL_DISCREPANCY":
                affected["CONFLICTING_PRESCREENING_RESPONSE"].add(
                    item.assessment.questionnaire.synthetic_patient_pk
                )
                result_ids["CONFLICTING_PRESCREENING_RESPONSE"].add(item.id)
                criterion_ids["CONFLICTING_PRESCREENING_RESPONSE"].add(
                    item.criterion_id
                )
        applicable = len(
            {
                item.patient_result.synthetic_patient_pk
                for item in criterion_results
            }
        )
        output = []
        for category in sorted(affected):
            frequency = len(affected[category])
            output.append(
                {
                    "category": category,
                    "frequency": frequency,
                    "percentage": self._percentage(frequency, applicable),
                    "criterion_ids": sorted(criterion_ids[category]),
                    "evidence_record_ids": sorted(result_ids[category]),
                    "explanation": (
                        f"{frequency} synthetic profiles have stored evidence in "
                        f"the {category} barrier category."
                    ),
                    "research_action": (
                        "Review source criteria, synthetic data completeness, and "
                        "the linked evidence before any operational interpretation."
                    ),
                }
            )
        return sorted(output, key=lambda item: (-item["frequency"], item["category"]))

    @staticmethod
    def _barrier_category(item: CriterionMatchingResult) -> str:
        mapping = {
            "LABORATORY": "MISSING_LABORATORY_MEASUREMENT",
            "DIAGNOSIS": "MISSING_DIAGNOSIS_INFORMATION",
            "MEDICATION": "MISSING_MEDICATION_HISTORY",
            "MEDICAL_HISTORY": "MISSING_MEDICAL_HISTORY",
        }
        return mapping.get(item.clinical_category, "UNSUPPORTED_CLINICAL_DATA")

    def _stress_result(
        self,
        criterion: EligibilityCriterion,
        results: list[CriterionMatchingResult],
    ) -> dict[str, Any]:
        distribution = Counter(item.criterion_status for item in results)
        statuses = []
        evaluated = len(results)
        if evaluated and distribution["UNKNOWN"] / evaluated >= 0.25:
            statuses.append("FREQUENT_UNKNOWN")
        if evaluated and distribution["NEEDS_REVIEW"] / evaluated >= 0.25:
            statuses.append("FREQUENT_NEEDS_REVIEW")
        if evaluated and distribution["NOT_MET"] / evaluated >= 0.5:
            statuses.append("FREQUENT_NOT_MET")
        if criterion.category in {"LABORATORY", "MEDICATION", "MEDICAL_HISTORY"}:
            if distribution["UNKNOWN"]:
                statuses.append("MISSING_OR_INCOMPATIBLE_PATIENT_DATA")
        if criterion.logical_relationship in {"UNKNOWN", "AMBIGUOUS"}:
            statuses.append("COMPLEX_OR_UNSAFE_TO_EVALUATE")
        return {
            "criterion_id": criterion.id,
            "original_text": criterion.original_text,
            "category": criterion.category,
            "evaluated_count": evaluated,
            "outcome_distribution": {
                status: distribution[status]
                for status in ("MET", "NOT_MET", "UNKNOWN", "NEEDS_REVIEW")
            },
            "bottleneck_statuses": statuses,
            "explanation": (
                "Outcome frequencies were calculated directly from the selected "
                f"matching run; {', '.join(statuses) if statuses else 'no configured '
                'bottleneck threshold was met'}."
            ),
            "limitations": [
                "Thresholds describe the selected synthetic run only.",
                "No clinical threshold change or exclusion relaxation is recommended.",
            ],
            "research_action": (
                "Review criterion wording and required data availability; do not "
                "modify clinical thresholds automatically."
            ),
            "evidence_record_ids": [item.id for item in results],
        }

    @staticmethod
    def _questionnaire_complete(questionnaire: PrescreeningQuestionnaire) -> bool:
        required_ids = {item.id for item in questionnaire.questions if item.is_required}
        completed_ids = {
            item.question_id
            for item in questionnaire.responses
            if item.response_status not in {
                "NOT_ANSWERED",
                "NEEDS_CLARIFICATION",
            }
        }
        return bool(required_ids) and required_ids.issubset(completed_ids)

    @staticmethod
    def _latest_by(items: Iterable[Any], *, key: Any) -> dict[Any, Any]:
        latest: dict[Any, Any] = {}
        for item in items:
            item_key = key(item)
            if item_key not in latest or item.id > latest[item_key].id:
                latest[item_key] = item
        return latest

    @staticmethod
    def _percentage(count: int, denominator: int) -> float | None:
        if denominator == 0:
            return None
        return round(count / denominator * 100, 4)

    @staticmethod
    def _funnel_stage(name: str, count: int) -> dict[str, Any]:
        return {
            "stage": name,
            "count": count,
            "record_scope": "Stored and relationship-verified synthetic records.",
        }

    def _age_bands(
        self, requested: list[dict[str, Any]] | None
    ) -> list[tuple[str, int | None, int | None]]:
        if not requested:
            return list(DEFAULT_AGE_BANDS)
        bands = []
        for item in requested:
            label = item.get("label")
            minimum = item.get("minimum")
            maximum = item.get("maximum")
            if not label:
                raise StudyIntelligenceValidationError(
                    "Every configured age band requires a label."
                )
            if label != "Unknown":
                if (
                    not isinstance(minimum, int)
                    or not isinstance(maximum, int)
                    or minimum < 0
                    or maximum < minimum
                ):
                    raise StudyIntelligenceValidationError(
                        "Age bands require non-negative integer minimum and maximum values."
                    )
            bands.append((label, minimum, maximum))
        if len({label for label, _, _ in bands}) != len(bands):
            raise StudyIntelligenceValidationError(
                "Configured age-band labels must be unique."
            )
        if not any(label == "Unknown" for label, _, _ in bands):
            bands.append(("Unknown", None, None))
        return bands

    @staticmethod
    def _categories(
        patients: list[SyntheticPatientProfile],
        dimension: str,
        bands: list[tuple[str, int | None, int | None]],
    ) -> list[str]:
        values = {
            StudyIntelligenceService._category(item, dimension, bands)
            for item in patients
        }
        return sorted(values, key=lambda item: (item == "Unknown", item))

    @staticmethod
    def _category(
        patient: SyntheticPatientProfile,
        dimension: str,
        bands: list[tuple[str, int | None, int | None]],
    ) -> str:
        if dimension == "AGE_GROUP":
            for label, minimum, maximum in bands:
                if minimum is None or maximum is None:
                    continue
                if minimum <= patient.age <= maximum:
                    return label
            return "Unknown"
        value = {
            "SEX_RECORDED": patient.sex_recorded,
            "GENDER_IDENTITY": patient.gender_identity,
            "BROAD_REGION": patient.broad_region,
        }[dimension]
        return value if value else "Unknown"

    @staticmethod
    def _site_value(profile: SiteReadinessProfile, field: str) -> Any:
        if field == "participant_access_information":
            return profile.participant_access_information
        if field == "source_recruitment_status":
            return profile.source_recruitment_status
        return profile.capabilities.get(field, "UNKNOWN")

    @staticmethod
    def _temporal_count(criteria: list[EligibilityCriterion]) -> int:
        temporal_tokens = (
            "day", "week", "month", "year", "prior", "before", "after", "within",
        )
        return sum(
            any(token in item.original_text.lower() for token in temporal_tokens)
            for item in criteria
        )

    @staticmethod
    def _source_versions(
        run: MatchingRun, cohort: SyntheticCohort
    ) -> dict[str, Any]:
        return {
            "trial_retrieval_timestamp": run.trial.retrieval_timestamp.isoformat(),
            "cohort_id": cohort.cohort_id,
            "cohort_generator_version": cohort.generator_version,
            "cohort_configuration_version": cohort.generation_configuration_version,
            "extraction_id": run.extraction_id,
            "extraction_version": run.extraction_version,
            "matching_run_id": run.id,
            "matching_engine_version": run.matching_engine_version,
            "analysis_rules_version": ANALYSIS_RULES_VERSION,
            "configuration_version": CONFIGURATION_VERSION,
        }

    def _insight(
        self,
        trial: Trial,
        generation_version: int,
        *,
        key: str,
        category: str,
        title: str,
        description: str,
        severity: str,
        evidence: list[dict[str, Any]],
        method: str,
        source_module: str,
        source_ids: list[int],
        extraction_version: int | None = None,
        matching_run_id: int | None = None,
        action: str | None = None,
    ) -> StudyIntelligenceInsight:
        return StudyIntelligenceInsight(
            trial_id=trial.id,
            nct_id=trial.nct_id,
            insight_key=key,
            generation_version=generation_version,
            category=category,
            title=title,
            description=description,
            severity=severity,
            evidence_records=evidence,
            calculation_method=method,
            source_module=source_module,
            source_record_ids=source_ids,
            extraction_version=extraction_version,
            matching_run_id=matching_run_id,
            analysis_version=ANALYSIS_RULES_VERSION,
            limitations=[
                "This deterministic insight is based only on the linked records.",
                "It is not clinical validation, a medical decision, or a recruitment prediction.",
            ],
            suggested_research_action=(
                action
                or "Review the linked source records and involve a qualified human researcher."
            ),
        )

    def _latest_or_get(
        self, model: type[Any], record_id: int | None, nct_id: str, condition: Any
    ) -> Any | None:
        if record_id:
            record = self.db.get(model, record_id)
            if record is None or record.nct_id != nct_id:
                raise AnalysisNotFoundError(
                    "The selected evidence analysis is invalid for this trial."
                )
            return record
        return self._latest(model, condition)

    def _latest(self, model: type[Any], condition: Any) -> Any | None:
        return (
            self.db.query(model)
            .filter(condition)
            .order_by(model.created_at.desc(), model.id.desc())
            .first()
        )

    @staticmethod
    def _analysis_dict(record: Any | None) -> dict[str, Any] | None:
        if record is None:
            return None
        data = {
            column.name: getattr(record, column.name)
            for column in record.__table__.columns
        }
        return data

    @staticmethod
    def _dashboard_warnings(
        diversity: DiversityAnalysis | None,
        feasibility: RecruitmentFeasibilityAnalysis | None,
        protocol: ProtocolComplexityAnalysis | None,
    ) -> list[str]:
        warnings = []
        if diversity is None:
            warnings.append("No diversity analysis snapshot is stored.")
        if feasibility is None:
            warnings.append("No recruitment feasibility snapshot is stored.")
        if protocol is None:
            warnings.append("No protocol complexity snapshot is stored.")
        return warnings
