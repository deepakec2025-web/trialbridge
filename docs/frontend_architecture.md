# TrialBridge frontend architecture

The Module 8 frontend is a separate Next.js 16 App Router application under
`frontend/`. It consumes the existing FastAPI Modules 1–7 without changing
backend business logic.

## Layers

- `src/app/`: route pages and root layout.
- `src/components/`: responsive application shell, shared study selection,
  accessible states, cards, badges, and Recharts wrappers.
- `src/lib/api-client.ts`: the single HTTP client and endpoint definitions.
- `src/lib/types.ts`: TypeScript response contracts derived from Pydantic
  schemas.
- `src/test/`: mocked interaction, state, and API-client tests.

## Browser-to-backend connection

The browser calls `NEXT_PUBLIC_API_BASE_URL`, which defaults to
`/backend-api`. A Next.js rewrite proxies that path to `BACKEND_API_URL`,
defaulting to `http://localhost:8000`. This avoids exposing a temporary
Codespaces URL and avoids adding permissive CORS behavior to FastAPI.

## Data flow

1. Trial discovery stores the selected NCT ID in browser local storage.
2. The selected NCT ID is shared by study-scoped pages.
3. Pages call supported FastAPI endpoints through the centralized client.
4. Backend JSON is rendered directly; the frontend does not recalculate
   matching, questionnaire consistency, bottlenecks, funnels, or insights.
5. Write controls display success only after the API confirms the operation.

## Safety boundaries

- No authentication is implemented or represented as real authentication.
- All patient workflows use synthetic profiles only.
- No EHR upload, credentials, contact channels, consent collection, or actual
  recruitment controls exist.
- `POTENTIAL_MATCH` is not a final eligibility decision.
- Missing backend records are shown as unavailable or empty, never fabricated.

## Technology

Next.js 16, React 19, TypeScript 5, Tailwind CSS 4, Recharts 3, Lucide React,
Vitest, and Testing Library.
