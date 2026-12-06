# Google Sign-In setup

1. In Google Cloud, create or choose a project and configure the OAuth consent
   screen for the intended organization/testing accounts.
2. Create an OAuth 2.0 **Web application** client.
3. Add `http://localhost:8000/api/auth/google/callback` for local development.
   Add the exact HTTPS backend callback URL for the deployed environment.
4. Add the frontend origin to `FRONTEND_BASE_URL`, for example
   `http://localhost:3000`.
5. Copy the client ID and client secret into backend-only environment
   variables. Never add them to `NEXT_PUBLIC_*` variables.
6. Set `INITIAL_ADMIN_EMAIL` to the exact verified Google email that should be
   the first administrator. Leave it unset after the administrator exists.
7. Sign in once at the frontend `/login` page.

Required backend variables are listed in `.env.example`. Google Sign-In cannot
be live-tested without a valid client and an authorized test account. Automated
tests mock the token exchange and identity-provider claims.
