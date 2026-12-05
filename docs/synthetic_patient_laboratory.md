# Synthetic Patient Laboratory

## Purpose

Module 3 generates fictional patient profiles for software testing and research
support. It does not load real patient data, contact an EHR, perform eligibility
matching, recommend treatment, or make clinical decisions.

> Synthetic data for research and software testing only. Not real patient
> information.

The generated distributions are illustrative testing configurations, not
estimates of disease prevalence or a representation of a real population.

## Architecture

The module extends the existing FastAPI and SQLAlchemy application:

- `schemas/synthetic_schema.py` defines request and response models.
- `services/synthetic_generation_service.py` generates deterministic profiles.
- `services/synthetic_validation_service.py` validates profiles without
  changing source values.
- `models/synthetic.py` defines cohort and queryable patient child tables.
- `api/synthetic.py` provides cohort, patient, validation, filtering, and
  deletion endpoints.

Generation completes before persistence. Invalid generated output is rejected
with a structured error. Database writes use a single transaction per cohort.
Deleting a cohort cascades only to records owned by that synthetic cohort.

## Supported scenarios

The initial scenarios are:

- `T2DM`: Type 2 diabetes, renal function, glycemic values, BMI, medications,
  and explicit condition-history statuses.
- `CKD`: chronic kidney disease, eGFR, creatinine, hemoglobin, potassium, and
  explicit diabetes/hypertension statuses. CKD stage is left missing because no
  staging rule is configured.
- `HYPERTENSION`: systolic and diastolic blood pressure, BMI, medications, and
  explicit diabetes/CKD statuses.
- `GENERAL_COHORT`: a mixed synthetic cohort with multiple diagnosis and lab
  options plus explicit missing values. It is not a representative population.

## Profile types

The laboratory supports these software-testing categories:

- `BASIC`
- `COMPLETE`
- `INCOMPLETE`
- `MULTIPLE_COMORBIDITY`
- `BOUNDARY_VALUE`
- `COMPLEX`

These names describe generated-data shape, not clinical classifications.

## Synthetic data safety

- All records are fictional.
- Every persisted cohort and patient has `is_synthetic = true`.
- IDs use `SYN-COHORT-...` and `SYN-PAT-...`.
- Names, contact details, postal addresses, government IDs, and medical record
  numbers are not generated.
- Sex recorded on the profile and gender identity are independent fields.
- Unknown values remain `UNKNOWN`; they are not converted to `NO`.
- Missing measurements have a null value and `is_missing = true`.
- Units are retained without conversion, and no reference range is invented.
- No generated measurement is described as originating from a laboratory
  report.
- No hospital, insurance, EHR, or external patient data is used.

## Generation workflow

1. Validate the scenario, profile type, patient count, and optional seed.
2. Build a local `random.Random` from the supplied seed.
3. Generate profiles using the scenario's illustrative configuration.
4. Attach field-level provenance and explicit missing-value provenance.
5. Derive BMI only when valid height and weight are present.
6. Validate the complete cohort without modifying source values.
7. Save the cohort and child records in one transaction.

Patient counts are limited to 500. If no seed is supplied, a secure random seed
is created and returned in the response so the run remains traceable.

## Reproducibility and provenance

The same version, configuration, seed, timestamp input, and cohort token produce
the same profiles. Ordinary API calls have a current generation timestamp and a
unique cohort token, while their clinical values remain reproducible from the
recorded seed and configuration.

Every diagnosis, laboratory measurement, medication, and profile field group
has provenance. Provenance records include:

- generation method;
- scenario;
- random seed;
- generator version;
- generation timestamp;
- `GENERATED`, `DERIVED`, `CONFIGURED`, or `MISSING`;
- source field, where a value is derived.

BMI is derived from `height_cm` and `weight_kg`, records both as source fields,
and is calculated only when both are valid and present.

## Validation

Validation is non-mutating and reports:

- `is_valid`;
- `errors`;
- `warnings`;
- validation version.

Rules cover synthetic flags, synthetic IDs, configured age bounds, unique IDs,
numeric laboratories, unit compatibility, explicit missingness, positive
anthropometrics, correct derived BMI, diagnosis categories, medication
statuses, provenance, and prohibited personal fields. Warnings, including
explicit `UNKNOWN` values, are not promoted to errors.

## Database tables

- `synthetic_cohorts`
- `synthetic_patient_profiles`
- `synthetic_diagnoses`
- `synthetic_laboratory_measurements`
- `synthetic_medications`

Diagnoses, labs, and medications remain queryable child tables. Structured
anthropometrics, medical history, profile provenance, generation configuration,
and validation summaries use JSON columns for cross-database portability.

## API endpoints

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/api/synthetic/cohorts/generate` | Generate and persist a cohort |
| GET | `/api/synthetic/cohorts` | List cohorts with pagination |
| GET | `/api/synthetic/cohorts/{cohort_id}` | Get cohort details |
| GET | `/api/synthetic/cohorts/{cohort_id}/patients` | List/filter patients |
| GET | `/api/synthetic/patients/{patient_id}` | Get a patient profile |
| POST | `/api/synthetic/patients/{patient_id}/validate` | Revalidate a patient |
| POST | `/api/synthetic/cohorts/{cohort_id}/validate` | Revalidate a cohort |
| DELETE | `/api/synthetic/cohorts/{cohort_id}` | Delete only one cohort |

Patient-list filters include diagnosis text, minimum/maximum age, profile
type, and data completeness. Responses include the synthetic-data warning.

## Tests

Run:

```bash
PYTHONPATH=backend .venv/bin/pytest -q backend/tests
PYTHONPATH=backend .venv/bin/python -m compileall -q backend/app backend/tests
git diff --check
```

## Limitations and future modules

- The values are not sampled from real-world patient distributions.
- No formal terminology, ICD code, lab reference-range, or clinical-staging
  validation is claimed.
- CKD staging is not derived or generated by default.
- A generated profile is not evidence that a condition or treatment is
  appropriate for a real person.
- Module 3 intentionally does not implement eligibility matching. That belongs
  to a later, separately reviewed module.
