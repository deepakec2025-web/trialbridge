# Module 4: Explainable Patient Matching

## Purpose and safety

Module 4 compares a versioned eligibility extraction from Module 2 with one or
more synthetic patient profiles from Module 3. It uses deterministic Python
rules and produces a result for every criterion. It does not call an LLM or an
external AI service, and it does not calculate an eligibility score.

> TrialBridge provides experimental, rule-based research support using
> synthetic patient data. Matching results are not final eligibility decisions
> and must not be used for actual patient recruitment or clinical
> decision-making.

Only profiles explicitly marked as synthetic are accepted. TrialBridge never
infers missing information, diagnoses a condition from a laboratory result,
infers disease stage, relaxes a criterion, converts units silently, or makes a
treatment recommendation.

## Architecture

- `models/matching.py` stores append-only runs and historical result snapshots.
- `services/criterion_evaluator.py` contains deterministic clinical-data
  comparisons.
- `services/matching_explanation_service.py` builds explanations from actual
  evaluation inputs and summarizes the overall result.
- `services/matching_service.py` validates source records, orchestrates
  evaluation, and persists each run in one transaction.
- `schemas/matching_schema.py` defines validated requests and responses.
- `api/matching.py` exposes the matching, history, and summary endpoints.

`MatchingRun` links to the existing trial and extraction. Each
`PatientMatchingResult` links to a synthetic patient. Each
`CriterionMatchingResult` links to its source criterion while also storing the
original text, normalized text, extraction version, evaluation metadata, and
explanation as a historical snapshot. Restrictive foreign keys prevent source
trials, extractions, criteria, or patient profiles from being deleted while
referenced by matching history. Deleting a matching run cascades only to its
matching result children.

## Workflow

1. Select a stored trial.
2. Select an existing extraction version.
3. Select one or more existing synthetic patient IDs.
4. Validate the trial, extraction, criteria, and synthetic-only profile flags.
5. Evaluate every criterion independently.
6. Calculate criterion counts and the overall classification.
7. Generate explanations from the values and conditions actually evaluated.
8. Persist the run and its result snapshots in one database transaction.
9. Retrieve the run, patient history, or trial summary later.

Matching never generates synthetic patients and never extracts criteria. A
missing extraction returns an error directing the caller to Module 2.

## Criterion statuses

Every criterion receives exactly one status:

- `MET`: supported deterministic evidence satisfies the criterion.
- `NOT_MET`: supported deterministic evidence does not satisfy the criterion.
  For an exclusion criterion, an explicitly recorded matching condition is a
  `NOT_MET` result.
- `UNKNOWN`: needed information is absent or explicitly unknown.
- `NEEDS_REVIEW`: the criterion is ambiguous, complex, rejected, unsupported,
  logically unsafe, or has an incompatible/missing unit.

## Overall classifications

- `POTENTIAL_MATCH`: all criteria are `MET`.
- `NEEDS_REVIEW`: there is at least one `UNKNOWN` or `NEEDS_REVIEW`, but no
  `NOT_MET`.
- `NOT_MATCHED`: there is at least one `NOT_MET`; other uncertain results remain
  visible.

An empty criteria set is rejected and can never become a potential match. No
percentage or arbitrary matching score is produced.

## Supported evaluation categories

The current deterministic rules support:

- age numeric comparisons;
- supported Module 3 laboratory parameters and numeric comparisons;
- explicit, unambiguous diagnoses from the controlled terminology;
- explicit disease stage/severity comparisons when both values are recorded;
- simple current-use medication checks;
- explicit `YES`, `NO`, `UNKNOWN`, and `NOT_APPLICABLE` medical-history fields;
- explicit pregnancy and breastfeeding status;
- explicit BMI, height, and weight comparisons.

Supported numeric operators are `>`, `>=`, `<`, `<=`, `=`, and inclusive
`BETWEEN`. Exact unit strings are required after harmless formatting
normalization. Unit conversion is never performed.

## Unsupported and review-only criteria

The engine returns `NEEDS_REVIEW` for combined AND/OR logic, unsafe NOT logic,
unknown inclusion/exclusion classification, ambiguous clinical language,
unsupported concepts, nested conditions, time-dependent treatment restrictions,
washouts, dose rules, disease staging without an explicit record, unsupported
procedure/lifestyle criteria, and incompatible units. These records include a
review reason and preserve the source criterion.

## Explanation generation

Explanations are generated from the persisted evaluation result. Numeric
explanations contain the recorded patient value, unit, threshold, and
comparison. Unknown explanations identify the absent information. Review
explanations identify the limitation and require human interpretation.
Exclusion explanations state whether the recorded condition matches the
protocol's exclusion condition. Explanations do not claim final eligibility.

## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/api/matching/run` | Evaluate selected profiles and persist a run |
| GET | `/api/matching/runs` | List runs with filters and pagination |
| GET | `/api/matching/runs/{run_id}` | Retrieve full run results |
| GET | `/api/matching/runs/{run_id}/patients/{patient_id}` | Retrieve one patient result |
| GET | `/api/matching/patients/{patient_id}/history` | Retrieve patient matching history |
| GET | `/api/matching/trials/{nct_id}/summary` | Aggregate trial matching history |

Example request:

```json
{
  "nct_id": "NCT04080635",
  "extraction_version": 1,
  "patient_ids": ["SYN-PAT-000001", "SYN-PAT-000002"]
}
```

List filters include NCT ID, patient ID, overall classification, start/end date,
page, and page size.

## Safety limitations

The dictionaries and comparisons have not been clinically validated. The
prototype does not cover every protocol phrase, medication rule, procedure,
stage, severity, or nested logical expression. A conservative
`UNKNOWN`/`NEEDS_REVIEW` result is intentional. Results must not be interpreted
as patient recruitment decisions.
