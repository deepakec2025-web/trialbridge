# User management

## Initial administrator

Set `INITIAL_ADMIN_EMAIL` in the backend environment to a verified Google
email, then sign in with that exact account. The first matching identity is an
administrator only while no administrator exists. TrialBridge never promotes
the first arbitrary signer or exposes bootstrap as an API.

## New team members

1. A verified Google identity signs in.
2. TrialBridge creates a `PENDING/VIEWER` account without a session.
3. An administrator opens **User Management**, assigns the intended role, and
   changes the status to `ACTIVE`.
4. The member signs in again.

Administrators cannot change their own role or disable themselves through the
ordinary page. The backend prevents removal or disabling of the last active
administrator. Suspension and deactivation revoke all current sessions.
