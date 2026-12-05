from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.trial import utc_now


WORKFLOW_STATUSES = (
    "IDENTIFIED",
    "INVITED_SIMULATED",
    "PRE_SCREENING_PENDING",
    "PRE_SCREENING_COMPLETED",
    "RESEARCH_REVIEW_PENDING",
    "RESEARCH_REVIEW_COMPLETED",
    "NOT_PROCEEDING",
    "WITHDRAWN_FROM_SIMULATION",
)


class RecruitmentTrackingRecord(Base):
    __tablename__ = "recruitment_tracking_records"
    __table_args__ = (
        UniqueConstraint(
            "matching_run_id",
            "synthetic_patient_id",
            name="uq_recruitment_record_matching_patient",
        ),
        Index(
            "ix_recruitment_records_trial_status",
            "nct_id",
            "current_status",
        ),
        CheckConstraint(
            "current_status IN "
            "('IDENTIFIED', 'INVITED_SIMULATED', 'PRE_SCREENING_PENDING', "
            "'PRE_SCREENING_COMPLETED', 'RESEARCH_REVIEW_PENDING', "
            "'RESEARCH_REVIEW_COMPLETED', 'NOT_PROCEEDING', "
            "'WITHDRAWN_FROM_SIMULATION')",
            name="ck_recruitment_current_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trial_id: Mapped[int] = mapped_column(
        ForeignKey("trials.id", ondelete="RESTRICT"), nullable=False
    )
    synthetic_patient_pk: Mapped[int] = mapped_column(
        ForeignKey("synthetic_patient_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    matching_run_id: Mapped[int] = mapped_column(
        ForeignKey("matching_runs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    questionnaire_id: Mapped[int] = mapped_column(
        ForeignKey("prescreening_questionnaires.id", ondelete="RESTRICT"),
        nullable=False,
    )
    assessment_id: Mapped[int] = mapped_column(
        ForeignKey("prescreening_assessments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    nct_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    synthetic_patient_id: Mapped[str] = mapped_column(
        String(32), nullable=False, index=True
    )
    cohort_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    current_status: Mapped[str] = mapped_column(
        String(40), default="IDENTIFIED", nullable=False
    )
    previous_status: Mapped[str | None] = mapped_column(String(40))
    status_changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    reviewer_note: Mapped[str | None] = mapped_column(Text)
    consent_readiness: Mapped[str] = mapped_column(
        String(32), default="NOT_APPLICABLE_SIMULATION", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    history: Mapped[list["RecruitmentStatusHistory"]] = relationship(
        back_populates="record",
        order_by="RecruitmentStatusHistory.id",
    )


class RecruitmentStatusHistory(Base):
    __tablename__ = "recruitment_status_history"
    __table_args__ = (
        Index(
            "ix_recruitment_status_history_record_changed",
            "recruitment_record_id",
            "changed_at",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    recruitment_record_id: Mapped[int] = mapped_column(
        ForeignKey("recruitment_tracking_records.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    previous_status: Mapped[str | None] = mapped_column(String(40))
    new_status: Mapped[str] = mapped_column(String(40), nullable=False)
    reviewer_note: Mapped[str | None] = mapped_column(Text)
    actor: Mapped[str] = mapped_column(
        String(64), default="SYSTEM_DEMO_REVIEWER", nullable=False
    )
    transition_reason: Mapped[str | None] = mapped_column(Text)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    record: Mapped[RecruitmentTrackingRecord] = relationship(
        back_populates="history"
    )


class ResearchReviewerNote(Base):
    __tablename__ = "research_reviewer_notes"
    __table_args__ = (
        UniqueConstraint(
            "resource_type",
            "resource_id",
            "note_version",
            name="uq_research_reviewer_note_resource_version",
        ),
        Index(
            "ix_research_reviewer_notes_resource",
            "resource_type",
            "resource_id",
        ),
        CheckConstraint(
            "resource_type IN ('RESPONSE', 'ASSESSMENT', 'RECRUITMENT_RECORD')",
            name="ck_research_reviewer_note_resource_type",
        ),
        CheckConstraint(
            "length(note_text) <= 2000",
            name="ck_research_reviewer_note_length",
        ),
        CheckConstraint(
            "note_version >= 1",
            name="ck_research_reviewer_note_version_positive",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    resource_type: Mapped[str] = mapped_column(String(32), nullable=False)
    resource_id: Mapped[int] = mapped_column(Integer, nullable=False)
    note_version: Mapped[int] = mapped_column(Integer, nullable=False)
    note_text: Mapped[str] = mapped_column(Text, nullable=False)
    actor: Mapped[str] = mapped_column(
        String(64), default="SYSTEM_DEMO_REVIEWER", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
