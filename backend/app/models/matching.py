from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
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
from app.models.criteria import EligibilityCriterion, EligibilityExtraction
from app.models.synthetic import SyntheticPatientProfile
from app.models.trial import Trial, utc_now


class MatchingRun(Base):
    __tablename__ = "matching_runs"
    __table_args__ = (
        Index("ix_matching_runs_nct_timestamp", "nct_id", "run_timestamp"),
        CheckConstraint(
            "patient_count >= 1",
            name="ck_matching_runs_patient_count_positive",
        ),
        CheckConstraint(
            "criteria_count >= 1",
            name="ck_matching_runs_criteria_count_positive",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trial_id: Mapped[int] = mapped_column(
        ForeignKey("trials.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    extraction_id: Mapped[int] = mapped_column(
        ForeignKey("eligibility_extractions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    nct_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    extraction_version: Mapped[int] = mapped_column(Integer, nullable=False)
    matching_engine_version: Mapped[str] = mapped_column(String(32), nullable=False)
    run_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    patient_count: Mapped[int] = mapped_column(Integer, nullable=False)
    criteria_count: Mapped[int] = mapped_column(Integer, nullable=False)
    run_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    trial: Mapped[Trial] = relationship()
    extraction: Mapped[EligibilityExtraction] = relationship()
    patient_results: Mapped[list["PatientMatchingResult"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        order_by="PatientMatchingResult.id",
    )


class PatientMatchingResult(Base):
    __tablename__ = "patient_matching_results"
    __table_args__ = (
        UniqueConstraint(
            "matching_run_id",
            "patient_id",
            name="uq_patient_matching_run_patient",
        ),
        Index(
            "ix_patient_matching_results_patient_classification",
            "patient_id",
            "overall_classification",
        ),
        CheckConstraint(
            "overall_classification IN "
            "('POTENTIAL_MATCH', 'NEEDS_REVIEW', 'NOT_MATCHED')",
            name="ck_patient_matching_result_classification",
        ),
        CheckConstraint(
            "met_count >= 0 AND not_met_count >= 0 AND unknown_count >= 0 "
            "AND needs_review_count >= 0",
            name="ck_patient_matching_result_counts_nonnegative",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    matching_run_id: Mapped[int] = mapped_column(
        ForeignKey("matching_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    synthetic_patient_pk: Mapped[int] = mapped_column(
        ForeignKey("synthetic_patient_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    patient_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    overall_classification: Mapped[str] = mapped_column(String(32), nullable=False)
    met_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    not_met_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unknown_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    needs_review_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    evaluation_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    run: Mapped[MatchingRun] = relationship(back_populates="patient_results")
    synthetic_patient: Mapped[SyntheticPatientProfile] = relationship()
    criterion_results: Mapped[list["CriterionMatchingResult"]] = relationship(
        back_populates="patient_result",
        cascade="all, delete-orphan",
        order_by="CriterionMatchingResult.id",
    )


class CriterionMatchingResult(Base):
    __tablename__ = "criterion_matching_results"
    __table_args__ = (
        UniqueConstraint(
            "patient_matching_result_id",
            "criterion_id",
            name="uq_criterion_matching_patient_criterion",
        ),
        Index(
            "ix_criterion_matching_results_patient_status",
            "patient_matching_result_id",
            "criterion_status",
        ),
        CheckConstraint(
            "criterion_status IN ('MET', 'NOT_MET', 'UNKNOWN', 'NEEDS_REVIEW')",
            name="ck_criterion_matching_result_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_matching_result_id: Mapped[int] = mapped_column(
        ForeignKey("patient_matching_results.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    criterion_id: Mapped[int] = mapped_column(
        ForeignKey("eligibility_criteria.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    criterion_status: Mapped[str] = mapped_column(String(32), nullable=False)
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_text: Mapped[str] = mapped_column(Text, nullable=False)
    criterion_type: Mapped[str] = mapped_column(String(16), nullable=False)
    clinical_category: Mapped[str] = mapped_column(String(32), nullable=False)
    patient_value: Mapped[str | None] = mapped_column(Text)
    patient_unit: Mapped[str | None] = mapped_column(String(32))
    criterion_threshold: Mapped[str | None] = mapped_column(Text)
    comparison_operator: Mapped[str | None] = mapped_column(String(16))
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    review_reason: Mapped[str | None] = mapped_column(Text)
    evaluation_method: Mapped[str] = mapped_column(String(64), nullable=False)
    matching_engine_version: Mapped[str] = mapped_column(String(32), nullable=False)
    source_extraction_version: Mapped[int] = mapped_column(Integer, nullable=False)
    provenance: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    patient_result: Mapped[PatientMatchingResult] = relationship(
        back_populates="criterion_results"
    )
    criterion: Mapped[EligibilityCriterion] = relationship()
