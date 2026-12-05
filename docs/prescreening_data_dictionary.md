# Module 5 Data Dictionary

All IDs are integer primary keys unless described otherwise. Timestamps use
timezone-aware SQLAlchemy `DateTime` columns. Foreign keys use `RESTRICT` for
important historical references, including questionnaire questions and
assessment results, so direct deletion cannot erase historical snapshots.

## `prescreening_questionnaires`

| Field | Type | Required | Description / validation |
| --- | --- | --- | --- |
| `id` | integer | yes | Questionnaire primary key. |
| `trial_id` | integer FK | yes | References `trials.id`; retained with `RESTRICT`. |
| `extraction_id` | integer FK | yes | Exact Module 2 extraction retained. |
| `matching_run_id` | integer FK | yes | Exact Module 4 run retained. |
| `synthetic_patient_pk` | integer FK | yes | Module 3 synthetic patient; `RESTRICT`. |
| `nct_id` | string(16) | yes | Normalized trial NCT ID. |
| `synthetic_patient_id` | string(32) | yes | Stable synthetic ID, never a real identifier. |
| `extraction_version` | integer | yes | Matching-run extraction version. |
| `questionnaire_version` | integer | yes | Positive, unique within run/patient. |
| `generation_rules_version` | string(32) | yes | Deterministic generator rule version. |
| `questionnaire_status` | string(16) | yes | `ACTIVE` or `ARCHIVED`. |
| `created_at` | datetime | yes | Immutable generation timestamp. |

The database enforces positive versions, allowed status, and unique
`matching_run_id + synthetic_patient_pk + questionnaire_version`.

## `prescreening_questions`

| Field | Type | Required | Description / validation |
| --- | --- | --- | --- |
| `id` | integer | yes | Question primary key. |
| `questionnaire_id` | integer FK | yes | Parent questionnaire; deletion is service-controlled. |
| `criterion_id` | integer FK | yes | Source Module 2 criterion; retained with `RESTRICT`. |
| `sequence` | integer | yes | Source-order sequence. |
| `criterion_type` | string(16) | yes | `INCLUSION`, `EXCLUSION`, or `UNKNOWN`. |
| `category` | string(32) | yes | Source clinical category. |
| `original_criterion_text` | text | yes | Verbatim source criterion. |
| `display_question` | text | yes | Deterministic synthetic-data prompt. |
| `response_type` | string(32) | yes | One of `YES_NO_UNKNOWN`, `NUMERIC`, `SINGLE_SELECT`, `MULTI_SELECT`, `TEXT`, `DATE`, `NOT_APPLICABLE`. |
| `response_options` | JSON array | no | Configured choices for select response types. |
| `is_required` | boolean | yes | Whether completion requires a recorded state. |
| `manual_review_required` | boolean | yes | Complex or unsupported criteria flag. |
| `review_reason` | text | no | Source ambiguity/review explanation. |
| `extraction_version` | integer | yes | Criterion extraction version. |
| `questionnaire_version` | integer | yes | Parent snapshot version. |
| `created_at` | datetime | yes | Creation timestamp. |

## `prescreening_responses`

| Field | Type | Required | Description / validation |
| --- | --- | --- | --- |
| `id` | integer | yes | Current-response primary key. |
| `questionnaire_id` | integer FK | yes | Parent questionnaire, retained with `RESTRICT`. |
| `question_id` | integer FK | yes | Parent question, unique per questionnaire. |
| `synthetic_patient_id` | string(32) | yes | Copied synthetic workflow identifier. |
| `response_value` | JSON | no | Type-validated YES/NO, number, choices, text, or date. |
| `response_status` | string(32) | yes | `ANSWERED`, `UNKNOWN`, `NOT_ANSWERED`, `NOT_APPLICABLE`, `NEEDS_CLARIFICATION`. |
| `reviewer_note` | text | no | Optional note, checked for direct identifiers/contact data. |
| `response_version` | integer | yes | Positive current version. |
| `provenance` | JSON | yes | Synthetic-only source, questionnaire/question IDs, actor. |
| `created_at` | datetime | yes | Initial entry timestamp. |
| `updated_at` | datetime | yes | Last update timestamp. |

## `prescreening_response_history`

| Field | Type | Required | Description / validation |
| --- | --- | --- | --- |
| `id` | integer | yes | History row primary key. |
| `response_id` | integer FK | yes | Current response, retained with `RESTRICT`. |
| `response_value` | JSON | no | Immutable value snapshot. |
| `response_status` | string(32) | yes | Immutable status snapshot. |
| `reviewer_note` | text | no | Immutable note snapshot. |
| `response_version` | integer | yes | Positive, unique for the response. |
| `provenance` | JSON | yes | Immutable provenance snapshot. |
| `change_reason` | text | no | Optional documented reason. |
| `changed_at` | datetime | yes | Snapshot timestamp. |

## `prescreening_assessments`

| Field | Type | Required | Description / validation |
| --- | --- | --- | --- |
| `id` | integer | yes | Assessment primary key. |
| `questionnaire_id` | integer FK | yes | Exact questionnaire; retained. |
| `matching_run_id` | integer FK | yes | Exact matching run; retained. |
| `extraction_id` | integer FK | yes | Exact source extraction; retained. |
| `questionnaire_version` | integer | yes | Reproducible questionnaire version. |
| `extraction_version` | integer | yes | Reproducible extraction version. |
| `assessment_version` | integer | yes | Positive, unique per questionnaire. |
| `assessment_rules_version` | string(32) | yes | Deterministic assessment rule version. |
| `response_versions` | JSON object | yes | Question-to-response version map at assessment time. |
| `assessed_at` | datetime | yes | Assessment timestamp. |

## `prescreening_assessment_results`

| Field | Type | Required | Description / validation |
| --- | --- | --- | --- |
| `id` | integer | yes | Result primary key. |
| `assessment_id` | integer FK | yes | Parent immutable assessment. |
| `question_id` | integer FK | yes | Exact question, retained. |
| `criterion_id` | integer FK | yes | Exact criterion, retained. |
| `original_criterion_text` | text | yes | Source criterion snapshot. |
| `submitted_response` | JSON | no | Immutable submitted value. |
| `submitted_response_status` | string(32) | no | Snapshot of response state. |
| `matching_status` | string(32) | yes | `MET`, `NOT_MET`, `UNKNOWN`, or `NEEDS_REVIEW`. |
| `assessment_status` | string(32) | yes | `CONSISTENT_WITH_MATCHING`, `POTENTIAL_DISCREPANCY`, `INCOMPLETE_INFORMATION`, `MANUAL_REVIEW_REQUIRED`, or `NOT_ASSESSABLE`. |
| `explanation` | text | yes | Deterministic explanation and limitations. |
| `review_required` | boolean | yes | Human review flag. |
| `source_extraction_version` | integer | yes | Criterion source version. |
| `matching_run_id` | integer | yes | Stored snapshot linkage. |
| `response_version` | integer | no | Exact response snapshot version. |
| `reviewer_note` | text | no | Note snapshot from response. |
| `created_at` | datetime | yes | Result creation timestamp. |

## `recruitment_tracking_records`

| Field | Type | Required | Description / validation |
| --- | --- | --- | --- |
| `id` | integer | yes | Recruitment record primary key. |
| `trial_id` | integer FK | yes | Trial retained with `RESTRICT`. |
| `synthetic_patient_pk` | integer FK | yes | Synthetic patient retained. |
| `matching_run_id` | integer FK | yes | Matching run retained. |
| `questionnaire_id` | integer FK | yes | Linked questionnaire retained. |
| `assessment_id` | integer FK | yes | Linked assessment retained. |
| `nct_id` | string(16) | yes | Trial NCT ID. |
| `synthetic_patient_id` | string(32) | yes | Synthetic identifier. |
| `cohort_id` | string(32) | yes | Synthetic cohort identifier. |
| `current_status` | string(40) | yes | Allowed workflow status; checked. |
| `previous_status` | string(40) | no | Prior workflow status. |
| `status_changed_at` | datetime | yes | Latest transition timestamp. |
| `reviewer_note` | text | no | Latest controlled transition note. |
| `consent_readiness` | string(32) | yes | Always `NOT_APPLICABLE_SIMULATION`; not consent. |
| `created_at` | datetime | yes | Record creation timestamp. |
| `updated_at` | datetime | yes | Last modification timestamp. |

`matching_run_id + synthetic_patient_id` is unique. Allowed statuses and
transitions are documented in `docs/recruitment_tracking.md`.

## `recruitment_status_history`

| Field | Type | Required | Description / validation |
| --- | --- | --- | --- |
| `id` | integer | yes | History primary key. |
| `recruitment_record_id` | integer FK | yes | Parent record retained with `RESTRICT`. |
| `previous_status` | string(40) | no | Status before transition. |
| `new_status` | string(40) | yes | Status after transition. |
| `reviewer_note` | text | no | Transition note. |
| `actor` | string(64) | yes | `SYSTEM_DEMO_REVIEWER` until authentication exists. |
| `transition_reason` | text | no | Documented reason. |
| `changed_at` | datetime | yes | Immutable transition timestamp. |

## `research_reviewer_notes`

| Field | Type | Required | Description / validation |
| --- | --- | --- | --- |
| `id` | integer | yes | Note primary key. |
| `resource_type` | string(32) | yes | `RESPONSE`, `ASSESSMENT`, or `RECRUITMENT_RECORD`. |
| `resource_id` | integer | yes | ID of the selected resource; validated by service. |
| `note_version` | integer | yes | Positive, unique per resource. |
| `note_text` | text | yes | 1–2,000 characters; identifier/contact checks. |
| `actor` | string(64) | yes | `SYSTEM_DEMO_REVIEWER`. |
| `created_at` | datetime | yes | Immutable note timestamp. |

Notes are append-only. Editing a note creates a new version instead of changing
prior text.
