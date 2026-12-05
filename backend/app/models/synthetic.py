from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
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


class SyntheticCohort(Base):
    __tablename__ = "synthetic_cohorts"
    __table_args__ = (
        Index("ix_synthetic_cohorts_scenario", "scenario"),
        CheckConstraint(
            "is_synthetic = 1",
            name="ck_synthetic_cohorts_is_synthetic",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    cohort_id: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False, index=True
    )
    scenario: Mapped[str] = mapped_column(String(32), nullable=False)
    profile_type: Mapped[str] = mapped_column(String(32), nullable=False)
    requested_patient_count: Mapped[int] = mapped_column(Integer, nullable=False)
    generated_patient_count: Mapped[int] = mapped_column(Integer, nullable=False)
    random_seed: Mapped[int] = mapped_column(Integer, nullable=False)
    generator_version: Mapped[str] = mapped_column(String(16), nullable=False)
    generation_configuration_version: Mapped[str] = mapped_column(
        String(16), nullable=False
    )
    generation_configuration: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False
    )
    validation_summary: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    patients: Mapped[list["SyntheticPatientProfile"]] = relationship(
        back_populates="cohort",
        cascade="all, delete-orphan",
        order_by="SyntheticPatientProfile.id",
    )


class SyntheticPatientProfile(Base):
    __tablename__ = "synthetic_patient_profiles"
    __table_args__ = (
        Index("ix_synthetic_patients_cohort_age", "cohort_pk", "age"),
        Index("ix_synthetic_patients_profile_type", "profile_type"),
        CheckConstraint(
            "is_synthetic = 1",
            name="ck_synthetic_patient_profiles_is_synthetic",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False, index=True
    )
    cohort_pk: Mapped[int] = mapped_column(
        "cohort_pk",
        ForeignKey("synthetic_cohorts.id", ondelete="CASCADE"),
        nullable=False,
    )
    cohort_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    profile_type: Mapped[str] = mapped_column(String(32), nullable=False)
    age: Mapped[int] = mapped_column(Integer, nullable=False)
    sex_recorded: Mapped[str | None] = mapped_column(String(32))
    gender_identity: Mapped[str | None] = mapped_column(String(32))
    broad_region: Mapped[str | None] = mapped_column(String(32))
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    generator_version: Mapped[str] = mapped_column(String(16), nullable=False)
    generation_configuration_version: Mapped[str] = mapped_column(
        String(16), nullable=False
    )
    random_seed: Mapped[int] = mapped_column(Integer, nullable=False)
    anthropometrics: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    medical_history: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    field_provenance: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    data_completeness: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    cohort: Mapped[SyntheticCohort] = relationship(back_populates="patients")
    diagnoses: Mapped[list["SyntheticDiagnosis"]] = relationship(
        back_populates="patient",
        cascade="all, delete-orphan",
        order_by="SyntheticDiagnosis.id",
    )
    laboratory_measurements: Mapped[list["SyntheticLaboratoryMeasurement"]] = (
        relationship(
            back_populates="patient",
            cascade="all, delete-orphan",
            order_by="SyntheticLaboratoryMeasurement.id",
        )
    )
    medications: Mapped[list["SyntheticMedication"]] = relationship(
        back_populates="patient",
        cascade="all, delete-orphan",
        order_by="SyntheticMedication.id",
    )


class SyntheticDiagnosis(Base):
    __tablename__ = "synthetic_diagnoses"
    __table_args__ = (
        Index("ix_synthetic_diagnoses_category", "category"),
        UniqueConstraint(
            "patient_pk",
            "name",
            "is_primary",
            name="uq_synthetic_diagnosis_patient_name",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_pk: Mapped[int] = mapped_column(
        ForeignKey("synthetic_patient_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    duration_months: Mapped[int | None] = mapped_column(Integer)
    severity_or_stage: Mapped[str | None] = mapped_column(String(128))
    provenance: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    patient: Mapped[SyntheticPatientProfile] = relationship(back_populates="diagnoses")


class SyntheticLaboratoryMeasurement(Base):
    __tablename__ = "synthetic_laboratory_measurements"
    __table_args__ = (
        Index(
            "ix_synthetic_labs_parameter_value",
            "parameter",
            "value",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_pk: Mapped[int] = mapped_column(
        ForeignKey("synthetic_patient_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    parameter: Mapped[str] = mapped_column(String(64), nullable=False)
    value: Mapped[float | None] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    measurement_time: Mapped[str | None] = mapped_column(String(64))
    reference_range: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    is_missing: Mapped[bool] = mapped_column(Boolean, nullable=False)
    provenance: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    patient: Mapped[SyntheticPatientProfile] = relationship(
        back_populates="laboratory_measurements"
    )


class SyntheticMedication(Base):
    __tablename__ = "synthetic_medications"
    __table_args__ = (
        Index("ix_synthetic_medications_status", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_pk: Mapped[int] = mapped_column(
        ForeignKey("synthetic_patient_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    duration_months: Mapped[int | None] = mapped_column(Integer)
    start_time: Mapped[str | None] = mapped_column(String(64))
    end_time: Mapped[str | None] = mapped_column(String(64))
    is_missing: Mapped[bool] = mapped_column(Boolean, nullable=False)
    provenance: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    patient: Mapped[SyntheticPatientProfile] = relationship(
        back_populates="medications"
    )
