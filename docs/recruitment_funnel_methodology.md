# Recruitment Funnel Methodology

## Scope

The current workspace selects the latest `matching_run` for an NCT ID, ordered
by run timestamp and then record ID. The selected run ID is included in every
funnel response.

## Stages

1. **Synthetic profiles created:** generated count from cohorts represented in
   the selected matching run.
2. **Profiles assessed:** distinct patient IDs in saved patient matching
   results.
3. **Potential matches:** distinct patient IDs classified `POTENTIAL_MATCH`.
4. **Questionnaires generated:** distinct patient IDs with the latest
   questionnaire version for the run.
5. **Questionnaires completed:** latest questionnaires where every required
   question has a usable saved response (`ANSWERED`, `UNKNOWN`, or
   `NOT_APPLICABLE`).
6. **Consistency assessments completed:** distinct patients with a latest saved
   assessment.
7. **Human review:** distinct patients in a `RESEARCH_REVIEW_*` simulated
   workflow state.
8. **Final simulated workflow status:** distinct patients with saved
   recruitment records, with the existing Module 5 status distribution.

## Counting rules

- A patient is not counted twice in a patient stage.
- Questionnaire and assessment records are identified separately.
- Archived or superseded questionnaire versions are collapsed to the latest
  version per patient for the selected run.
- Percentages are present only when the denominator is greater than zero.
- A stage without source records is marked `UNKNOWN`, not treated as complete.
- Source record IDs and a generated timestamp are returned with every stage.

The funnel is descriptive. It must not be interpreted as a conversion model or
as evidence of recruitment performance.
