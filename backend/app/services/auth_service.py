from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from urllib.parse import urlencode, urlsplit

import httpx

from app.core.config import Settings
from app.models.auth import OAuthLoginState, User, UserSession
from sqlalchemy.orm import Session


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def token_hash(value: str, secret: str | None = None) -> str:
    data = value.encode("utf-8")
    if secret:
        return hmac.new(secret.encode("utf-8"), data, hashlib.sha256).hexdigest()
    return hashlib.sha256(data).hexdigest()


def safe_return_to(value: str | None, default: str = "/") -> str:
    if not value:
        return default
    parsed = urlsplit(value)
    if (
        parsed.scheme
        or parsed.netloc
        or not parsed.path.startswith("/")
        or parsed.path.startswith("//")
        or "\\" in value
        or "\r" in value
        or "\n" in value
    ):
        return default
    return parsed.path + (f"?{parsed.query}" if parsed.query else "")


class GoogleOIDCService:
    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None):
        self.settings = settings
        self.client = client

    def require_configuration(self) -> None:
        if not self.settings.google_client_id or not self.settings.google_client_secret:
            raise RuntimeError("Google Sign-In is not configured.")

    def create_login_state(
        self, db: Session, return_to: str
    ) -> tuple[str, str, str]:
        self.require_configuration()
        state = secrets.token_urlsafe(32)
        nonce = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(48)
        challenge = (
            hashlib.sha256(verifier.encode("ascii")).digest()
        )
        import base64

        code_challenge = base64.urlsafe_b64encode(challenge).rstrip(b"=").decode()
        record = OAuthLoginState(
            state_hash=token_hash(state, self.settings.session_secret),
            nonce=nonce,
            code_verifier=verifier,
            return_to=safe_return_to(return_to),
            expires_at=utc_now() + timedelta(minutes=10),
        )
        db.add(record)
        db.commit()
        params = {
            "client_id": self.settings.google_client_id,
            "redirect_uri": self.settings.google_redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "nonce": nonce,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "prompt": "select_account",
        }
        return state, nonce, (
            self.settings.google_authorization_endpoint
            + "?"
            + urlencode(params)
        )

    async def exchange_and_verify(
        self, db: Session, code: str, state: str
    ) -> tuple[dict, OAuthLoginState]:
        self.require_configuration()
        login_state = (
            db.query(OAuthLoginState)
            .filter(
                OAuthLoginState.state_hash
                == token_hash(state, self.settings.session_secret)
            )
            .one_or_none()
        )
        now = utc_now()
        expires_at = login_state.expires_at if login_state else now
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if (
            login_state is None
            or login_state.consumed_at is not None
            or expires_at <= now
        ):
            raise ValueError("invalid_state")
        login_state.consumed_at = now
        db.commit()

        client = self.client or httpx.AsyncClient(timeout=15)
        close_client = self.client is None
        try:
            response = await client.post(
                self.settings.google_token_endpoint,
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "client_id": self.settings.google_client_id,
                    "client_secret": self.settings.google_client_secret,
                    "redirect_uri": self.settings.google_redirect_uri,
                    "code_verifier": login_state.code_verifier,
                },
                headers={"Accept": "application/json"},
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ValueError("token_exchange_failed") from exc
        finally:
            if close_client:
                await client.aclose()

        id_token = payload.get("id_token")
        if not isinstance(id_token, str):
            raise ValueError("invalid_identity_token")

        from google.auth.transport.requests import Request
        from google.oauth2.id_token import verify_oauth2_token

        try:
            claims = verify_oauth2_token(
                id_token,
                Request(),
                audience=self.settings.google_client_id,
                clock_skew_in_seconds=10,
            )
        except Exception as exc:
            raise ValueError("invalid_identity_token") from exc
        if claims.get("nonce") != login_state.nonce:
            raise ValueError("invalid_nonce")
        if claims.get("iss") not in {
            "https://accounts.google.com",
            "accounts.google.com",
        }:
            raise ValueError("invalid_issuer")
        if claims.get("aud") != self.settings.google_client_id:
            raise ValueError("invalid_audience")
        if claims.get("email_verified") is not True:
            raise ValueError("unverified_email")
        if not claims.get("sub") or not claims.get("email"):
            raise ValueError("invalid_identity_token")
        return claims, login_state


def create_session(db: Session, user: User, settings: Settings) -> tuple[str, UserSession]:
    token = secrets.token_urlsafe(48)
    now = utc_now()
    session = UserSession(
        user_id=user.id,
        token_hash=token_hash(token, settings.session_secret),
        created_at=now,
        last_activity_at=now,
        expires_at=now + timedelta(seconds=settings.session_max_age),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return token, session


def revoke_user_sessions(db: Session, user_id: int) -> int:
    now = utc_now()
    sessions = (
        db.query(UserSession)
        .filter(
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
        )
        .all()
    )
    for session in sessions:
        session.revoked_at = now
    db.commit()
    return len(sessions)
