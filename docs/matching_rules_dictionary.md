# Matching Rules Dictionary

## Status assignment

| Result | Assignment rule |
| --- | --- |
| `MET` | A supported deterministic rule finds that the criterion condition is true. |
| `NOT_MET` | A supported rule finds a condition false, or finds an exclusion condition true. |
| `UNKNOWN` | Required information is absent, missing, or explicitly `UNKNOWN`. |
| `NEEDS_REVIEW` | Safe deterministic evaluation is unsupported or ambiguous. |

Missing information is never treated as a negative finding.

## Inclusion and exclusion

For a direct condition, an inclusion criterion receives `MET` when it matches
and `NOT_MET` when it does not. An exclusion criterion is inverted: a matching
exclusion condition receives `NOT_MET`, while a condition that does not match
receives `MET`. `UNKNOWN` and `NEEDS_REVIEW` are unchanged by inclusion or
exclusion classification.

## Supported categories

### Age

The profile's explicit integer age is compared with the extracted threshold in
years. Operators: `>`, `>=`, `<`, `<=`, `=`, and inclusive `BETWEEN`. Missing or
missing-unit data cannot be inferred.

### Laboratory and organ function

Supported parameters are:

- HbA1c
- fasting blood glucose
- serum creatinine
- creatinine clearance
- eGFR
- hemoglobin
- ALT
- AST
- total bilirubin
- platelet count
- lipid measurements
- potassium
- systolic and diastolic blood pressure

Only the same parameter is compared. The patient and criterion units must be
compatible. Values are never substituted, and no conversion is performed. A
missing measurement is `UNKNOWN`; an unsupported parameter or unit mismatch is
`NEEDS_REVIEW`.

### Diagnosis

The controlled dictionary maps explicit Type 2 diabetes, Type 1 diabetes,
chronic kidney disease, hypertension, heart failure, asthma, COPD, obesity,
coronary artery disease, and dyslipidemia wording. A matching explicit
diagnosis record satisfies the condition. A diagnosis that is not recorded is
`UNKNOWN`; an unsupported or ambiguous diagnosis is `NEEDS_REVIEW`. Diagnoses
are never inferred from laboratory values.

### Severity and stage

An explicit stage/severity can be compared only when the diagnosis and stage
value are both recorded in the criterion and synthetic profile. If the patient
stage is absent, the result is `UNKNOWN`. Stages are never derived from
laboratory measurements.

### Medication

The supported synthetic medication names and categories can be checked for
simple recorded current use. `SYNTHETIC_CURRENT` satisfies a current-use
condition; historical use does not. `UNKNOWN`/`MISSING` statuses remain
`UNKNOWN`. Washouts, doses, treatment history, and complex drug-class logic are
`NEEDS_REVIEW`.

### Medical history and comorbidities

Only explicit Module 3 history fields for Type 2 diabetes, chronic kidney
disease, hypertension, and dyslipidemia are interpreted. `YES`, `NO`, and
`UNKNOWN` remain distinct. `NOT_APPLICABLE` is conservatively `UNKNOWN` for
matching purposes.

### Pregnancy and breastfeeding

The explicit corresponding history field must be available. Age, sex, or
gender identity is never used to infer either condition. Missing, `UNKNOWN`, or
`NOT_APPLICABLE` states are `UNKNOWN`.

### Demographics and body measurements

Explicit BMI, height, and weight values support numeric comparisons. Explicit
sex or gender values are used only for an unambiguous direct match; no other
demographic inference is made.

## Logical operations

- A simple source criterion with `logical_relationship = UNKNOWN` may still be
  evaluated when it has one supported, unambiguous condition. Here `UNKNOWN`
  means no explicit AND/OR/NOT marker was extracted.
- `AND` and `OR` receive `NEEDS_REVIEW` because the current Module 2 record
  preserves combined text but not a safe expression tree.
- A simple, explicit NOT phrase may be inverted after evaluating its direct
  condition. Other NOT phrases receive `NEEDS_REVIEW`.
- Nested, combined, or unclear logic is never reinterpreted.

## Unit rules

Formatting-only normalization removes spaces, normalizes case, superscript
symbols, and micro symbols. It does not change measurement dimensions. Examples
such as `mL/min` and `mL/min/1.73m2` are incompatible. A missing criterion or
patient unit receives `NEEDS_REVIEW`.

## Overall classification

1. If any result is `NOT_MET`, classify `NOT_MATCHED`.
2. Otherwise, if any result is `UNKNOWN` or `NEEDS_REVIEW`, classify
   `NEEDS_REVIEW`.
3. Otherwise, if all results are `MET`, classify `POTENTIAL_MATCH`.
4. A run with zero criteria is rejected.

`POTENTIAL_MATCH` only means no mismatch was detected among implemented
deterministic criteria. It is not clinical eligibility.
