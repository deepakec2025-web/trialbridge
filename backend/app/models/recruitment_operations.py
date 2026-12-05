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
from app.models.trial import utc_now


class RecruitmentBottleneckAnalysis(Base):
    __tablename__ = "recruitment_bottleneck_analyses"
    __table_args__ = (
        Index("ix_recruitment_bottleneck_analyses_trial", "nct_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trial_id: Mapped[int] = mapped_column(
        ForeignKey("trials.id", ondelete="RESTRICT"), nullable=False
    )
    nct_id: Mapped[str] = mapped_column(String(16), nullable=False)
    matching_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("matching_runs.id", ondelete="RESTRICT")
    )
    rules_version: Mapped[str] = mapped_column(String(32), nullable=False)
    configuration: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    source_scope: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    results: Mapped[list["RecruitmentBottleneckResult"]] = relationship(
        back_populates="analysis",
        cascade="all, delete-orphan",
        order_by="RecruitmentBottleneckResult.id",
    )


class RecruitmentBottleneckResult(Base):
    __tablename__ = "recruitment_bottleneck_results"
    __table_args__ = (
        UniqueConstraint(
            "analysis_id",
            "bottleneck_key",
            name="uq_recruitment_bottleneck_analysis_key",
        ),
        Index(
            "ix_recruitment_bottleneck_results_scope",
            "nct_id",
            "category",
            "severity",
        ),
        CheckConstraint(
            "severity IN ('LOW', 'MODERATE', 'HIGH')",
            name="ck_recruitment_bottleneck_severity",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int] = mapped_column(
        ForeignKey("recruitment_bottleneck_analyses.id", ondelete="RESTRICT"),
        nullable=False,
    )
    nct_id: Mapped[str] = mapped_column(String(16), nullable=False)
    bottleneck_key: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    evidence_count: Mapped[int] = mapped_column(Integer, nullable=False)
    supporting_record_ids: Mapped[list[int]] = mapped_column(
        JSON, default=list, nullable=False
    )
    criterion_ids: Mapped[list[int]] = mapped_column(
        JSON, default=list, nullable=False
    )
    source_module: Mapped[str] = mapped_column(String(32), nullable=False)
    detection_rule: Mapped[str] = mapped_column(Text, nullable=False)
    suggested_human_action: Mapped[str] = mapped_column(Text, nullable=False)
    limitations: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    analysis: Mapped[RecruitmentBottleneckAnalysis] = relationship(
        back_populates="results"
    )


class RecruitmentReviewQueueItem(Base):
    __tablename__ = "recruitment_review_queue_items"
    __table_args__ = (
        UniqueConstraint(
            "nct_id",
            "item_category",
            "source_record_type",
            "source_record_id",
            name="uq_recruitment_review_queue_source",
        ),
        Index(
            "ix_recruitment_review_queue_study_status",
            "nct_id",
            "review_status",
            "priority",
        ),
        CheckConstraint(
            "priority IN ('LOW', 'MEDIUM', 'HIGH')",
            name="ck_recruitment_review_priority",
        ),
        CheckConstraint(
            "review_status IN ('OPEN', 'REVIEWED', 'FURTHER_INVESTIGATION')",
            name="ck_recruitment_review_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trial_id: Mapped[int] = mapped_column(
        ForeignKey("trials.id", ondelete="RESTRICT"), nullable=False
    )
    nct_id: Mapped[str] = mapped_column(String(16), nullable=False)
    synthetic_patient_id: Mapped[str | None] = mapped_column(String(32))
    item_category: Mapped[str] = mapped_column(String(64), nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    source_record_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source_record_id: Mapped[int] = mapped_column(Integer, nullable=False)
    source_module: Mapped[str] = mapped_column(String(32), nullable=False)
    review_status: Mapped[str] = mapped_column(
        String(32), default="OPEN", nullable=False
    )
    assigned_reviewer: Mapped[str | None] = mapped_column(String(64))
    review_notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
    history: Mapped[list["RecruitmentReviewHistory"]] = relationship(
        back_populates="queue_item",
        order_by="RecruitmentReviewHistory.id",
    )


class RecruitmentReviewHistory(Base):
    __tablename__ = "recruitment_review_history"
    __table_args__ = (
        Index("ix_recruitment_review_history_item", "queue_item_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    queue_item_id: Mapped[int] = mapped_column(
        ForeignKey("recruitment_review_queue_items.id", ondelete="RESTRICT"),
        nullable=False,
    )
    previous_status: Mapped[str | None] = mapped_column(String(32))
    new_status: Mapped[str] = mapped_column(String(32), nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    actor: Mapped[str] = mapped_column(
        String(64), default="SYSTEM_DEMO_REVIEWER", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    queue_item: Mapped[RecruitmentReviewQueueItem] = relationship(
        back_populates="history"
    )


class RecruitmentAction(Base):
    __tablename__ = "recruitment_actions"
    __table_args__ = (
        Index("ix_recruitment_actions_scope", "nct_id", "status", "priority"),
        CheckConstraint(
            "priority IN ('LOW', 'MEDIUM', 'HIGH')",
            name="ck_recruitment_action_priority",
        ),
        CheckConstraint(
            "status IN ('OPEN', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED')",
            name="ck_recruitment_action_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trial_id: Mapped[int] = mapped_column(
        ForeignKey("trials.id", ondelete="RESTRICT"), nullable=False
    )
    nct_id: Mapped[str] = mapped_column(String(16), nullable=False)
    bottleneck_result_id: Mapped[int | None] = mapped_column(
        ForeignKey("recruitment_bottleneck_results.id", ondelete="RESTRICT")
    )
    queue_item_id: Mapped[int | None] = mapped_column(
        ForeignKey("recruitment_review_queue_items.id", ondelete="RESTRICT")
    )
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), default="OPEN", nullable=False
    )
    assigned_reviewer: Mapped[str | None] = mapped_column(String(64))
    due_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completion_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence_references: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
    history: Mapped[list["RecruitmentActionHistory"]] = relationship(
        back_populates="action",
        order_by="RecruitmentActionHistory.id",
    )


class RecruitmentActionHistory(Base):
    __tablename__ = "recruitment_action_history"
    __table_args__ = (
        Index("ix_recruitment_action_history_action", "action_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    action_id: Mapped[int] = mapped_column(
        ForeignKey("recruitment_actions.id", ondelete="RESTRICT"), nullable=False
    )
    previous_status: Mapped[str | None] = mapped_column(String(16))
    new_status: Mapped[str] = mapped_column(String(16), nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    actor: Mapped[str] = mapped_column(
        String(64), default="SYSTEM_DEMO_REVIEWER", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    action: Mapped[RecruitmentAction] = relationship(back_populates="history")


class RecruitmentWorkspaceSnapshot(Base):
    __tablename__ = "recruitment_workspace_snapshots"
    __table_args__ = (
        Index(
            "ix_recruitment_workspace_snapshots_trial",
            "nct_id",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trial_id: Mapped[int] = mapped_column(
        ForeignKey("trials.id", ondelete="RESTRICT"), nullable=False
    )
    nct_id: Mapped[str] = mapped_column(String(16), nullable=False)
    rule_version: Mapped[str] = mapped_column(String(32), nullable=False)
    source_references: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    synthetic_data_label: Mapped[str] = mapped_column(
        String(128), default="SYNTHETIC_AND_SIMULATED_DATA_ONLY", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class RecruitmentSnapshotComparison(Base):
    __tablename__ = "recruitment_snapshot_comparisons"
    __table_args__ = (
        UniqueConstraint(
            "previous_snapshot_id",
            "current_snapshot_id",
            name="uq_recruitment_snapshot_comparison_pair",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    previous_snapshot_id: Mapped[int] = mapped_column(
        ForeignKey("recruitment_workspace_snapshots.id", ondelete="RESTRICT"),
        nullable=False,
    )
    current_snapshot_id: Mapped[int] = mapped_column(
        ForeignKey("recruitment_workspace_snapshots.id", ondelete="RESTRICT"),
        nullable=False,
    )
    rule_version: Mapped[str] = mapped_column(String(32), nullable=False)
    metrics: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    limitations: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
