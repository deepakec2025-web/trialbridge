# Module 9 validation report

Module 9 is implemented with Google OIDC, server-managed sessions, role-based
authorization, user administration, and audit history. The automated tests
mock Google token exchange and claims; no live Google OAuth flow, live
PostgreSQL server, or production deployment was used.

## Covered

- State, nonce, PKCE, safe return destinations, and Google claim failures
- Secure cookie attributes, hashed storage, expiry, logout, and revocation
- CSRF origin rejection
- ADMIN, RESEARCHER, REVIEWER, and VIEWER authorization boundaries
- Pending account activation and suspension-driven session invalidation
- Last administrator and self-role escalation protection
- Login page, session redirects, role navigation, user management, audit UI,
  and logout
- All existing Modules 1–8 tests

## Results

- Backend: 552 tests passed, including the Modules 1–9 suite.
- Frontend: 18 tests passed.
- Frontend lint: passed.
- TypeScript `tsc --noEmit`: passed.
- Next.js production build: passed.
- Python compilation: passed.
- `git diff --check`: passed.
- Fresh SQLite startup, OpenAPI generation, and all four authentication tables:
  verified.
- PostgreSQL URL/driver compatibility: verified without connecting to a live
  PostgreSQL server.
- Production configuration: incomplete or HTTP/`Secure`-cookie configurations
  fail safely.

## Validation commands

```bash
.venv/bin/pytest -q backend/tests
.venv/bin/python -m compileall -q backend/app backend/tests
cd frontend
npm run lint
npm run typecheck
npm test
npm run build
cd ..
git diff --check
```

## Remaining limitations

- `Base.metadata.create_all` is suitable for a new database but is not a
  migration framework. Existing deployments require reviewed schema migration
  scripts before upgrading.
- Google live sign-in has not been tested without real configured credentials.
- PostgreSQL compatibility is checked by model/configuration tests, not against
  a live PostgreSQL server.
- The system remains a research-support prototype and has no clinical
  validation.
