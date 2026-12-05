from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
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


class PrescreeningQuestionnaire(Base):
    __tablename__ = "prescreening_questionnaires"
    __table_args__ = (
        UniqueConstraint(
            "matching_run_id",
            "synthetic_patient_pk",
            "questionnaire_version",
            name="uq_prescreening_questionnaire_run_patient_version",
        ),
        Index(
            "ix_prescreening_questionnaires_trial_patient",
            "nct_id",
            "synthetic_patient_id",
        ),
        CheckConstraint(
            "questionnaire_version >= 1",
            name="ck_prescreening_questionnaire_version_positive",
        ),
        CheckConstraint(
            "questionnaire_status IN ('ACTIVE', 'ARCHIVED')",
            name="ck_prescreening_questionnaire_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trial_id: Mapped[int] = mapped_column(
        ForeignKey("trials.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    extraction_id: Mapped[int] = mapped_column(
        ForeignKey("eligibility_extractions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    matching_run_id: Mapped[int] = mapped_column(
        ForeignKey("matching_runs.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    synthetic_patient_pk: Mapped[int] = mapped_column(
        ForeignKey("synthetic_patient_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    nct_id: Mapped[str] = mapped_column(String(16), nullable=False)
    synthetic_patient_id: Mapped[str] = mapped_column(String(32), nullable=False)
    extraction_version: Mapped[int] = mapped_column(Integer, nullable=False)
    questionnaire_version: Mapped[int] = mapped_column(Integer, nullable=False)
    generation_rules_version: Mapped[str] = mapped_column(String(32), nullable=False)
    questionnaire_status: Mapped[str] = mapped_column(
        String(16), default="ACTIVE", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    questions: Mapped[list["PrescreeningQuestion"]] = relationship(
        back_populates="questionnaire",
        passive_deletes=True,
        order_by="PrescreeningQuestion.sequence",
    )
    responses: Mapped[list["PrescreeningResponse"]] = relationship(
        back_populates="questionnaire",
        order_by="PrescreeningResponse.id",
    )
    assessments: Mapped[list["PrescreeningAssessment"]] = relationship(
        back_populates="questionnaire",
        order_by="PrescreeningAssessment.id",
    )


class PrescreeningQuestion(Base):
    __tablename__ = "prescreening_questions"
    __table_args__ = (
        UniqueConstraint(
            "questionnaire_id",
            "criterion_id",
            name="uq_prescreening_question_questionnaire_criterion",
        ),
        Index("ix_prescreening_questions_questionnaire_sequence", "questionnaire_id", "sequence"),
        CheckConstraint(
            "criterion_type IN ('INCLUSION', 'EXCLUSION', 'UNKNOWN')",
            name="ck_prescreening_question_criterion_type",
        ),
        CheckConstraint(
            "response_type IN "
            "('YES_NO_UNKNOWN', 'NUMERIC', 'SINGLE_SELECT', 'MULTI_SELECT', "
            "'TEXT', 'DATE', 'NOT_APPLICABLE')",
            name="ck_prescreening_question_response_type",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    questionnaire_id: Mapped[int] = mapped_column(
        ForeignKey("prescreening_questionnaires.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    criterion_id: Mapped[int] = mapped_column(
        ForeignKey("eligibility_criteria.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    criterion_type: Mapped[str] = mapped_column(String(16), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    original_criterion_text: Mapped[str] = mapped_column(Text, nullable=False)
    display_question: Mapped[str] = mapped_column(Text, nullable=False)
    response_type: Mapped[str] = mapped_column(String(32), nullable=False)
    response_options: Mapped[list[str] | None] = mapped_column(JSON)
    is_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    manual_review_required: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    review_reason: Mapped[str | None] = mapped_column(Text)
    extraction_version: Mapped[int] = mapped_column(Integer, nullable=False)
    questionnaire_version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    questionnaire: Mapped[PrescreeningQuestionnaire] = relationship(
        back_populates="questions"
    )
    response: Mapped["PrescreeningResponse | None"] = relationship(
        back_populates="question", uselist=False
    )


class PrescreeningResponse(Base):
    __tablename__ = "prescreening_responses"
    __table_args__ = (
        UniqueConstraint(
            "questionnaire_id",
            "question_id",
            name="uq_prescreening_response_question",
        ),
        Index(
            "ix_prescreening_responses_patient_questionnaire",
            "synthetic_patient_id",
            "questionnaire_id",
        ),
        CheckConstraint(
            "response_status IN "
            "('ANSWERED', 'UNKNOWN', 'NOT_ANSWERED', 'NOT_APPLICABLE', "
            "'NEEDS_CLARIFICATION')",
            name="ck_prescreening_response_status",
        ),
        CheckConstraint(
            "response_version >= 1",
            name="ck_prescreening_response_version_positive",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    questionnaire_id: Mapped[int] = mapped_column(
        ForeignKey("prescreening_questionnaires.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    question_id: Mapped[int] = mapped_column(
        ForeignKey("prescreening_questions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    synthetic_patient_id: Mapped[str] = mapped_column(String(32), nullable=False)
    response_value: Mapped[Any | None] = mapped_column(JSON)
    response_status: Mapped[str] = mapped_column(String(32), nullable=False)
    reviewer_note: Mapped[str | None] = mapped_column(Text)
    response_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    provenance: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    questionnaire: Mapped[PrescreeningQuestionnaire] = relationship(
        back_populates="responses"
    )
    question: Mapped[PrescreeningQuestion] = relationship(back_populates="response")
    history: Mapped[list["PrescreeningResponseHistory"]] = relationship(
        back_populates="response",
        order_by="PrescreeningResponseHistory.response_version",
    )


class PrescreeningResponseHistory(Base):
    __tablename__ = "prescreening_response_history"
    __table_args__ = (
        UniqueConstraint(
            "response_id",
            "response_version",
            name="uq_prescreening_response_history_version",
        ),
        CheckConstraint(
            "response_version >= 1",
            name="ck_prescreening_response_history_version_positive",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    response_id: Mapped[int] = mapped_column(
        ForeignKey("prescreening_responses.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    response_value: Mapped[Any | None] = mapped_column(JSON)
    response_status: Mapped[str] = mapped_column(String(32), nullable=False)
    reviewer_note: Mapped[str | None] = mapped_column(Text)
    response_version: Mapped[int] = mapped_column(Integer, nullable=False)
    provenance: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    change_reason: Mapped[str | None] = mapped_column(Text)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    response: Mapped[PrescreeningResponse] = relationship(back_populates="history")


class PrescreeningAssessment(Base):
    __tablename__ = "prescreening_assessments"
    __table_args__ = (
        UniqueConstraint(
            "questionnaire_id",
            "assessment_version",
            name="uq_prescreening_assessment_questionnaire_version",
        ),
        Index(
            "ix_prescreening_assessments_matching_questionnaire",
            "matching_run_id",
            "questionnaire_id",
        ),
        CheckConstraint(
            "assessment_version >= 1",
            name="ck_prescreening_assessment_version_positive",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    questionnaire_id: Mapped[int] = mapped_column(
        ForeignKey("prescreening_questionnaires.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    matching_run_id: Mapped[int] = mapped_column(
        ForeignKey("matching_runs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    extraction_id: Mapped[int] = mapped_column(
        ForeignKey("eligibility_extractions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    questionnaire_version: Mapped[int] = mapped_column(Integer, nullable=False)
    extraction_version: Mapped[int] = mapped_column(Integer, nullable=False)
    assessment_version: Mapped[int] = mapped_column(Integer, nullable=False)
    assessment_rules_version: Mapped[str] = mapped_column(String(32), nullable=False)
    response_versions: Mapped[dict[str, int]] = mapped_column(JSON, nullable=False)
    assessed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    questionnaire: Mapped[PrescreeningQuestionnaire] = relationship(
        back_populates="assessments"
    )
    results: Mapped[list["PrescreeningAssessmentResult"]] = relationship(
        back_populates="assessment",
        passive_deletes=True,
        order_by="PrescreeningAssessmentResult.id",
    )


class PrescreeningAssessmentResult(Base):
    __tablename__ = "prescreening_assessment_results"
    __table_args__ = (
        UniqueConstraint(
            "assessment_id",
            "question_id",
            name="uq_prescreening_assessment_result_question",
        ),
        CheckConstraint(
            "assessment_status IN "
            "('CONSISTENT_WITH_MATCHING', 'POTENTIAL_DISCREPANCY', "
            "'INCOMPLETE_INFORMATION', 'MANUAL_REVIEW_REQUIRED', "
            "'NOT_ASSESSABLE')",
            name="ck_prescreening_assessment_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(
        ForeignKey("prescreening_assessments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    question_id: Mapped[int] = mapped_column(
        ForeignKey("prescreening_questions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    criterion_id: Mapped[int] = mapped_column(
        ForeignKey("eligibility_criteria.id", ondelete="RESTRICT"),
        nullable=False,
    )
    original_criterion_text: Mapped[str] = mapped_column(Text, nullable=False)
    submitted_response: Mapped[Any | None] = mapped_column(JSON)
    submitted_response_status: Mapped[str | None] = mapped_column(String(32))
    matching_status: Mapped[str] = mapped_column(String(32), nullable=False)
    assessment_status: Mapped[str] = mapped_column(String(32), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    review_required: Mapped[bool] = mapped_column(Boolean, nullable=False)
    source_extraction_version: Mapped[int] = mapped_column(Integer, nullable=False)
    matching_run_id: Mapped[int] = mapped_column(Integer, nullable=False)
    response_version: Mapped[int | None] = mapped_column(Integer)
    reviewer_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    assessment: Mapped[PrescreeningAssessment] = relationship(back_populates="results")
