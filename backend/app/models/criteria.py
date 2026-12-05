from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.trial import Trial, utc_now


class EligibilityExtraction(Base):
    __tablename__ = "eligibility_extractions"
    __table_args__ = (
        UniqueConstraint(
            "trial_id",
            "extraction_version",
            name="uq_eligibility_extractions_trial_version",
        ),
        Index("ix_eligibility_extractions_nct_id", "nct_id"),
        CheckConstraint(
            "extraction_version >= 1",
            name="ck_eligibility_extractions_version_positive",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trial_id: Mapped[int] = mapped_column(
        ForeignKey("trials.id", ondelete="CASCADE"), nullable=False, index=True
    )
    nct_id: Mapped[str] = mapped_column(String(16), nullable=False)
    original_eligibility_text: Mapped[str] = mapped_column(Text, nullable=False)
    extraction_version: Mapped[int] = mapped_column(Integer, nullable=False)
    extraction_method: Mapped[str] = mapped_column(String(64), nullable=False)
    inclusion_count: Mapped[int] = mapped_column(Integer, nullable=False)
    exclusion_count: Mapped[int] = mapped_column(Integer, nullable=False)
    needs_review_count: Mapped[int] = mapped_column(Integer, nullable=False)
    extraction_status: Mapped[str] = mapped_column(String(32), nullable=False)
    extraction_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    trial: Mapped[Trial] = relationship(back_populates="eligibility_extractions")
    criteria: Mapped[list["EligibilityCriterion"]] = relationship(
        back_populates="extraction",
        cascade="all, delete-orphan",
        order_by="EligibilityCriterion.sequence",
    )


class EligibilityCriterion(Base):
    __tablename__ = "eligibility_criteria"
    __table_args__ = (
        Index("ix_eligibility_criteria_nct_id", "nct_id"),
        CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="ck_eligibility_criteria_confidence_range",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    extraction_id: Mapped[int] = mapped_column(
        ForeignKey("eligibility_extractions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    nct_id: Mapped[str] = mapped_column(String(16), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    criterion_type: Mapped[str] = mapped_column(String(16), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_text: Mapped[str] = mapped_column(Text, nullable=False)
    extracted_value: Mapped[float | None] = mapped_column(Float)
    operator: Mapped[str | None] = mapped_column(String(16))
    unit: Mapped[str | None] = mapped_column(String(32))
    lower_bound: Mapped[float | None] = mapped_column(Float)
    upper_bound: Mapped[float | None] = mapped_column(Float)
    clinical_concept: Mapped[str | None] = mapped_column(String(128))
    logical_relationship: Mapped[str] = mapped_column(
        String(16), default="UNKNOWN", nullable=False
    )
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    review_status: Mapped[str] = mapped_column(String(32), nullable=False)
    review_reason: Mapped[str | None] = mapped_column(Text)
    reviewer_note: Mapped[str | None] = mapped_column(Text)
    extraction_method: Mapped[str] = mapped_column(String(64), nullable=False)
    extraction_version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    extraction: Mapped[EligibilityExtraction] = relationship(back_populates="criteria")
