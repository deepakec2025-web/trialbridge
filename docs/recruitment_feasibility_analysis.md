# Recruitment Feasibility Analysis

## Purpose

Recruitment feasibility describes the candidate pool represented by stored
synthetic matching, pre-screening, and simulated workflow records. It is not a
prediction of actual recruitment.

## Indicators

- Cohort size: all synthetic profiles in the selected cohort.
- Matching coverage: profiles evaluated in the selected matching run.
- Matching coverage percent: evaluated / cohort size * 100.
- Potential, review-required, and not-matched counts.
- Generated and completed questionnaires.
- Completion percent: completed / generated questionnaires * 100.
- Potential discrepancies and results awaiting research review.
- Counts by Module 5 workflow status.

Zero denominators produce `null` with the denominator retained in the
calculation snapshot.

## Funnel

The descriptive funnel contains cohort creation, evaluation, potential matches,
questionnaire generation, completion, review completion, not-proceeding records,
and withdrawals. Stages may overlap and are not assumed to be strictly
sequential. Repeated questionnaires are collapsed to the latest version per
synthetic patient for a selected matching run.

## Barriers

Barriers are created only from stored `UNKNOWN` or `NEEDS_REVIEW`
criterion-level results and potential pre-screening discrepancies. Every result
records the affected synthetic profile count, applicable-profile percentage,
criterion IDs, evidence record IDs, explanation, and research review action.

## Limitations

These indicators do not estimate real-world recruitment rates, establish that
a barrier caused a failure, or determine patient eligibility. Public trial
recruitment status is retained as source information and is not converted into
a success probability.
