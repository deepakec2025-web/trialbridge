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

**Synthetic data warning:** Synthetic data for research and software testing
only. Not real patient information. The illustrative distributions are not
real-world epidemiological estimates.
