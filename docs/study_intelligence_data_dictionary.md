# Study Intelligence Data Dictionary

All IDs are integer primary keys. `created_at` and `updated_at` values are
UTC-aware timestamps. JSON is used for immutable, cross-database evidence
snapshots. Parent deletion is restricted for analysis history.

## `study_intelligence_analysis_snapshots`

| Field | Type / allowed values | Meaning |
| --- | --- | --- |
| `trial_id`, `nct_id` | FK integer, string | Trial scope |
| `analysis_type` | DIVERSITY / RECRUITMENT_FEASIBILITY / PROTOCOL_COMPLEXITY | Snapshot type |
| `analysis_record_id` | integer | Source analysis primary key |
| `analysis_version` | positive integer | Historical version |
| `source_versions`, `selection_scope`, `payload` | JSON, required | Reproducibility inputs and result |
| `analysis_rules_version`, `configuration_version` | strings | Rule/configuration provenance |

## `diversity_analyses`

Stores trial, cohort, matching run, extraction, source versions, selection
scope, summary, limitations, rules/configuration version, and timestamp. Results
are in `diversity_category_results`, one row per dimension/category, with cohort
and outcome counts, percentages, representation difference, denominator, and
evidence IDs.

## `recruitment_feasibility_analyses`

Stores the same trial/cohort/run/extraction scope plus indicator JSON, funnel
JSON, versions, and limitations. `recruitment_barrier_results` stores category,
affected count, percentage, criterion/evidence IDs, explanation, and research
action.

## Site tables

`site_readiness_profiles` stores trial, site label/geography, public
recruitment status, capability JSON, participant access, provenance, review
date/notes, source snapshot, and profile version. Capability values are
`AVAILABLE`, `NOT_AVAILABLE`, or `UNKNOWN`.

`site_readiness_assessments` stores a profile version, dimension statuses,
available/missing lists, overall status, completeness percentage, manual-review
reasons, and rules version. Allowed overall statuses are
`INFORMATION_COMPLETE`, `INFORMATION_PARTIAL`, `INFORMATION_INSUFFICIENT`, and
`MANUAL_REVIEW_REQUIRED`.

## Protocol tables

`protocol_complexity_analyses` stores extraction/matching scope, metrics,
indicators, classification, the exact classification rule, configured
thresholds, source versions, limitations, and rules/configuration versions.

`protocol_stress_test_results` stores criterion text/category, evaluated count,
status distribution, bottleneck flags, explanation/limitations, evidence IDs,
and a human review action. It has a unique criterion per analysis.

## `study_intelligence_insights`

Stores trial scope, generation and insight keys, category, title/description,
severity, evidence, calculation method, source module/IDs, extraction and
matching IDs, rules version, limitations, suggested action, and timestamp.

Severity is `INFORMATIONAL`, `LOW`, `MODERATE`, `HIGH`, or
`MANUAL_REVIEW_REQUIRED`. Categories are diversity, feasibility, site gap,
protocol complexity, screening barrier, data quality, or manual review
priority.
