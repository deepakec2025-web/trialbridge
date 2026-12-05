# Module 2: Eligibility Criteria Extraction

## Scope and safety

Module 2 converts protocol eligibility text into a deterministic, structured
representation for later research workflows. It does **not** use an LLM or
external paid AI service. It is a research-support prototype, not a validated
clinical decision system, and it must not be used to accept or exclude a
patient.

Original ClinicalTrials.gov eligibility text is stored unchanged. The extractor
never relaxes criteria, invents values or establishes clinical validity.
Uncertain output is explicitly marked for human review.

## Workflow

1. Fetch the trial through the existing ClinicalTrials.gov integration.
2. Persist the trial using the existing Module 1 upsert path.
3. Preserve the original eligibility string.
4. Normalize only a processing copy of the text.
5. Recognize inclusion and exclusion headings.
6. Split supported lists and safe semicolon-delimited clauses.
7. Classify category, clinical concept, numeric expression and logical marker.
8. Assign deterministic confidence and a review status.
9. Store an append-only extraction version and its criteria.

Heading matching is case-insensitive and tolerates extra whitespace. Supported
headings include `Inclusion Criteria`, `Eligible participants`,
`Exclusion Criteria`, and `Patients are not eligible if`. Text without a clear
heading is retained with criterion type `UNKNOWN`; the extractor does not guess.

Numbered lists, bullet lists, and one-criterion-per-line layouts are supported.
Safe semicolon-separated clauses are split. Conditions containing explicit
`AND`/`OR` are kept together to avoid changing their clinical meaning.

## Numeric extraction

Supported operators are `>`, `<`, `>=`, `<=`, `=`, and `BETWEEN`, including the
phrases `at least`, `at most`, `minimum`, `maximum`, `no more than`, and
`not less than`. Common units such as `%`, `years`, `mL/min`, `mg/dL`, `mmol/L`,
`kg`, and `kg/m2` are retained with the threshold. Units are never inferred or
converted. A numeric value without a recognized unit is marked for review.

## Confidence and review

Confidence measures certainty in the deterministic parsing rule, not clinical
correctness. The current rules assign:

- `0.95` to a clearly extracted age threshold.
- `0.90` to a recognized, non-ambiguous category or concept.
- `0.45` to a partially extractable clinical numeric expression with concern.
- `0.30` to ambiguous, unsupported, or complex criteria.
- At most `0.40` to duplicate-looking criteria.

Missing section headings, unsupported concepts, ambiguous wording such as
"adequate", conditional statements, washout periods, combined conditions,
multiple numeric thresholds, and complex medication histories receive
`NEEDS_REVIEW`. The parser does not use confidence to infer clinical validity.

Reviewers can set `AUTO_EXTRACTED`, `NEEDS_REVIEW`, or `REJECTED` and add a note.
They cannot modify source wording through the review endpoint.

## API

- `GET /api/trials/{nct_id}/eligibility`
- `POST /api/trials/{nct_id}/extract-criteria`
- `GET /api/trials/{nct_id}/criteria`
- `GET /api/trials/{nct_id}/criteria/history`
- `GET /api/extractions/{extraction_id}`
- `PATCH /api/criteria/{criterion_id}/review`

The criteria retrieval endpoint returns the latest version unless
`?extraction_version=1` is provided. Re-extraction appends a new version and
does not overwrite a previous extraction.

## Example

```bash
curl -X POST \
  http://127.0.0.1:8000/api/trials/NCT00000000/extract-criteria \
  -H 'Content-Type: application/json' \
  -d '{}'
```

Representative response fields:

```json
{
  "nct_id": "NCT00000000",
  "extraction_id": 1,
  "extraction_version": 1,
  "extraction_method": "DETERMINISTIC_RULES",
  "extraction_status": "COMPLETED",
  "summary": {
    "total_criteria": 2,
    "inclusion_count": 1,
    "exclusion_count": 1,
    "needs_review_count": 0
  },
  "inclusion_criteria": [],
  "exclusion_criteria": [],
  "unknown_criteria": [],
  "original_eligibility_text_preserved": true
}
```

## Run and test

```bash
PYTHONPATH=backend .venv/bin/uvicorn app.main:app --reload
PYTHONPATH=backend .venv/bin/pytest -q backend/tests
```

Swagger UI is available at `http://127.0.0.1:8000/docs`.

## Known limitations

- The rules intentionally cover a small, safe terminology dictionary.
- One source sentence remains one criterion when splitting it would alter
  logical meaning.
- Diagnoses, stages, treatment histories, and complex nested conditions may be
  only partially classified.
- The parser does not compare units, normalize incompatible measurements, or
  infer missing protocol information.
- No authentication system is implemented for the development-time review
  endpoint.
- No patient matching or eligibility recommendation is performed.
