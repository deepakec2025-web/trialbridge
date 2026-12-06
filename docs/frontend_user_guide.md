# TrialBridge frontend user guide

## Safety notice

Use fictional synthetic records only. TrialBridge is not clinically validated
and is not suitable for eligibility decisions, diagnosis, treatment, real
recruitment, patient contact, or consent.

## Recommended workflow

1. **Trial Discovery**: search by condition and/or intervention, select a trial,
   and inspect its public metadata.
2. **Eligibility Criteria**: load or create a deterministic extraction, then
   review backend-provided categories, values, confidence, and review status.
3. **Synthetic Patient Lab**: choose a supported scenario and profile type,
   generate a cohort, and inspect fictional profiles and validation findings.
4. **Patient Matching**: select a saved extraction and cohort, choose synthetic
   profiles, and run backend matching. Review criterion-level explanations.
5. **Pre-Screening**: generate a simulated questionnaire for a synthetic
   patient, save fictional responses, and run the consistency assessment.
6. **Recruitment Operations**: load the study workspace, inspect the funnel and
   bottlenecks, update the review queue, track actions, and compare snapshots.
7. **Study Intelligence**: generate or read saved diversity, feasibility, site,
   protocol, and deterministic insight records.
8. **Reports**: generate the consolidated Module 7 report and inspect its
   methodology, limitations, and source references.
9. **Settings**: inspect the proxy configuration, application mode, and
   prototype safety notices.

## Important labels

- **Demo mode** means no real authentication exists.
- **Synthetic** means the profile is fictional.
- **POTENTIAL_MATCH** means a deterministic research-support result, not
  confirmed eligibility.
- **Site readiness** describes information availability, not approval or
  operational capability.
- **Needs review** requires human examination; the frontend does not resolve
  clinical ambiguity.

## Errors and empty views

If a page reports unavailable data, first verify the selected NCT ID and that
the required earlier workflow records exist. If the header reports the backend
as unavailable, start FastAPI or check `BACKEND_API_URL`.
