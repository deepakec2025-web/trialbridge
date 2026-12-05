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

Module 5 adds remote pre-screening questionnaires, versioned simulated
responses, deterministic consistency assessments, and controlled recruitment
workflow tracking through the `/api/prescreening` and `/api/recruitment` APIs.
It uses only Module 3 synthetic profiles and never sends invitations, obtains
consent, or establishes clinical eligibility. See
[remote pre-screening](docs/remote_prescreening.md),
[recruitment tracking](docs/recruitment_tracking.md), and the
[Module 5 data dictionary](docs/prescreening_data_dictionary.md).

Module 6 adds explainable study intelligence through the
`/api/study-intelligence` APIs. It calculates synthetic cohort diversity
representation, descriptive recruitment feasibility, site-information
readiness, protocol structural complexity, criterion stress tests,
evidence-linked insights, and a study dashboard. All analyses retain their
source and rule versions. See the
[diversity analysis](docs/diversity_gap_analysis.md),
[recruitment feasibility](docs/recruitment_feasibility_analysis.md),
[site readiness](docs/site_readiness_assessment.md),
[protocol complexity](docs/protocol_complexity_analysis.md),
[data dictionary](docs/study_intelligence_data_dictionary.md), and
[validation report](docs/module6_validation_report.md).

The complete implemented workflow is trial discovery, eligibility extraction,
synthetic profile generation, deterministic matching, questionnaire
pre-screening, consistency assessment, simulated recruitment tracking, and
versioned study-intelligence analysis.
Every stage retains source versions and requires human review for ambiguous or
complex information.

**Synthetic data warning:** Synthetic data for research and software testing
only. Not real patient information. The illustrative distributions are not
real-world epidemiological estimates.

**Matching safety warning:** TrialBridge provides experimental, rule-based
research support using synthetic patient data. Matching results are not final
eligibility decisions and must not be used for actual patient recruitment or
clinical decision-making.

**Pre-screening and recruitment warning:** All Module 5 responses and workflow
statuses are simulated. TrialBridge does not provide medical advice, obtain
informed consent, send communications, establish clinical trial eligibility,
or perform actual patient recruitment.

**Study intelligence warning:** Module 6 uses public trial information and
synthetic simulation records only. Its calculations are deterministic research
support, are not clinically or scientifically validated, do not predict
recruitment success, and must not be used for clinical decisions.
