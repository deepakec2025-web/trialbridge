# Role permissions

Permissions are defined centrally in `backend/app/security/permissions.py` and
enforced on every relevant FastAPI operation. Hiding a button is not treated as
authorization.

| Capability | ADMIN | RESEARCHER | REVIEWER | VIEWER |
| --- | --- | --- | --- | --- |
| Read studies, criteria, synthetic records, reports, and intelligence | Yes | Yes | Yes | Yes |
| Generate cohorts, criteria, matching, and analyses | Yes | Yes | No | No |
| Add/update review notes and review statuses | Yes | No | Yes | No |
| Create/update permitted operational actions | Yes | Yes | Yes | No |
| Manage users and account access | Yes | No | No | No |
| View audit logs | Yes | No | No | No |

Every denied authorization attempt returns HTTP 403. Missing or inactive
sessions return HTTP 401. Viewer is the default role for a new pending account.
