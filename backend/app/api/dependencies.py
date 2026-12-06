from datetime import datetime, timezone
from typing import Annotated, Callable
from urllib.parse import urlsplit

from fastapi import Cookie, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.database import get_db
from app.models.auth import User, UserSession
from app.security.permissions import Permission, role_has_permission
from app.services.audit_service import audit_event
from app.services.auth_service import token_hash


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _origin_host(url: str) -> tuple[str, str, int | None]:
    parsed = urlsplit(url)
    return parsed.scheme, parsed.netloc.rsplit("@", 1)[-1], parsed.port


def enforce_csrf(request: Request, settings: Settings) -> None:
    if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
        return
    if not request.cookies.get(settings.session_cookie_name):
        return
    origin = request.headers.get("origin")
    referer = request.headers.get("referer")
    expected = _origin_host(settings.frontend_base_url)
    supplied = origin or referer
    if supplied is None or not (
        supplied.startswith("http://") or supplied.startswith("https://")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "csrf_rejected", "message": "The request origin is invalid."},
        )
    if _origin_host(supplied) != expected:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "csrf_rejected", "message": "The request origin is invalid."},
        )


def get_current_user(
    request: Request,
    session_token: Annotated[str | None, Cookie(alias="trialbridge_session")] = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    enforce_csrf(request, settings)
    if not session_token:
        audit_event(
            db,
            action="access.unauthenticated",
            outcome="DENIED",
            resource_type="API",
            resource_id=request.url.path,
            correlation_id=getattr(request.state, "correlation_id", None),
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "authentication_required", "message": "Sign in is required."},
        )
    session = (
        db.query(UserSession)
        .filter(
            UserSession.token_hash
            == token_hash(session_token, settings.session_secret)
        )
        .one_or_none()
    )
    now = datetime.now(timezone.utc)
    if (
        session is None
        or session.revoked_at is not None
        or _utc(session.expires_at) <= now
    ):
        if session is not None and session.revoked_at is None and _utc(session.expires_at) <= now:
            session.revoked_at = now
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "session_inactive",
                "message": "The session is no longer active.",
            },
        )
    if session.user.account_status != "ACTIVE":
        session.revoked_at = now
        db.commit()
        audit_event(
            db,
            action="access.account_restricted",
            outcome="DENIED",
            actor_user_id=session.user_id,
            resource_type="API",
            resource_id=request.url.path,
            correlation_id=getattr(request.state, "correlation_id", None),
            metadata={"account_status": session.user.account_status},
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "account_restricted",
                "message": "Your account cannot access TrialBridge.",
            },
        )
    session.last_activity_at = now
    db.commit()
    request.state.current_session_id = session.id
    return session.user


def require_permission(permission: Permission) -> Callable[..., User]:
    def dependency(
        request: Request,
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if not role_has_permission(user.role, permission):
            audit_event(
                db,
                action="access.unauthorized",
                outcome="DENIED",
                actor_user_id=user.id,
                resource_type="API",
                resource_id=request.url.path,
                correlation_id=getattr(request.state, "correlation_id", None),
                metadata={"permission": permission.value, "role": user.role},
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "permission_denied",
                    "message": "Your role does not permit this action.",
                },
            )
        return user

    return dependency


def required_application_permission(request: Request) -> Permission:
    path = request.url.path
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return Permission.STUDY_READ
    if "/criteria/" in path and "/review" in path:
        return Permission.REVIEW_WRITE
    if "/review-queue" in path:
        return Permission.REVIEW_WRITE
    if "/actions" in path or "/recruitment/records" in path:
        return Permission.OPERATION_WRITE
    if "/prescreening/" in path:
        if (
            path.endswith("/generate")
            or path.endswith("/assess")
        ):
            return Permission.RESEARCH_CREATE
        return Permission.REVIEW_WRITE
    return Permission.RESEARCH_CREATE


def require_application_access(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    permission = required_application_permission(request)
    if not role_has_permission(user.role, permission):
        audit_event(
            db,
            action="access.unauthorized",
            outcome="DENIED",
            actor_user_id=user.id,
            resource_type="API",
            resource_id=request.url.path,
            correlation_id=getattr(request.state, "correlation_id", None),
            metadata={"permission": permission.value, "role": user.role},
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "permission_denied",
                "message": "Your role does not permit this action.",
            },
        )
    return user


StudyReader = Annotated[User, Depends(require_permission(Permission.STUDY_READ))]
ResearchWriter = Annotated[User, Depends(require_permission(Permission.RESEARCH_CREATE))]
ReviewerReader = Annotated[User, Depends(require_permission(Permission.REVIEW_READ))]
ReviewWriter = Annotated[User, Depends(require_permission(Permission.REVIEW_WRITE))]
OperationWriter = Annotated[
    User, Depends(require_permission(Permission.OPERATION_WRITE))
]
