# Recruitment Snapshot Methodology

A recruitment snapshot is an append-only copy of the workspace at creation
time. It preserves:

- trial and extraction versions;
- cohort and matching-run IDs;
- questionnaire, assessment, and recruitment record IDs;
- site-readiness, diversity, feasibility, and protocol-analysis IDs;
- funnel, bottleneck, review queue, and action summaries;
- rule version, safety label, and creation timestamp.

There is no snapshot update endpoint. A new request creates a new row and does
not silently replace the previous source selection.

## Comparison

Comparisons report previous value, current value, absolute change, percentage
change, and direction. Percentage change is `null` when the previous value is
zero. Workflow-status counts are compared by the exact existing Module 5 status.

The comparison explains whether cohorts, extraction versions, or matching runs
differ. It never claims that a change proves recruitment improvement. Missing
optional sources remain unavailable rather than being replaced with a newer
record after snapshot creation.
