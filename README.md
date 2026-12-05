# TrialBridge

AI-assisted clinical trial recruitment and study intelligence platform.

Module 1 provides FastAPI-based clinical trial discovery backed by the official
ClinicalTrials.gov API v2. See [Module 1 documentation](docs/trial_discovery.md)
and [API integration notes](docs/clinicaltrials_api.md).

Module 2 provides deterministic, versioned eligibility-criteria extraction with
human-review safeguards. See
[Module 2 documentation](docs/eligibility_extraction.md). It is a
research-support prototype, not a validated clinical decision system.

Module 3 provides a synthetic patient laboratory for deterministic software
testing. It generates fictional cohorts, records provenance and explicit
missing values, validates generated profiles, and persists them through the
`/api/synthetic` API. It does not perform patient matching or eligibility
decisions. See [Module 3 documentation](docs/synthetic_patient_laboratory.md).

Module 4 provides deterministic, explainable matching between existing Module 2
eligibility extractions and Module 3 synthetic patient profiles. It persists
historical criterion-level results through the `/api/matching` API without
calculating an eligibility score. See
[Module 4 documentation](docs/explainable_patient_matching.md).

**Synthetic data warning:** Synthetic data for research and software testing
only. Not real patient information. The illustrative distributions are not
real-world epidemiological estimates.

**Matching safety warning:** TrialBridge provides experimental, rule-based
research support using synthetic patient data. Matching results are not final
eligibility decisions and must not be used for actual patient recruitment or
clinical decision-making.
