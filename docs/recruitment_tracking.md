# Module 5: Simulated Recruitment Tracking

## Purpose

Recruitment tracking demonstrates workflow organization after a questionnaire
and consistency assessment exist. All statuses represent simulation state, not
actual invitations, consent, enrollment, or participation.

## Record linkage

Each record links exactly one:

- NCT trial.
- synthetic patient and cohort.
- Module 4 matching run.
- Module 5 questionnaire.
- Module 5 assessment.

The unique key on matching run and synthetic patient prevents duplicate records
for the same matching event.

## Allowed statuses and transitions

| Current status | Allowed next status |
| --- | --- |
| `IDENTIFIED` | `INVITED_SIMULATED`, `RESEARCH_REVIEW_PENDING`, `NOT_PROCEEDING`, `WITHDRAWN_FROM_SIMULATION` |
| `INVITED_SIMULATED` | `PRE_SCREENING_PENDING`, `NOT_PROCEEDING`, `WITHDRAWN_FROM_SIMULATION` |
| `PRE_SCREENING_PENDING` | `PRE_SCREENING_COMPLETED`, `NOT_PROCEEDING`, `WITHDRAWN_FROM_SIMULATION` |
| `PRE_SCREENING_COMPLETED` | `RESEARCH_REVIEW_PENDING`, `NOT_PROCEEDING`, `WITHDRAWN_FROM_SIMULATION` |
| `RESEARCH_REVIEW_PENDING` | `RESEARCH_REVIEW_COMPLETED`, `NOT_PROCEEDING`, `WITHDRAWN_FROM_SIMULATION` |
| `RESEARCH_REVIEW_COMPLETED` | `NOT_PROCEEDING`, `WITHDRAWN_FROM_SIMULATION` |
| `NOT_PROCEEDING` | none |
| `WITHDRAWN_FROM_SIMULATION` | none |

`IDENTIFIED` to `RESEARCH_REVIEW_PENDING` is an explicitly audited exception
path and requires both a reviewer note and transition reason. Advancement to
`PRE_SCREENING_COMPLETED` requires every required question to have an
`ANSWERED`, `UNKNOWN`, or `NOT_APPLICABLE` response. Closed records cannot
silently reopen. No automated reopening action is implemented.

Status changes update the previous status and timestamp and append an immutable
`recruitment_status_history` row. `INVITED_SIMULATED` records a simulation
stage; it sends no communication.

## Reviewer notes

Notes are plain text, non-empty, and at most 2,000 characters. Each new note
increments its resource-specific version and never overwrites an earlier note.
Common email, phone, postal-address, and direct-identifier text is rejected.
Because the project has no authentication, all notes use the documented actor
`SYSTEM_DEMO_REVIEWER`.

## API

- `POST /api/recruitment/records`
- `GET /api/recruitment/records`
- `GET /api/recruitment/records/{record_id}`
- `PATCH /api/recruitment/records/{record_id}/status`
- `GET /api/recruitment/records/{record_id}/history`
- `POST /api/recruitment/records/{record_id}/notes`
- `GET /api/recruitment/records/{record_id}/notes`
- `GET /api/recruitment/dashboard`
- `GET /api/recruitment/dashboard/trials/{nct_id}`

Record request:

```json
{
  "questionnaire_id": 1,
  "assessment_id": 1,
  "reviewer_note": "Synthetic workflow demonstration."
}
```

Status request:

```json
{
  "status": "INVITED_SIMULATED",
  "reviewer_note": "Simulated invitation stage only.",
  "transition_reason": "Advance the synthetic demonstration workflow."
}
```

## Dashboard calculations

Dashboard values are computed from stored recruitment records and linked
assessment-result rows:

- `identified`, invitation, questionnaire, not-proceeding, and withdrawal
  fields count records currently in the corresponding status;
- `assessments_requiring_review` counts distinct linked assessments with one or
  more review-required results;
- `potential_discrepancies` counts persisted discrepancy results.

Filters support NCT ID, workflow status, assessment status, cohort ID, and
inclusive creation timestamps. They are not hardcoded. These counts are
simulated workflow statistics, not recruitment performance or clinical
enrollment statistics.

## Limitations

There is no communication, appointment, consent signature, actual enrollment,
or reopening workflow. `consent_readiness` remains the simulation-only value
`NOT_APPLICABLE_SIMULATION`; it is not proof of informed consent.
