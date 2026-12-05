# Module 7: Recruitment Operations

Module 7 combines the saved records from Modules 1–6 into a read-only,
explainable recruitment operations workspace. It never recalculates
eligibility and never makes a final clinical decision.

## Architecture

The module uses the existing API, service, schema, and SQLAlchemy layers:

- The context service selects the latest saved matching run for an NCT ID.
- The funnel uses distinct synthetic patient IDs for patient stages and distinct
  saved records for questionnaire, assessment, and recruitment stages.
- Bottleneck rules use saved evidence and configurable count thresholds.
- The review queue and action tracker use the existing `SYSTEM_DEMO_REVIEWER`
  convention and validated status transitions.
- Snapshots preserve a JSON copy of all reported values and source IDs.

## Workflow

1. Store or discover a study with Module 1.
2. Generate extraction, synthetic, matching, pre-screening, recruitment, and
   optional study-intelligence records with Modules 2–6.
3. Read `/api/recruitment-operations/studies/{nct_id}/workspace`.
4. Analyze bottlenecks with the study `bottlenecks/analyze` endpoint.
5. Work through the centralized `/review-queue`.
6. Create operational follow-up records in `/actions`.
7. Create append-only `/snapshots` and compare two saved snapshots.
8. Retrieve the consolidated deterministic `/report`.

## API examples

```http
GET /api/recruitment-operations/studies/NCT12345678/workspace
POST /api/recruitment-operations/studies/NCT12345678/bottlenecks/analyze
GET /api/recruitment-operations/review-queue?nct_id=NCT12345678
POST /api/recruitment-operations/studies/NCT12345678/snapshots
GET /api/recruitment-operations/studies/NCT12345678/report
```

The analysis POST accepts optional count thresholds such as
`unknown_min_count`, `needs_review_min_count`, and
`incomplete_questionnaire_min_count`. All values default to documented
prototype counts; they are not clinical thresholds.

## Safety and limitations

All profiles are fictional synthetic records and all recruitment states are
simulated. The module does not contact people, connect to EHR systems, change
matching outcomes, enroll anyone, or give medical advice. A `POTENTIAL_MATCH`
is research-support output, not confirmed eligibility.

The project has no user-management system, so reviewer attribution uses the
demonstration actor `SYSTEM_DEMO_REVIEWER`. Authentication and real reviewer
identity remain future work.
