# Synthetic Patient Data Dictionary

All fields belong to fictional records. The warning on every API representation
is: "Synthetic data for research and software testing only. Not real patient
information."

## Profile and demographic fields

| Field | Type | Allowed values / unit | Missing representation | Provenance |
| --- | --- | --- | --- | --- |
| `patient_id` | string | `SYN-PAT-...` | Never missing | Configured/generated |
| `cohort_id` | string | `SYN-COHORT-...` | Never missing | Configured/generated |
| `profile_type` | enum string | `BASIC`, `COMPLETE`, `INCOMPLETE`, `MULTIPLE_COMORBIDITY`, `BOUNDARY_VALUE`, `COMPLEX` | Never missing | Configured |
| `age` | integer | 0-120 in schema; generator default 18-85 | Not generated as missing | `field_provenance.age` |
| `sex_recorded` | string/null | `FEMALE`, `MALE`, `UNSPECIFIED` | `null` | `field_provenance.sex_recorded` |
| `gender_identity` | string/null | Independently generated value, including `UNSPECIFIED` | `null` | `field_provenance.gender_identity` |
| `broad_region` | string/null | Broad internal regions | `null` | `field_provenance.broad_region` |
| `is_synthetic` | boolean literal | Always `true` | Never missing | `field_provenance.is_synthetic` |
| `generated_at` | datetime | ISO 8601 timestamp | Never missing | Response-level generation metadata |
| `generator_version` | string | Current generator version | Never missing | Response-level generation metadata |
| `generation_configuration_version` | string | Current config version | Never missing | Response-level generation metadata |
| `random_seed` | integer | 0 through 2,147,483,647 | Never missing | Response-level reproducibility metadata |
| `data_completeness` | enum string | `BASIC`, `COMPLETE`, `INCOMPLETE` | Never missing | Generator-derived |

Sex and gender are never inferred from one another. Geography is never inferred
from either field.

## Diagnosis fields

| Field | Type | Allowed values | Missing representation |
| --- | --- | --- | --- |
| `name` | string | Controlled internal display term | Diagnosis record omitted |
| `category` | enum string | `ENDOCRINE`, `CARDIOVASCULAR`, `RENAL`, `RESPIRATORY`, `METABOLIC` | Never omitted from a record |
| `is_primary` | boolean | `true` or `false` | Never missing |
| `status` | enum string | `SYNTHETIC_CONFIRMED`, `SYNTHETIC_HISTORICAL`, `UNKNOWN` | Explicit `UNKNOWN` |
| `duration_months` | integer/null | Non-negative | `null` |
| `severity_or_stage` | string/null | Configured string; no stage is inferred | `null` |
| `provenance` | object | Provenance schema | Never missing |

Supported internal conditions are Type 2 diabetes mellitus, Type 1 diabetes
mellitus, hypertension, chronic kidney disease, heart failure, asthma, COPD,
obesity, coronary artery disease, and dyslipidemia. These are internal display
terms, not formal terminology validation or invented ICD codes.

## Laboratory fields

Each measurement has `parameter`, `value`, `unit`, `measurement_time`,
`reference_range`, `is_missing`, and `provenance`.

| Parameter | Unit |
| --- | --- |
| HbA1c | `%` |
| Fasting blood glucose | `mg/dL` |
| Serum creatinine | `mg/dL` |
| Creatinine clearance | `mL/min` |
| eGFR | `mL/min/1.73m2` |
| Hemoglobin | `g/dL` |
| ALT | `U/L` |
| AST | `U/L` |
| Total bilirubin | `mg/dL` |
| Platelet count | `10^3/uL` |
| Total cholesterol | `mg/dL` |
| LDL cholesterol | `mg/dL` |
| HDL cholesterol | `mg/dL` |
| Triglycerides | `mg/dL` |
| Potassium | `mmol/L` |
| Systolic blood pressure | `mmHg` |
| Diastolic blood pressure | `mmHg` |

The latter three are synthetic scenario observations and are not presented as
external laboratory-report data.

Missing values have `value = null`, `is_missing = true`, and `provenance = 
MISSING`. Present values are numeric, retain their original unit, and do not
receive an invented reference range or normal/abnormal label.

## Medication fields

| Field | Type | Allowed values / meaning |
| --- | --- | --- |
| `name` | string | Metformin, insulin, amlodipine, losartan, atorvastatin, aspirin, furosemide, salbutamol |
| `category` | string | Internal medication category |
| `status` | enum string | `SYNTHETIC_CURRENT`, `SYNTHETIC_HISTORICAL`, `UNKNOWN`, `MISSING` |
| `duration_months` | integer/null | Non-negative |
| `start_time` | string/null | Relative synthetic time |
| `end_time` | string/null | Relative synthetic time |
| `is_missing` | boolean | Explicit missing record status |
| `provenance` | object | Traceability metadata |

No dose, prescription, treatment recommendation, or appropriateness judgment
is generated.

## Anthropometrics

| Field | Type | Unit | Missing representation | Generation |
| --- | --- | --- | --- | --- |
| `height_cm` | number/null | cm | `null` | Generated when included |
| `weight_kg` | number/null | kg | `null` | Generated when included |
| `bmi` | number/null | kg/m2 | `null` | Derived from valid height and weight, unless separately configured |
| `height_provenance` | object | n/a | `MISSING` provenance | Generated/missing |
| `weight_provenance` | object | n/a | `MISSING` provenance | Generated/missing |
| `bmi_provenance` | object | n/a | `MISSING` provenance | Derived/missing/configured |

BMI uses `weight_kg / (height_cm / 100)^2`. Validation never changes a supplied
configured BMI.

## Medical history

History values use `YES`, `NO`, `UNKNOWN`, and `NOT_APPLICABLE`. `UNKNOWN` is not
interpreted as `NO`.

Fields include comorbidities, previous treatments, prior surgeries/procedures,
relevant history, smoking, alcohol use, pregnancy, breastfeeding, and explicit
scenario condition-status fields. Pregnancy and breastfeeding are generated
only for a relevant synthetic female-age context; otherwise they are
`NOT_APPLICABLE`.

## Provenance object

| Field | Allowed values / meaning |
| --- | --- |
| `method` | `synthetic_random_generator`, `synthetic_rule`, `missing_value` |
| `scenario` | One supported scenario |
| `random_seed` | Non-negative reproducibility seed |
| `generator_version` | Current generator version |
| `generated_at` | ISO 8601 timestamp |
| `provenance` | `GENERATED`, `DERIVED`, `CONFIGURED`, `MISSING` |
| `source_field` | Source fields for derived values; otherwise `null` |

Provenance never claims that a value came from a real patient, EHR, or
laboratory report.
