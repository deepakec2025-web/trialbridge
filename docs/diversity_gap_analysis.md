# Diversity Gap Analysis

## Purpose

Module 6 reports descriptive demographic representation in a selected Module 3
synthetic cohort and a selected Module 4 matching run. It does not measure
real-world diversity, establish causation, or determine clinical suitability.

## Data sources

- Synthetic cohort and patient profiles from Module 3.
- Patient-level matching outcomes from Module 4.
- The trial's public source snapshot, extraction version, and matching version.

Only records explicitly marked `is_synthetic = true` are accepted.

## Dimensions

The engine uses only stored fields: age, recorded sex, explicitly recorded
gender identity, and broad geographic region. It never infers gender from sex,
and never infers race or ethnicity.

Default age bands are under 18, 18-29, 30-44, 45-59, 60-74, 75 and above, and
Unknown. Custom bands are copied into each immutable analysis scope.

## Formulas and denominators

Percentage is `category_count / applicable_records * 100`.

- Cohort percentages use all synthetic patients in the selected cohort.
- Matching percentages use all evaluated synthetic patients in the selected run.
- A representation difference is potential-match percentage minus cohort
  percentage.
- A zero denominator produces `null`, not zero percent.

## Missing values

Missing stored demographic values are reported as `Unknown`. They are never
filled from another field.

## Evidence and limitations

Each category stores synthetic patient IDs, matching result IDs, counts, the
formula, and the applicable denominator. Source snapshots retain the trial
retrieval timestamp, generator versions, extraction version, matching run ID,
and rules versions.

Results are dependent on the selected synthetic cohort and deterministic
matching evidence. A difference is not evidence of discrimination, causal
impact, recruitment success, or clinical appropriateness.
