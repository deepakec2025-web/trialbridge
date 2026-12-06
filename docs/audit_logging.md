# Audit logging

The `authentication_audit_logs` table records:

- login success and failure;
- unauthenticated or unauthorized API access;
- logout and session revocation;
- role changes;
- account status changes;
- logout from all sessions.

Each entry contains an optional actor, action, resource, outcome, timestamp,
correlation ID, and safe metadata. Raw session tokens, token hashes, cookies,
ID tokens, OAuth secrets, state, nonce, and PKCE verifiers are excluded.

Audit rows use an `ON DELETE SET NULL` actor relationship so user administration
does not remove historical security evidence. Audit endpoints are ADMIN-only.
