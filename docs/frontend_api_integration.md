# TrialBridge frontend API integration

All browser requests pass through
`frontend/src/lib/api-client.ts`. The client handles structured FastAPI
errors, network failures, JSON bodies, loading callers, and 204 responses.

## Environment and proxy

- `NEXT_PUBLIC_API_BASE_URL=/backend-api` is the browser-visible base.
- `BACKEND_API_URL=http://localhost:8000` is the Next.js server target.
- The `/backend-api/:path*` rewrite preserves the original backend path.
- No temporary forwarded URL is committed.

## Connected endpoints

### Modules 1 and 2

- `GET /api/trials/search`
- `GET /api/trials/{nct_id}`
- `GET /api/trials/{nct_id}/eligibility`
- `POST /api/trials/{nct_id}/extract-criteria`
- `GET /api/trials/{nct_id}/criteria`
- `GET /api/trials/{nct_id}/criteria/history`
- `PATCH /api/criteria/{criterion_id}/review`

### Module 3

- `POST /api/synthetic/cohorts/generate`
- `GET /api/synthetic/cohorts`
- `GET /api/synthetic/cohorts/{cohort_id}`
- `GET /api/synthetic/cohorts/{cohort_id}/patients`
- `POST /api/synthetic/cohorts/{cohort_id}/validate`

### Module 4

- `GET/POST /api/matching/runs` and `/api/matching/run`
- `GET /api/matching/runs/{run_id}`
- `GET /api/matching/trials/{nct_id}/summary`

### Modules 5 and 7 recruitment tracking

- Questionnaire generation/listing, response creation/update/listing, and
  assessment APIs under `/api/prescreening`.
- Recruitment dashboard, record listing, creation, and status transitions under
  `/api/recruitment`.

### Module 6

- Study dashboard and diversity, feasibility, protocol, site, comparison, and
  insight APIs under `/api/study-intelligence`.

### Module 7

- Workspace, funnel, bottleneck, review queue, action, snapshot, comparison,
  and report APIs under `/api/recruitment-operations`.

## Integration constraints

There is no authentication API, global saved-trial list endpoint, reliable
document export endpoint, or frontend-safe clinical interpretation service.
The UI therefore does not implement fake login, fabricate an all-studies
count, or offer PDF/Excel export. It reports unavailable data where the
backend has no record.

Matching, consistency assessment, funnels, workload, bottlenecks, snapshots,
reports, and study insights are read from backend outputs rather than
recomputed in JavaScript.
