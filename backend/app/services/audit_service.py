from typing import Any

from sqlalchemy.orm import Session

from app.models.auth import AuthenticationAuditLog


def audit_event(
    db: Session,
    *,
    action: str,
    outcome: str,
    actor_user_id: int | None = None,
    resource_type: str | None = None,
    resource_id: str | int | None = None,
    correlation_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuthenticationAuditLog:
    blocked_keys = {
        "token",
        "token_hash",
        "access_token",
        "id_token",
        "cookie",
        "client_secret",
        "code_verifier",
        "state",
        "nonce",
    }
    safe = {
        str(key): value
        for key, value in (metadata or {}).items()
        if str(key).lower() not in blocked_keys
    }
    record = AuthenticationAuditLog(
        actor_user_id=actor_user_id,
        action=action,
        outcome=outcome,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        correlation_id=correlation_id,
        safe_metadata=safe,
    )
    db.add(record)
    db.commit()
    return record
