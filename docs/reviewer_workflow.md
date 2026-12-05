# Reviewer Workflow

The Module 7 review queue consolidates existing saved records needing human
attention. Queue entries are deduplicated by NCT, category, source record type,
and source record ID.

## Review states

- `OPEN`
- `REVIEWED`
- `FURTHER_INVESTIGATION`

Allowed transitions:

- `OPEN` to `REVIEWED` or `FURTHER_INVESTIGATION`
- `REVIEWED` to `FURTHER_INVESTIGATION`
- `FURTHER_INVESTIGATION` to `REVIEWED`

Notes are retained in append-only review history. Direct contact details and
common direct patient identifier labels are rejected by the existing reviewer
note safeguards.

## Operational actions

Actions are follow-up tasks, not patient communications. Statuses are:

- `OPEN`
- `IN_PROGRESS`
- `COMPLETED`
- `CANCELLED`

Only `OPEN -> IN_PROGRESS/CANCELLED` and
`IN_PROGRESS -> COMPLETED/CANCELLED` are permitted. Completion sets a
timestamp. It never changes matching, pre-screening, or recruitment states.

Because authentication is not implemented, history uses
`SYSTEM_DEMO_REVIEWER`; this is a demo attribution, not a real identity.
