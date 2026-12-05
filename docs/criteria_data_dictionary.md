# Criteria Data Dictionary

## `eligibility_extractions`

| Field | Meaning |
| --- | --- |
| `id` | Internal extraction ID |
| `trial_id` | Foreign key to the existing trial record |
| `nct_id` | Trial ClinicalTrials.gov identifier |
| `original_eligibility_text` | Eligibility text preserved exactly |
| `extraction_version` | Append-only per-trial version, starting at 1 |
| `extraction_method` | Current value: `DETERMINISTIC_RULES` |
| `inclusion_count` | Inclusion criteria in the version |
| `exclusion_count` | Exclusion criteria in the version |
| `needs_review_count` | Criteria currently requiring human review |
| `extraction_status` | Current completed value: `COMPLETED` |
| `extraction_timestamp` | Time the extraction was stored |

Each `(trial_id, extraction_version)` pair is unique. Re-extraction creates a
new row and does not update the text or criteria of a previous version.

## `eligibility_criteria`

| Field | Meaning |
| --- | --- |
| `id` | Internal criterion ID |
| `extraction_id` | Owning extraction foreign key |
| `nct_id` | Denormalized trial identifier for indexed lookup |
| `sequence` | Source-order position inside the extraction |
| `criterion_type` | `INCLUSION`, `EXCLUSION`, or `UNKNOWN` |
| `category` | Clinical category from the dictionary |
| `original_text` | Criterion source wording |
| `normalized_text` | Whitespace/comparison-normalized processing text |
| `extracted_value` | Single threshold, when safely extracted |
| `operator` | `>`, `<`, `>=`, `<=`, `=`, `BETWEEN`, or null |
| `unit` | Explicit source unit; never inferred |
| `lower_bound` / `upper_bound` | Bounds for a recognized range |
| `clinical_concept` | Conservative normalized concept, if known |
| `logical_relationship` | `AND`, `OR`, `NOT`, or `UNKNOWN` |
| `confidence` | Rule certainty between 0 and 1, not clinical validity |
| `review_status` | `AUTO_EXTRACTED`, `NEEDS_REVIEW`, or `REJECTED` |
| `review_reason` | Deterministic reason human confirmation is required |
| `reviewer_note` | Optional development reviewer note |
| `extraction_method` | Method that produced the criterion |
| `extraction_version` | Owning version, copied for traceability |
| `created_at` | Criterion creation time |

Criteria cascade with their owning extraction. The review endpoint updates only
`review_status` and `reviewer_note`.
