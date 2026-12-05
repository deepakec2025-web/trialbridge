from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.trial import utc_now


class StudyIntelligenceAnalysisSnapshot(Base):
    __tablename__ = "study_intelligence_analysis_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "analysis_type",
            "analysis_record_id",
            "analysis_version",
            name="uq_study_intelligence_snapshot_version",
        ),
        Index("ix_study_intelligence_snapshots_trial_type", "nct_id", "analysis_type"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trial_id: Mapped[int] = mapped_column(
        ForeignKey("trials.id", ondelete="RESTRICT"), nullable=False
    )
    nct_id: Mapped[str] = mapped_column(String(16), nullable=False)
    analysis_type: Mapped[str] = mapped_column(String(32), nullable=False)
    analysis_record_id: Mapped[int] = mapped_column(Integer, nullable=False)
    analysis_version: Mapped[int] = mapped_column(Integer, nullable=False)
    source_versions: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    selection_scope: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    analysis_rules_version: Mapped[str] = mapped_column(String(32), nullable=False)
    configuration_version: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class DiversityAnalysis(Base):
    __tablename__ = "diversity_analyses"
    __table_args__ = (
        Index("ix_diversity_analyses_scope", "nct_id", "cohort_id", "created_at"),
        CheckConstraint(
            "analysis_version >= 1",
            name="ck_diversity_analysis_version_positive",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trial_id: Mapped[int] = mapped_column(
        ForeignKey("trials.id", ondelete="RESTRICT"), nullable=False
    )
    cohort_pk: Mapped[int] = mapped_column(
        ForeignKey("synthetic_cohorts.id", ondelete="RESTRICT"), nullable=False
    )
    matching_run_id: Mapped[int] = mapped_column(
        ForeignKey("matching_runs.id", ondelete="RESTRICT"), nullable=False
    )
    extraction_id: Mapped[int] = mapped_column(
        ForeignKey("eligibility_extractions.id", ondelete="RESTRICT"), nullable=False
    )
    nct_id: Mapped[str] = mapped_column(String(16), nullable=False)
    cohort_id: Mapped[str] = mapped_column(String(32), nullable=False)
    extraction_version: Mapped[int] = mapped_column(Integer, nullable=False)
    analysis_version: Mapped[int] = mapped_column(Integer, nullable=False)
    source_versions: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    selection_scope: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    limitations: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    analysis_rules_version: Mapped[str] = mapped_column(String(32), nullable=False)
    configuration_version: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    results: Mapped[list["DiversityCategoryResult"]] = relationship(
        back_populates="analysis",
        cascade="all, delete-orphan",
    )


class DiversityCategoryResult(Base):
    __tablename__ = "diversity_category_results"
    __table_args__ = (
        UniqueConstraint(
            "analysis_id", "dimension", "category",
            name="uq_diversity_analysis_dimension_category",
        ),
        Index("ix_diversity_results_analysis_dimension", "analysis_id", "dimension"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int] = mapped_column(
        ForeignKey("diversity_analyses.id", ondelete="RESTRICT"),
        nullable=False,
    )
    dimension: Mapped[str] = mapped_column(String(32), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    cohort_count: Mapped[int] = mapped_column(Integer, nullable=False)
    cohort_percentage: Mapped[float | None] = mapped_column(Float)
    evaluated_count: Mapped[int] = mapped_column(Integer, nullable=False)
    potential_match_count: Mapped[int] = mapped_column(Integer, nullable=False)
    needs_review_count: Mapped[int] = mapped_column(Integer, nullable=False)
    not_matched_count: Mapped[int] = mapped_column(Integer, nullable=False)
    representation_difference: Mapped[float | None] = mapped_column(Float)
    denominator: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    analysis: Mapped[DiversityAnalysis] = relationship(back_populates="results")


class RecruitmentFeasibilityAnalysis(Base):
    __tablename__ = "recruitment_feasibility_analyses"
    __table_args__ = (
        Index("ix_feasibility_analyses_scope", "nct_id", "cohort_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trial_id: Mapped[int] = mapped_column(
        ForeignKey("trials.id", ondelete="RESTRICT"), nullable=False
    )
    cohort_pk: Mapped[int] = mapped_column(
        ForeignKey("synthetic_cohorts.id", ondelete="RESTRICT"), nullable=False
    )
    matching_run_id: Mapped[int] = mapped_column(
        ForeignKey("matching_runs.id", ondelete="RESTRICT"), nullable=False
    )
    extraction_id: Mapped[int] = mapped_column(
        ForeignKey("eligibility_extractions.id", ondelete="RESTRICT"), nullable=False
    )
    nct_id: Mapped[str] = mapped_column(String(16), nullable=False)
    cohort_id: Mapped[str] = mapped_column(String(32), nullable=False)
    extraction_version: Mapped[int] = mapped_column(Integer, nullable=False)
    analysis_version: Mapped[int] = mapped_column(Integer, nullable=False)
    source_versions: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    selection_scope: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    indicators: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    funnel: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    limitations: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    analysis_rules_version: Mapped[str] = mapped_column(String(32), nullable=False)
    configuration_version: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    barriers: Mapped[list["RecruitmentBarrierResult"]] = relationship(
        back_populates="analysis",
        cascade="all, delete-orphan",
    )


class RecruitmentBarrierResult(Base):
    __tablename__ = "recruitment_barrier_results"
    __table_args__ = (
        Index("ix_recruitment_barriers_analysis", "analysis_id", "frequency"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int] = mapped_column(
        ForeignKey("recruitment_feasibility_analyses.id", ondelete="RESTRICT"),
        nullable=False,
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    frequency: Mapped[int] = mapped_column(Integer, nullable=False)
    percentage: Mapped[float | None] = mapped_column(Float)
    criterion_ids: Mapped[list[int]] = mapped_column(JSON, default=list, nullable=False)
    evidence_record_ids: Mapped[list[int]] = mapped_column(
        JSON, default=list, nullable=False
    )
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    research_action: Mapped[str] = mapped_column(Text, nullable=False)
    analysis: Mapped[RecruitmentFeasibilityAnalysis] = relationship(
        back_populates="barriers"
    )


class SiteReadinessProfile(Base):
    __tablename__ = "site_readiness_profiles"
    __table_args__ = (
        UniqueConstraint(
            "nct_id", "site_key", "profile_version",
            name="uq_site_readiness_profile_version",
        ),
        Index("ix_site_readiness_profiles_trial", "nct_id", "facility_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trial_id: Mapped[int] = mapped_column(
        ForeignKey("trials.id", ondelete="RESTRICT"), nullable=False
    )
    nct_id: Mapped[str] = mapped_column(String(16), nullable=False)
    site_key: Mapped[str] = mapped_column(String(128), nullable=False)
    facility_name: Mapped[str] = mapped_column(String(256), nullable=False)
    city: Mapped[str | None] = mapped_column(String(128))
    region: Mapped[str | None] = mapped_column(String(128))
    country: Mapped[str | None] = mapped_column(String(128))
    source_recruitment_status: Mapped[str | None] = mapped_column(String(64))
    capabilities: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    participant_access_information: Mapped[str] = mapped_column(
        String(32), default="UNKNOWN", nullable=False
    )
    provenance: Mapped[str] = mapped_column(String(32), nullable=False)
    review_notes: Mapped[str | None] = mapped_column(Text)
    profile_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    last_review_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
    assessments: Mapped[list["SiteReadinessAssessment"]] = relationship(
        back_populates="profile",
    )


class SiteReadinessAssessment(Base):
    __tablename__ = "site_readiness_assessments"
    __table_args__ = (
        Index("ix_site_readiness_assessments_profile", "site_profile_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    site_profile_id: Mapped[int] = mapped_column(
        ForeignKey("site_readiness_profiles.id", ondelete="RESTRICT"), nullable=False
    )
    trial_id: Mapped[int] = mapped_column(
        ForeignKey("trials.id", ondelete="RESTRICT"), nullable=False
    )
    nct_id: Mapped[str] = mapped_column(String(16), nullable=False)
    profile_version: Mapped[int] = mapped_column(Integer, nullable=False)
    dimensions: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    missing_information: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )
    available_information: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    completeness_percentage: Mapped[float] = mapped_column(Float, nullable=False)
    manual_review_reasons: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )
    analysis_rules_version: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    profile: Mapped[SiteReadinessProfile] = relationship(back_populates="assessments")


class ProtocolComplexityAnalysis(Base):
    __tablename__ = "protocol_complexity_analyses"
    __table_args__ = (
        Index("ix_protocol_complexity_scope", "nct_id", "extraction_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trial_id: Mapped[int] = mapped_column(
        ForeignKey("trials.id", ondelete="RESTRICT"), nullable=False
    )
    extraction_id: Mapped[int] = mapped_column(
        ForeignKey("eligibility_extractions.id", ondelete="RESTRICT"), nullable=False
    )
    matching_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("matching_runs.id", ondelete="RESTRICT")
    )
    nct_id: Mapped[str] = mapped_column(String(16), nullable=False)
    extraction_version: Mapped[int] = mapped_column(Integer, nullable=False)
    analysis_version: Mapped[int] = mapped_column(Integer, nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    indicators: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    classification: Mapped[str] = mapped_column(String(48), nullable=False)
    classification_rule: Mapped[str] = mapped_column(Text, nullable=False)
    thresholds: Mapped[dict[str, int]] = mapped_column(JSON, nullable=False)
    source_versions: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    limitations: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    analysis_rules_version: Mapped[str] = mapped_column(String(32), nullable=False)
    configuration_version: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    stress_results: Mapped[list["ProtocolStressTestResult"]] = relationship(
        back_populates="analysis",
        cascade="all, delete-orphan",
    )


class ProtocolStressTestResult(Base):
    __tablename__ = "protocol_stress_test_results"
    __table_args__ = (
        UniqueConstraint(
            "analysis_id", "criterion_id",
            name="uq_protocol_stress_analysis_criterion",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int] = mapped_column(
        ForeignKey("protocol_complexity_analyses.id", ondelete="RESTRICT"),
        nullable=False,
    )
    criterion_id: Mapped[int] = mapped_column(
        ForeignKey("eligibility_criteria.id", ondelete="RESTRICT"), nullable=False
    )
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    evaluated_count: Mapped[int] = mapped_column(Integer, nullable=False)
    outcome_distribution: Mapped[dict[str, int]] = mapped_column(
        JSON, nullable=False
    )
    bottleneck_statuses: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    limitations: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    research_action: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_record_ids: Mapped[list[int]] = mapped_column(
        JSON, default=list, nullable=False
    )
    analysis: Mapped[ProtocolComplexityAnalysis] = relationship(
        back_populates="stress_results"
    )


class StudyIntelligenceInsight(Base):
    __tablename__ = "study_intelligence_insights"
    __table_args__ = (
        Index("ix_study_intelligence_insights_trial", "nct_id", "created_at"),
        CheckConstraint(
            "severity IN ('INFORMATIONAL', 'LOW', 'MODERATE', 'HIGH', "
            "'MANUAL_REVIEW_REQUIRED')",
            name="ck_study_intelligence_insight_severity",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trial_id: Mapped[int] = mapped_column(
        ForeignKey("trials.id", ondelete="RESTRICT"), nullable=False
    )
    nct_id: Mapped[str] = mapped_column(String(16), nullable=False)
    insight_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    generation_version: Mapped[int] = mapped_column(Integer, nullable=False)
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence_records: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    calculation_method: Mapped[str] = mapped_column(Text, nullable=False)
    source_module: Mapped[str] = mapped_column(String(32), nullable=False)
    source_record_ids: Mapped[list[int]] = mapped_column(
        JSON, default=list, nullable=False
    )
    extraction_version: Mapped[int | None] = mapped_column(Integer)
    matching_run_id: Mapped[int | None] = mapped_column(Integer)
    analysis_version: Mapped[str] = mapped_column(String(32), nullable=False)
    limitations: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    suggested_research_action: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
