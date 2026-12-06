from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.db.database import get_db
from app.api.dependencies import require_application_access
from app.models.synthetic import (
    SyntheticCohort,
    SyntheticDiagnosis,
    SyntheticLaboratoryMeasurement,
    SyntheticMedication,
    SyntheticPatientProfile,
)
from app.schemas.synthetic_schema import (
    CohortDetailResponse,
    CohortGenerationRequest,
    CohortGenerationResponse,
    CohortListResponse,
    CohortSummary,
    CohortValidationResponse,
    PatientListResponse,
    PatientValidationResponse,
    SyntheticPatientProfile as PatientSchema,
    ValidationResult,
)
from app.services.synthetic_generation_service import (
    GENERATION_CONFIGURATION_VERSION,
    GENERATOR_VERSION,
    SyntheticProfileGenerator,
)
from app.services.synthetic_validation_service import SyntheticProfileValidator


router = APIRouter(
    prefix="/api/synthetic",
    tags=["synthetic-patients"],
    dependencies=[Depends(require_application_access)],
)
logger = logging.getLogger(__name__)


def _database_exception() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail={
            "code": "database_unavailable",
            "message": "The synthetic data operation could not be completed.",
        },
    )


def _not_found(kind: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={
            "code": f"{kind}_not_found",
            "message": f"The requested synthetic {kind} was not found.",
        },
    )


def _profile_query(db: Session):
    return db.query(SyntheticPatientProfile).options(
        selectinload(SyntheticPatientProfile.diagnoses),
        selectinload(SyntheticPatientProfile.laboratory_measurements),
        selectinload(SyntheticPatientProfile.medications),
    )


def _profile_schema(record: SyntheticPatientProfile) -> PatientSchema:
    return PatientSchema.model_validate(
        {
            "patient_id": record.patient_id,
            "cohort_id": record.cohort_id,
            "profile_type": record.profile_type,
            "age": record.age,
            "sex_recorded": record.sex_recorded,
            "gender_identity": record.gender_identity,
            "broad_region": record.broad_region,
            "is_synthetic": record.is_synthetic,
            "generated_at": record.generated_at,
            "generator_version": record.generator_version,
            "generation_configuration_version": record.generation_configuration_version,
            "random_seed": record.random_seed,
            "diagnoses": [
                {
                    "name": item.name,
                    "category": item.category,
                    "is_primary": item.is_primary,
                    "status": item.status,
                    "duration_months": item.duration_months,
                    "severity_or_stage": item.severity_or_stage,
                    "provenance": item.provenance,
                }
                for item in record.diagnoses
            ],
            "laboratory_measurements": [
                {
                    "parameter": item.parameter,
                    "value": item.value,
                    "unit": item.unit,
                    "measurement_time": item.measurement_time,
                    "reference_range": item.reference_range,
                    "is_missing": item.is_missing,
                    "provenance": item.provenance,
                }
                for item in record.laboratory_measurements
            ],
            "medications": [
                {
                    "name": item.name,
                    "category": item.category,
                    "status": item.status,
                    "duration_months": item.duration_months,
                    "start_time": item.start_time,
                    "end_time": item.end_time,
                    "is_missing": item.is_missing,
                    "provenance": item.provenance,
                }
                for item in record.medications
            ],
            "anthropometrics": record.anthropometrics,
            "medical_history": record.medical_history,
            "field_provenance": record.field_provenance,
            "data_completeness": record.data_completeness,
        }
    )


def _cohort_summary(record: SyntheticCohort) -> CohortSummary:
    return CohortSummary(
        cohort_id=record.cohort_id,
        scenario=record.scenario,
        profile_type=record.profile_type,
        requested_patient_count=record.requested_patient_count,
        generated_patient_count=record.generated_patient_count,
        random_seed=record.random_seed,
        generator_version=record.generator_version,
        validation=ValidationResult.model_validate(record.validation_summary),
        created_at=record.created_at,
        is_synthetic=record.is_synthetic,
    )


def _persist_profile(
    cohort: SyntheticCohort,
    profile: PatientSchema,
) -> SyntheticPatientProfile:
    record = SyntheticPatientProfile(
        patient_id=profile.patient_id,
        cohort_id=profile.cohort_id,
        profile_type=profile.profile_type,
        age=profile.age,
        sex_recorded=profile.sex_recorded,
        gender_identity=profile.gender_identity,
        broad_region=profile.broad_region,
        is_synthetic=True,
        generated_at=profile.generated_at,
        generator_version=profile.generator_version,
        generation_configuration_version=profile.generation_configuration_version,
        random_seed=profile.random_seed,
        anthropometrics=profile.anthropometrics,
        medical_history=profile.medical_history,
        field_provenance={
            key: value.model_dump(mode="json")
            for key, value in profile.field_provenance.items()
        },
        data_completeness=profile.data_completeness,
    )
    record.diagnoses = [
        SyntheticDiagnosis(
            name=item.name,
            category=item.category,
            is_primary=item.is_primary,
            status=item.status,
            duration_months=item.duration_months,
            severity_or_stage=item.severity_or_stage,
            provenance=item.provenance.model_dump(mode="json"),
        )
        for item in profile.diagnoses
    ]
    record.laboratory_measurements = [
        SyntheticLaboratoryMeasurement(
            parameter=item.parameter,
            value=item.value,
            unit=item.unit,
            measurement_time=item.measurement_time,
            reference_range=item.reference_range,
            is_missing=item.is_missing,
            provenance=item.provenance.model_dump(mode="json"),
        )
        for item in profile.laboratory_measurements
    ]
    record.medications = [
        SyntheticMedication(
            name=item.name,
            category=item.category,
            status=item.status,
            duration_months=item.duration_months,
            start_time=item.start_time,
            end_time=item.end_time,
            is_missing=item.is_missing,
            provenance=item.provenance.model_dump(mode="json"),
        )
        for item in profile.medications
    ]
    record.cohort = cohort
    return record


@router.post(
    "/cohorts/generate",
    response_model=CohortGenerationResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_cohort(
    request: CohortGenerationRequest,
    db: Session = Depends(get_db),
) -> CohortGenerationResponse:
    generator = SyntheticProfileGenerator()
    validator = SyntheticProfileValidator()
    cohort_id, seed, profiles, configuration = generator.generate_cohort(request)
    validation = validator.validate_cohort(profiles)
    if not validation.is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "synthetic_validation_failed",
                "message": "The generated synthetic cohort did not pass validation.",
                "errors": validation.errors,
            },
        )
    cohort = SyntheticCohort(
        cohort_id=cohort_id,
        scenario=request.scenario,
        profile_type=request.profile_type,
        requested_patient_count=request.patient_count,
        generated_patient_count=len(profiles),
        random_seed=seed,
        generator_version=GENERATOR_VERSION,
        generation_configuration_version=GENERATION_CONFIGURATION_VERSION,
        generation_configuration=configuration,
        validation_summary=validation.model_dump(),
        is_synthetic=True,
    )
    cohort.patients = [_persist_profile(cohort, profile) for profile in profiles]
    try:
        db.add(cohort)
        db.commit()
        db.refresh(cohort)
    except SQLAlchemyError as exc:
        logger.error(
            "Database operation failed while generating a synthetic cohort (error type: %s).",
            type(exc).__name__,
        )
        db.rollback()
        raise _database_exception() from exc
    return CohortGenerationResponse(
        cohort_id=cohort.cohort_id,
        scenario=cohort.scenario,
        profile_type=cohort.profile_type,
        requested_patient_count=cohort.requested_patient_count,
        generated_patient_count=cohort.generated_patient_count,
        validation=validation,
        random_seed=cohort.random_seed,
        generator_version=cohort.generator_version,
        created_at=cohort.created_at,
    )


@router.get("/cohorts", response_model=CohortListResponse)
def list_cohorts(
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db: Session = Depends(get_db),
) -> CohortListResponse:
    try:
        query = db.query(SyntheticCohort)
        total = query.count()
        records = (
            query.order_by(SyntheticCohort.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
    except SQLAlchemyError as exc:
        logger.error(
            "Database operation failed while listing synthetic cohorts (error type: %s).",
            type(exc).__name__,
        )
        raise _database_exception() from exc
    return CohortListResponse(
        items=[_cohort_summary(item) for item in records],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/cohorts/{cohort_id}", response_model=CohortDetailResponse)
def get_cohort(
    cohort_id: str,
    db: Session = Depends(get_db),
) -> CohortDetailResponse:
    try:
        record = (
            db.query(SyntheticCohort)
            .filter(SyntheticCohort.cohort_id == cohort_id)
            .one_or_none()
        )
    except SQLAlchemyError as exc:
        logger.error(
            "Database operation failed while retrieving synthetic cohort %s (error type: %s).",
            cohort_id,
            type(exc).__name__,
        )
        raise _database_exception() from exc
    if record is None:
        raise _not_found("cohort")
    summary = _cohort_summary(record)
    return CohortDetailResponse(
        **summary.model_dump(),
        generation_configuration=record.generation_configuration,
    )


@router.get("/cohorts/{cohort_id}/patients", response_model=PatientListResponse)
def list_cohort_patients(
    cohort_id: str,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    diagnosis: Annotated[str | None, Query()] = None,
    age_min: Annotated[int | None, Query(ge=0, le=120)] = None,
    age_max: Annotated[int | None, Query(ge=0, le=120)] = None,
    profile_type: Annotated[str | None, Query()] = None,
    data_completeness: Annotated[str | None, Query()] = None,
    db: Session = Depends(get_db),
) -> PatientListResponse:
    try:
        if (
            db.query(SyntheticCohort.id)
            .filter(SyntheticCohort.cohort_id == cohort_id)
            .first()
            is None
        ):
            raise _not_found("cohort")
        query = _profile_query(db).filter(
            SyntheticPatientProfile.cohort_id == cohort_id
        )
        if diagnosis is not None:
            query = query.join(SyntheticDiagnosis).filter(
                SyntheticDiagnosis.name.ilike(f"%{diagnosis}%")
            )
        if age_min is not None:
            query = query.filter(SyntheticPatientProfile.age >= age_min)
        if age_max is not None:
            query = query.filter(SyntheticPatientProfile.age <= age_max)
        if profile_type is not None:
            query = query.filter(SyntheticPatientProfile.profile_type == profile_type)
        if data_completeness is not None:
            query = query.filter(
                SyntheticPatientProfile.data_completeness == data_completeness
            )
        query = query.distinct()
        total = query.count()
        records = (
            query.order_by(SyntheticPatientProfile.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        logger.error(
            "Database operation failed while listing synthetic patients for cohort %s (error type: %s).",
            cohort_id,
            type(exc).__name__,
        )
        raise _database_exception() from exc
    return PatientListResponse(
        items=[_profile_schema(item) for item in records],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/patients/{patient_id}", response_model=PatientSchema)
def get_patient(
    patient_id: str,
    db: Session = Depends(get_db),
) -> PatientSchema:
    try:
        record = (
            _profile_query(db)
            .filter(SyntheticPatientProfile.patient_id == patient_id)
            .one_or_none()
        )
    except SQLAlchemyError as exc:
        logger.error(
            "Database operation failed while retrieving synthetic patient %s (error type: %s).",
            patient_id,
            type(exc).__name__,
        )
        raise _database_exception() from exc
    if record is None:
        raise _not_found("patient")
    return _profile_schema(record)


@router.post(
    "/patients/{patient_id}/validate",
    response_model=PatientValidationResponse,
)
def validate_patient(
    patient_id: str,
    db: Session = Depends(get_db),
) -> PatientValidationResponse:
    profile = get_patient(patient_id, db)
    validation = SyntheticProfileValidator().validate_profile(profile)
    return PatientValidationResponse(patient_id=patient_id, validation=validation)


@router.post(
    "/cohorts/{cohort_id}/validate",
    response_model=CohortValidationResponse,
)
def validate_cohort(
    cohort_id: str,
    db: Session = Depends(get_db),
) -> CohortValidationResponse:
    try:
        cohort_exists = (
            db.query(SyntheticCohort.id)
            .filter(SyntheticCohort.cohort_id == cohort_id)
            .first()
            is not None
        )
        records = (
            _profile_query(db)
            .filter(SyntheticPatientProfile.cohort_id == cohort_id)
            .all()
        )
    except SQLAlchemyError as exc:
        logger.error(
            "Database operation failed while validating synthetic cohort %s (error type: %s).",
            cohort_id,
            type(exc).__name__,
        )
        raise _database_exception() from exc
    if not cohort_exists:
        raise _not_found("cohort")
    profiles = [_profile_schema(item) for item in records]
    validation = SyntheticProfileValidator().validate_cohort(profiles)
    return CohortValidationResponse(
        cohort_id=cohort_id,
        patient_count=len(profiles),
        valid_patient_count=sum(
            SyntheticProfileValidator().validate_profile(item).is_valid
            for item in profiles
        ),
        validation=validation,
    )


@router.delete(
    "/cohorts/{cohort_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    response_class=Response,
)
def delete_cohort(
    cohort_id: str,
    db: Session = Depends(get_db),
) -> None:
    try:
        cohort = (
            db.query(SyntheticCohort)
            .filter(SyntheticCohort.cohort_id == cohort_id)
            .one_or_none()
        )
        if cohort is None:
            raise _not_found("cohort")
        db.delete(cohort)
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        logger.error(
            "Database operation failed while deleting synthetic cohort %s (error type: %s).",
            cohort_id,
            type(exc).__name__,
        )
        db.rollback()
        raise _database_exception() from exc
