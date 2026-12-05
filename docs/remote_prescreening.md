# Module 5: Remote Pre-Screening

## Purpose

Module 5 organizes a simulated follow-up workflow after Module 4 matches a
Module 2 eligibility extraction to a Module 3 synthetic patient. It creates
source-linked questionnaires, records versioned responses, and compares those
responses with the immutable Module 4 matching evidence.

TrialBridge is a research-support prototype using synthetic data. Pre-screening
responses and recruitment statuses are simulated. This system does not
establish clinical trial eligibility, provide medical advice, obtain informed
consent, or perform actual patient recruitment.

## Architecture

- SQLAlchemy models in `backend/app/models/prescreening.py`.
- Deterministic generation in `questionnaire_generation_service.py`.
- Strict response validation and append-only response history in
  `prescreening_response_service.py`.
- Immutable consistency snapshots in `prescreening_assessment_service.py`.
- Thin FastAPI routes in `backend/app/api/prescreening.py`.
- No external LLM, communication provider, EHR integration, or patient-facing
  account is used.

## Questionnaire workflow

1. Select an existing NCT trial and synthetic patient.
2. Select a completed Module 4 matching run.
3. Verify the run contains the patient and exact Module 2 extraction version.
4. Generate one question for each extracted criterion.
5. Preserve criterion IDs, type, category, original text, and extraction
   version.
6. Mark complex, rejected, unknown, combined-logic, or unsupported criteria as
   `MANUAL_REVIEW_REQUIRED`.

Simple age, diagnosis, history, medication, pregnancy/breastfeeding, and lab
criteria use deterministic templates. Complex wording is retained verbatim and
uses text collection; it is not simplified into a clinical interpretation.
Generation rules version `1.0` is stored with each questionnaire.

Only one active questionnaire is allowed for the same trial, matching run, and
synthetic patient. A request with `new_version=true` archives the previous
version and creates a new version. Database writes are committed only after
all questions have been created.

## Response management

Supported response types are `YES_NO_UNKNOWN`, `NUMERIC`, `SINGLE_SELECT`,
`MULTI_SELECT`, `TEXT`, `DATE`, and `NOT_APPLICABLE`. Each question enforces the
correct structured representation. Missing values remain missing; `UNKNOWN`
is never converted to `NO`.

Response states are `ANSWERED`, `UNKNOWN`, `NOT_ANSWERED`, `NOT_APPLICABLE`,
and `NEEDS_CLARIFICATION`. Each update increments the current response version
and inserts an immutable history row containing the previous snapshot, reason,
actor provenance, and timestamp. Responses do not update synthetic profiles or
Module 2 source criteria.

Reviewer text is limited to 2,000 characters and checked for common direct
contact and identifier patterns. Notes on responses and assessments are stored
as append-only `research_reviewer_notes` versions under the actor label
`SYSTEM_DEMO_REVIEWER`, because authentication is not implemented.

## Consistency assessment

Assessments apply deterministic rules version `1.0`:

- no or unusable response: `INCOMPLETE_INFORMATION`;
- `UNKNOWN` or `NOT_APPLICABLE`: `INCOMPLETE_INFORMATION`;
- complex or matching `NEEDS_REVIEW`: `MANUAL_REVIEW_REQUIRED`;
- matching `UNKNOWN`: `NOT_ASSESSABLE`;
- equivalent structured evidence: `CONSISTENT_WITH_MATCHING`;
- conflicting structured evidence: `POTENTIAL_DISCREPANCY`;
- unsupported response comparison: `NOT_ASSESSABLE`.

Each result retains the exact question, criterion, response snapshot,
Module 4 status, extraction version, and matching run ID. Assessments are
immutable. A response change requires creation of a new assessment version.
The service does not calculate a score, percentage, probability, or a new
Module 4 outcome. A `POTENTIAL_DISCREPANCY` does not override a `NOT_MET`
matching result.

## API

All write routes reject unrecognized fields. Mutating list filters are
paginated. Every response includes the Module 5 research-support warning.

### Questionnaire routes

- `POST /api/prescreening/questionnaires/generate`
- `GET /api/prescreening/questionnaires`
- `GET /api/prescreening/questionnaires/{questionnaire_id}`
- `GET /api/prescreening/questionnaires/{questionnaire_id}/questions`

Generation request:

```json
{
  "nct_id": "NCT12345678",
  "synthetic_patient_id": "SYN-PAT-MATCH-1",
  "matching_run_id": 1,
  "extraction_version": 1,
  "new_version": false
}
```

### Response routes

- `POST /api/prescreening/questionnaires/{questionnaire_id}/responses`
- `GET /api/prescreening/questionnaires/{questionnaire_id}/responses`
- `PATCH /api/prescreening/responses/{response_id}`
- `GET /api/prescreening/responses/{response_id}/history`
- `POST /api/prescreening/responses/{response_id}/notes`
- `GET /api/prescreening/responses/{response_id}/notes`

Response request:

```json
{
  "question_id": 1,
  "response_status": "ANSWERED",
  "response_value": "YES",
  "reviewer_note": "Synthetic response recorded for demonstration.",
  "change_reason": "Initial simulated entry"
}
```

### Assessment routes

- `POST /api/prescreening/questionnaires/{questionnaire_id}/assess`
- `GET /api/prescreening/assessments`
- `GET /api/prescreening/assessments/{assessment_id}`
- `GET /api/prescreening/assessments/{assessment_id}/results`
- `POST /api/prescreening/assessments/{assessment_id}/notes`
- `GET /api/prescreening/assessments/{assessment_id}/notes`

Example result:

```json
{
  "matching_status": "MET",
  "assessment_status": "CONSISTENT_WITH_MATCHING",
  "explanation": "The simulated response is consistent with the stored matching evidence only; this is not proof of clinical eligibility."
}
```

### Health

- `GET /api/prescreening/health`

## Safety limitations

Module 5 intentionally does not contain contact fields, invitations, messaging,
appointments, electronic signatures, binding consent, actual enrollment, or
patient-facing accounts. The source matching outcome and patient medical data
remain unchanged. Human research reviewers must make any final assessment
outside this prototype.
