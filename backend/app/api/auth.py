from datetime import datetime, timezone
from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.db.database import get_db
from app.models.auth import OAuthLoginState, User, UserSession
from app.schemas.auth_schema import (
    AuthenticatedUser,
    SessionOutput,
)
from app.security.permissions import AccountStatus
from app.services.audit_service import audit_event
from app.services.auth_service import (
    GoogleOIDCService,
    create_session,
    revoke_user_sessions,
    safe_return_to,
    token_hash,
)


router = APIRouter(prefix="/api/auth", tags=["authentication"])


def _cookie_options(settings: Settings) -> dict:
    return {
        "key": settings.session_cookie_name,
        "httponly": True,
        "secure": settings.session_cookie_secure,
        "samesite": "lax",
        "path": "/",
        "max_age": settings.session_max_age,
    }


def _frontend_redirect(settings: Settings, path: str, query: dict | None = None) -> str:
    destination = settings.frontend_base_url + safe_return_to(path, "/login")
    if query:
        destination += ("&" if "?" in destination else "?") + urlencode(query)
    return destination


@router.get("/google/login")
def google_login(
    response: Response,
    return_to: str = Query(default="/"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RedirectResponse:
    destination = safe_return_to(return_to)
    service = GoogleOIDCService(settings)
    try:
        state, _, url = service.create_login_state(db, destination)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "google_signin_unavailable",
                "message": "Google Sign-In is not configured.",
            },
        ) from exc
    response = RedirectResponse(url, status_code=status.HTTP_302_FOUND)
    response.set_cookie(
        "trialbridge_oauth_state",
        state,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        max_age=600,
        path="/api/auth/google",
    )
    return response


@router.get("/google/callback")
async def google_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RedirectResponse:
    correlation_id = getattr(request.state, "correlation_id", None)
    cookie_state = request.cookies.get("trialbridge_oauth_state")
    if error or not code or not state or not cookie_state or state != cookie_state:
        audit_event(
            db,
            action="authentication.login",
            outcome="FAILURE",
            correlation_id=correlation_id,
            metadata={"reason": "invalid_state"},
        )
        return RedirectResponse(
            _frontend_redirect(settings, "/login", {"error": "sign_in_failed"})
        )
    try:
        claims, login_state = await GoogleOIDCService(settings).exchange_and_verify(
            db, code, state
        )
    except ValueError as exc:
        audit_event(
            db,
            action="authentication.login",
            outcome="FAILURE",
            correlation_id=correlation_id,
            metadata={"reason": str(exc)},
        )
        return RedirectResponse(
            _frontend_redirect(settings, "/login", {"error": str(exc)})
        )

    email = str(claims["email"]).strip().lower()
    identity = db.query(User).filter(
        User.provider == "google", User.provider_subject == str(claims["sub"])
    ).one_or_none()
    if identity is None:
        identity = db.query(User).filter(User.email == email).one_or_none()
    if identity is not None and (
        identity.provider != "google"
        or identity.provider_subject != str(claims["sub"])
    ):
        audit_event(
            db,
            action="authentication.login",
            outcome="FAILURE",
            correlation_id=correlation_id,
            metadata={"reason": "identity_conflict"},
        )
        return RedirectResponse(
            _frontend_redirect(settings, "/login", {"error": "sign_in_failed"})
        )

    is_new = identity is None
    if is_new:
        bootstrap = (
            settings.initial_admin_email
            and email == settings.initial_admin_email.strip().lower()
            and db.query(User.id).filter(User.role == "ADMIN").first() is None
        )
        identity = User(
            email=email,
            display_name=str(claims.get("name") or email),
            picture_url=claims.get("picture"),
            provider="google",
            provider_subject=str(claims["sub"]),
            role="ADMIN" if bootstrap else "VIEWER",
            account_status="ACTIVE" if bootstrap else "PENDING",
        )
        db.add(identity)
        db.flush()
    else:
        identity.display_name = str(claims.get("name") or identity.display_name)
        identity.picture_url = claims.get("picture") or identity.picture_url

    if identity.account_status != AccountStatus.ACTIVE:
        db.commit()
        audit_event(
            db,
            action="authentication.login",
            outcome="DENIED",
            actor_user_id=identity.id,
            correlation_id=correlation_id,
            metadata={"account_status": identity.account_status, "new_user": is_new},
        )
        return RedirectResponse(
            _frontend_redirect(
                settings,
                "/login",
                {"error": "account_pending" if identity.account_status == "PENDING" else "account_restricted"},
            )
        )

    existing_token = request.cookies.get(settings.session_cookie_name)
    if existing_token:
        old_session = (
            db.query(UserSession)
            .filter(
                UserSession.token_hash
                == token_hash(existing_token, settings.session_secret)
            )
            .one_or_none()
        )
        if old_session and old_session.revoked_at is None:
            old_session.revoked_at = datetime.now(timezone.utc)
            db.commit()
    identity.last_login_at = datetime.now(timezone.utc)
    db.commit()
    session_token, session = create_session(db, identity, settings)
    audit_event(
        db,
        action="authentication.login",
        outcome="SUCCESS",
        actor_user_id=identity.id,
        resource_type="USER_SESSION",
        resource_id=session.id,
        correlation_id=correlation_id,
        metadata={"provider": "google", "new_user": is_new},
    )
    response = RedirectResponse(_frontend_redirect(settings, login_state.return_to))
    response.set_cookie(**_cookie_options(settings), value=session_token)
    response.delete_cookie(
        "trialbridge_oauth_state", path="/api/auth/google"
    )
    return response


@router.get("/me", response_model=AuthenticatedUser)
def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.get("/sessions", response_model=list[SessionOutput])
def sessions(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SessionOutput]:
    current_id = getattr(request.state, "current_session_id", None)
    records = (
        db.query(UserSession)
        .filter(UserSession.user_id == user.id)
        .order_by(UserSession.created_at.desc())
        .all()
    )
    return [
        SessionOutput.model_validate(record).model_copy(
            update={"current": record.id == current_id}
        )
        for record in records
    ]


def _revoke_session(
    session: UserSession | None,
    db: Session,
    user: User,
    request: Request,
    action: str,
) -> None:
    if session is None:
        raise HTTPException(status_code=404, detail="Session was not found.")
    session.revoked_at = datetime.now(timezone.utc)
    db.commit()
    audit_event(
        db,
        action=action,
        outcome="SUCCESS",
        actor_user_id=user.id,
        resource_type="USER_SESSION",
        resource_id=session.id,
        correlation_id=getattr(request.state, "correlation_id", None),
    )


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_session(
    session_id: int,
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    session = (
        db.query(UserSession)
        .filter(UserSession.id == session_id, UserSession.user_id == user.id)
        .one_or_none()
    )
    _revoke_session(session, db, user, request, "authentication.session_revoke")
    if session_id == getattr(request.state, "current_session_id", None):
        response.delete_cookie("trialbridge_session", path="/")


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    session_id = getattr(request.state, "current_session_id", None)
    session = db.get(UserSession, session_id) if session_id else None
    if session:
        _revoke_session(
            session, db, user, request, "authentication.logout"
        )
    response.delete_cookie("trialbridge_session", path="/")


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
def logout_all(
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    count = revoke_user_sessions(db, user.id)
    audit_event(
        db,
        action="authentication.logout_all",
        outcome="SUCCESS",
        actor_user_id=user.id,
        correlation_id=getattr(request.state, "correlation_id", None),
        metadata={"sessions_revoked": count},
    )
    response.delete_cookie("trialbridge_session", path="/")
