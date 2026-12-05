from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import JSON, Date, DateTime, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Trial(Base):
    __tablename__ = "trials"
    __table_args__ = (
        Index("ix_trials_recruitment_status", "recruitment_status"),
        Index("ix_trials_last_update_date", "last_update_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    nct_id: Mapped[str] = mapped_column(String(16), unique=True, nullable=False, index=True)
    brief_title: Mapped[str | None] = mapped_column(Text)
    official_title: Mapped[str | None] = mapped_column(Text)
    brief_summary: Mapped[str | None] = mapped_column(Text)
    study_type: Mapped[str | None] = mapped_column(String(64))
    study_phase: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    recruitment_status: Mapped[str | None] = mapped_column(String(64))
    conditions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    interventions: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    study_locations: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    original_eligibility_text: Mapped[str | None] = mapped_column(Text)
    cleaned_eligibility_text: Mapped[str | None] = mapped_column(Text)
    last_update_date: Mapped[date | None] = mapped_column(Date)
    retrieval_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    original_raw_api_response: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
    eligibility_extractions: Mapped[list["EligibilityExtraction"]] = relationship(
        back_populates="trial",
        cascade="all, delete-orphan",
        order_by="EligibilityExtraction.extraction_timestamp",
    )
