# Module 7 Data Dictionary

## Tables

| Table | Purpose |
| --- | --- |
| `recruitment_bottleneck_analyses` | One versioned rules/configuration run per study |
| `recruitment_bottleneck_results` | Evidence-linked bottleneck findings |
| `recruitment_review_queue_items` | Unique human-review items |
| `recruitment_review_history` | Append-only queue status and note events |
| `recruitment_actions` | Operational follow-up tasks |
| `recruitment_action_history` | Append-only action transitions |
| `recruitment_workspace_snapshots` | Immutable reported workspace payload |
| `recruitment_snapshot_comparisons` | Append-only snapshot comparisons |

All study-linked records reference `trials.id`. Optional links to bottlenecks
and queue items use restricted foreign keys. Source evidence that comes from
multiple existing module tables is retained as typed JSON ID references so a
snapshot does not depend on a single ORM table.

## Enumerations

- Bottleneck severity: `LOW`, `MODERATE`, `HIGH`.
- Priority: `LOW`, `MEDIUM`, `HIGH`.
- Review status: `OPEN`, `REVIEWED`, `FURTHER_INVESTIGATION`.
- Action status: `OPEN`, `IN_PROGRESS`, `COMPLETED`, `CANCELLED`.
- Existing recruitment statuses come from Module 5 unchanged.
- Existing matching statuses remain `MET`, `NOT_MET`, `UNKNOWN`, and
  `NEEDS_REVIEW`; patient-level classifications remain the Module 4 values.

JSON payload fields use UTC timestamps. Snapshots use the
`SYNTHETIC_AND_SIMULATED_DATA_ONLY` label.

`Base.metadata.create_all` creates new tables for fresh databases. The project
does not currently include a migration framework, so existing deployed
databases require a separately reviewed migration process before production
deployment.
