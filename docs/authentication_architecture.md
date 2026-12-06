# Authentication architecture

Module 9 keeps browser identity data in an HttpOnly, SameSite cookie and never
stores Google passwords or frontend authentication tokens.

## Flow

1. `/api/auth/google/login` creates random `state`, `nonce`, and PKCE verifier
   values. Only hashes of state and sessions are persisted.
2. Google redirects to the backend callback with an authorization code.
3. The backend exchanges the code and verifies the ID token with Google's
   `google-auth` library, including signature, issuer, audience, expiry, and
   verified-email checks. It also checks the nonce.
4. The configured initial administrator is created as `ACTIVE/ADMIN` only if no
   administrator exists. Every other new identity is `PENDING/VIEWER`.
5. The backend creates an opaque random session, stores an HMAC-SHA-256 digest,
   and returns an HttpOnly `trialbridge_session` cookie.
6. The Next.js browser calls FastAPI through the same-origin `/backend-api`
   proxy.

## Main files

- Models: `backend/app/models/auth.py`
- OIDC and sessions: `backend/app/services/auth_service.py`
- Backend checks: `backend/app/api/dependencies.py`
- APIs: `backend/app/api/auth.py`, `users.py`, and `audit.py`
- Frontend state: `frontend/src/lib/auth-context.tsx`

Production startup fails when Google credentials, a 32-character session
secret, the frontend URL, or secure cookie mode are missing.
