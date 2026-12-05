# Module 4 Validation Report

## Scope

Validation covers deterministic criterion evaluation, inclusion/exclusion
semantics, explanations, persistence, history, API behavior, and regression
compatibility with Modules 1, 2, and 3. This is software validation only, not
clinical validation, regulatory validation, or a validation of protocol
interpretation.

## Test coverage

Module 4 adds 126 collected tests:

- 84 criterion evaluator, boundary, logical, and explanation cases;
- 20 matching service, database, history, filtering, and rollback cases;
- 22 matching API and validation cases.

Coverage includes:

- age boundary values and all supported operators;
- inclusive `BETWEEN`;
- HbA1c, glucose, creatinine, creatinine clearance, eGFR, hemoglobin, ALT,
  AST, bilirubin, platelets, and lipid comparisons;
- missing values, missing units, and incompatible units;
- explicit diagnosis, history, medication, stage, pregnancy, and breastfeeding
  states;
- unsupported diagnosis and medication conditions;
- AND, OR, NOT, inclusion, exclusion, and overall classification;
- actual-value explanations and review limitations;
- historical runs, extraction-version preservation, result snapshots, and
  restrictive foreign keys;
- request validation, endpoint retrieval, trial summaries, date filters,
  database-failure handling, and OpenAPI registration.

## Executed commands and results

```bash
PYTHONPATH=backend .venv/bin/pytest -q backend/tests
# 280 passed, 175 warnings

PYTHONPATH=backend .venv/bin/pytest --collect-only -q \
  backend/tests/test_criterion_evaluator.py \
  backend/tests/test_matching_service.py \
  backend/tests/test_matching_api.py
# 126 tests collected

.venv/bin/python -m compileall -q backend/app backend/tests
git diff --check
```

Warnings are dependency deprecations from pytest/FastAPI/asyncio; they did not
cause test failures.

## OpenAPI and startup

The application started under Uvicorn, Swagger UI loaded, and the matching run,
list, detail, patient detail, patient history, and trial summary paths were
registered in the generated OpenAPI schema. The three matching database tables
were present and SQLite `PRAGMA foreign_keys` reported `1`.

## Boundary-value findings

Tests confirm:

- age `>= 18`: 17 is `NOT_MET`, 18 and 19 are `MET`;
- age `<= 65`: 65 is `MET`, 66 is `NOT_MET`;
- age `BETWEEN 18 AND 65`: both endpoints are `MET`;
- numeric exact-equality and strict operators use Python numeric boundary
  semantics without rounding;
- no unit conversion is attempted.

## Complete workflow

The tests persist a run for two synthetic profiles against a stored trial and
extraction, retrieve the stored criterion results, start a second run, and
confirm both historical runs remain available. No external service or real
patient data is used.

## Known limitations

- Module 2's extraction often marks combined logic, ambiguous language, and
  complex protocols for review; Module 4 preserves those safeguards.
- An explicit patient diagnosis, stage, or medication record is required. The
  engine does not infer it from another observation.
- Controlled terminology is limited to the dictionaries documented in Module 4.
- Some protocol units or phrases will intentionally require review.
- SQLite foreign-key enforcement is enabled for application-created engines;
  independent test connections may need to enable it explicitly.
- PostgreSQL compatibility follows the portable SQLAlchemy model design, but no
  PostgreSQL server was run during validation.
- No clinical reviewer performed protocol-specific clinical validation.
- Matching results are not final eligibility decisions.

## Manual review requirements

Human clinical review is required for every `NEEDS_REVIEW` criterion, and for
all `POTENTIAL_MATCH`, `NEEDS_REVIEW`, or `NOT_MATCHED` outputs before any
interpretation beyond synthetic software testing. Missing values remain
uncertain and must not be treated as negative findings.
