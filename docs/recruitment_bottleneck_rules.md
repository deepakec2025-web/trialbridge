# Recruitment Bottleneck Rules

Rules are deterministic prototype counts, stored with each analysis. Defaults
are configurable through the bottleneck analysis request and may be changed for
local research exercises. They are not universal recruitment thresholds.

## Categories

| Category | Saved evidence |
| --- | --- |
| Missing matching information | Criterion results with `UNKNOWN` |
| Human review workload | Criterion results with `NEEDS_REVIEW` |
| Non-progressing profiles | Patient results classified `NOT_MATCHED` |
| Incomplete pre-screening | Latest questionnaires with incomplete required responses |
| Assessment consistency | Assessment results where `review_required` is true |
| Review workload | Recruitment records waiting in simulated pre-screening or review states |
| Missing site readiness | Site profiles without assessment or missing readiness fields |
| Criterion evaluation difficulty | Saved `human_review_required` or `NEEDS_REVIEW` evaluations |

Severity is a transparent evidence-volume label: `LOW` for one supporting
record, `MODERATE` for two through four, and `HIGH` for five or more. It does
not describe clinical risk.

Every result stores its count threshold, source module, supporting record IDs,
criterion IDs, suggested human action, and limitations. Matching results are
never changed. Recommendations are human review prompts, not medical advice.
