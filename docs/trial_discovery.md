# Module 1: Trial Discovery

## API endpoints

- `GET /api/trials/search`
  - Requires `condition`, `intervention`, or both.
  - Supports `page_size`, `page_token`, `exclude_unknown`, and
    `freshness_filter`.
- `GET /api/trials/{nct_id}`
  - Retrieves and stores a study. NCT IDs must match `NCT` plus eight digits.
- `GET /api/trials/{nct_id}/eligibility`
  - Returns original and cleaned eligibility text plus update/source data.
- `GET /api/trials/health`
  - Reports ClinicalTrials.gov and database availability.

Interactive Swagger documentation is available at `/docs`; the OpenAPI
document is at `/openapi.json`.

## Filtering

Only an exact `overallStatus` value of `UNKNOWN` is excluded by the unknown
status rule. Values such as `NOT_YET_RECRUITING`, `RECRUITING`, and
`COMPLETED` retain their original meaning and are never inferred from text.
The default is configurable with `EXCLUDE_UNKNOWN_BY_DEFAULT`.

The freshness filter excludes studies when `LastUpdatePostDate` is older than
the configured number of years. The default is two years and can be changed
using `CLINICALTRIALS_FRESHNESS_YEARS`. Missing or invalid update dates are
excluded when freshness filtering is active, because compliance cannot be
determined. Search metadata lists the count and reason for every exclusion.

## Eligibility cleaning

The original API eligibility string is always retained unchanged. A separate
value removes a single escaping backslash only when immediately followed by
`<`, `>`, or `=`. Other backslashes, paragraph breaks, and meaningful formatting
are preserved. This service does not interpret or extract criteria.

## Persistence

The `trials` SQLAlchemy table stores the normalized Module 1 fields, both
eligibility variants, the parsed last update date, retrieval timestamps, and
the original raw API response. `nct_id` is unique. Retrieval of an existing NCT
ID updates the record. Missing fields do not erase previously populated scalar
or collection values, although the newest raw response is retained.

PostgreSQL is the intended runtime database; configure `DATABASE_URL` as shown
in `.env.example`. A default local SQLite URL is provided only so the application
can start for evaluation and tests without PostgreSQL. Tables are created at
application startup for Module 1.

## Setup and run

From the repository root:

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env
PYTHONPATH=backend uvicorn app.main:app --reload
```

Then open `http://127.0.0.1:8000/docs`.

## Tests

Automated tests use mocked ClinicalTrials.gov responses and do not require live
network access:

```bash
. .venv/bin/activate
PYTHONPATH=backend pytest -q backend/tests
```

To manually exercise the integration:

```bash
curl 'http://127.0.0.1:8000/api/trials/search?condition=psoriasis&page_size=20'
curl 'http://127.0.0.1:8000/api/trials/NCT04080635'
curl 'http://127.0.0.1:8000/api/trials/NCT04080635/eligibility'
curl 'http://127.0.0.1:8000/api/trials/health'
```
