# Session security

- Session identifiers use Python's cryptographically secure random generator.
- Only an HMAC-SHA-256 digest is stored in `user_sessions`.
- Session cookies are HttpOnly, SameSite=Lax, and Secure in production.
- Session expiry defaults to eight hours and is checked on each request.
- Login revokes an existing browser session before issuing a new one.
- Logout, logout-all, suspension, and deactivation revoke persisted sessions.
- State-changing cookie-authenticated API calls must provide the configured
  frontend Origin or Referer.
- Google login state has a ten-minute lifetime, one-time consumption, a nonce,
  and PKCE S256 protection.

The session secret is not stored in the frontend and must contain at least 32
random characters in production. There is no browser storage for access tokens.
