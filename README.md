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

Module 7 adds deterministic recruitment operations through the
`/api/recruitment-operations` API. It combines the saved study, synthetic
cohort, matching, pre-screening, simulated recruitment, and study-intelligence
records into an auditable workspace, funnel, bottleneck analysis, review queue,
action tracker, immutable snapshots, comparisons, and JSON report. See the
[operations guide](docs/recruitment_operations.md),
[funnel methodology](docs/recruitment_funnel_methodology.md),
[bottleneck rules](docs/recruitment_bottleneck_rules.md),
[reviewer workflow](docs/reviewer_workflow.md),
[snapshot methodology](docs/recruitment_snapshot_methodology.md), and
[Module 7 data dictionary](docs/module_7_data_dictionary.md).

Example Module 7 requests:

```http
GET /api/recruitment-operations/studies/NCT12345678/workspace
GET /api/recruitment-operations/studies/NCT12345678/funnel
GET /api/recruitment-operations/studies/NCT12345678/report
POST /api/recruitment-operations/studies/NCT12345678/snapshots
```

The complete implemented workflow is trial discovery, eligibility extraction,
synthetic profile generation, deterministic matching, questionnaire
pre-screening, consistency assessment, simulated recruitment tracking, and
versioned study-intelligence and recruitment-operations analysis.
Every stage retains source versions and requires human review for ambiguous or
complex information.

## Module 8 frontend

Module 8 adds a complete Next.js App Router dashboard in `frontend/` with
responsive navigation, reusable data states, Recharts visualizations, and
working integrations for Modules 1–7. It includes trial discovery, eligibility
review, synthetic cohorts, matching explanations, simulated pre-screening,
recruitment operations, study intelligence, reports, and settings.

Technology: Next.js 16, React 19, TypeScript 5, Tailwind CSS 4, Recharts 3, and
Lucide React. Frontend tests use Vitest and Testing Library.

## Module 9 authentication

Module 9 adds Google OpenID Connect, secure server-managed sessions, four roles,
administrator-controlled activation, and security audit history. New verified
identities start as `PENDING/VIEWER`; only the email explicitly configured in
`INITIAL_ADMIN_EMAIL` can bootstrap the first administrator.

Configure the backend values shown in `.env.example`, especially:

- `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`
- `GOOGLE_REDIRECT_URI` and `FRONTEND_BASE_URL`
- `SESSION_SECRET` (random, at least 32 characters in production)
- `SESSION_COOKIE_SECURE=true` in production
- `INITIAL_ADMIN_EMAIL` for one-time first-administrator setup

Google credentials belong only in the FastAPI environment. Browser requests
continue through the Next.js same-origin proxy, and no session token is stored
in localStorage or exposed to JavaScript.

The login workflow is: sign in with Google, wait for administrator activation
if the account is new, then sign in again. See:

- [Authentication architecture](docs/authentication_architecture.md)
- [Google setup](docs/google_signin_setup.md)
- [Role permissions](docs/role_permissions.md)
- [Session security](docs/session_security.md)
- [User management](docs/user_management.md)
- [Audit logging](docs/audit_logging.md)

Authentication tests use mocked identity-provider responses:

```bash
.venv/bin/pytest -q backend/tests/test_authentication.py
```

No live Google OAuth test has been claimed. `Base.metadata.create_all` does not
provide migrations; production schema upgrades require a reviewed migration
process.

### Architecture and proxy

The browser calls `NEXT_PUBLIC_API_BASE_URL`, defaulting to `/backend-api`.
Next.js proxies that path to `BACKEND_API_URL`, defaulting to
`http://localhost:8000`. This same-origin design avoids changing backend CORS
rules and temporary Codespaces URLs are not committed.

### Start the backend

```bash
python -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
.venv/bin/uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000 --reload
```

### Start the frontend

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

Open `http://localhost:3000`, or the forwarded Codespaces port 3000 URL.

### Validate

```bash
cd frontend
npm run lint
npm run typecheck
npm test
npm run build
cd ..
.venv/bin/pytest -q backend/tests
git diff --check
```

Documentation:

- [Frontend architecture](docs/frontend_architecture.md)
- [Frontend setup](docs/frontend_setup.md)
- [Frontend API integration](docs/frontend_api_integration.md)
- [Frontend user guide](docs/frontend_user_guide.md)
- [Frontend validation report](docs/frontend_validation_report.md)

Known limitations: no live Google credential validation in this environment, no
database migration framework, no global saved-trial aggregate API, no PDF/Excel
export, and no clinical or production-readiness validation. The UI is explicitly
a synthetic-data demo.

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

**Recruitment operations warning:** Module 7 uses only fictional synthetic
profiles and simulated workflow records. It never establishes eligibility,
changes matching results, sends patient communications, provides medical
advice, or automatically enrolls or rejects anyone.
