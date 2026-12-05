# Protocol Complexity Analysis

## Purpose

Module 6 describes the structural burden visible in a versioned Module 2
eligibility extraction. It does not validate a clinical complexity score.

## Metrics and indicators

The analysis stores inclusion/exclusion totals, category distribution, manual
review and unknown counts, numeric thresholds, medication/laboratory/stage/
history/pregnancy categories, AND/OR/NOT counts, ambiguous logic, temporal
wording, category diversity, review burden, and dependency burden. Properties
that are absent from the extraction are not inferred.

Default review percentages are `review_count / total_criteria * 100`.

## Classification

- `HIGH_STRUCTURAL_COMPLEXITY`: at least 16 criteria or 50% requiring review.
- `MODERATE_STRUCTURAL_COMPLEXITY`: at least 8 criteria or 25% requiring
  review.
- `LOWER_STRUCTURAL_COMPLEXITY`: neither moderate threshold is reached.
- `INSUFFICIENT_INFORMATION`: no extracted criteria.

Thresholds are request-configurable and saved in the historical snapshot. No
weighted or unexplained combined score is used.

## Stress testing

For a selected matching run, each criterion records MET, NOT_MET, UNKNOWN, and
NEEDS_REVIEW counts, evaluated-patient count, linked evidence IDs, and
transparent threshold flags. The defaults flag frequent UNKNOWN or
NEEDS_REVIEW at 25%, and frequent NOT_MET at 50%.

Suggested actions are limited to human review of source wording, data
availability, and operational clarification. TrialBridge never automatically
changes thresholds, relaxes exclusions, or changes source eligibility text.
