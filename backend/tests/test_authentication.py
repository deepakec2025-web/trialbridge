from datetime import datetime, timedelta, timezone
from unittest.mock import Mock
import httpx

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.db.database import get_db
from app.main import app
from app.models.auth import AuthenticationAuditLog, OAuthLoginState, User, UserSession
from app.services.auth_service import create_session, token_hash
from app.services.auth_service import GoogleOIDCService


@pytest.fixture
def auth_context(db_session):
    db, _ = db_session
    settings = Settings(
        database_url="sqlite://",
        app_env="test",
        frontend_base_url="http://localhost:3000",
        google_client_id="google-client-id",
        google_client_secret="google-client-secret",
        google_redirect_uri="http://localhost:8000/api/auth/google/callback",
        session_secret="test-session-secret-with-at-least-32-characters",
        session_cookie_secure=True,
        initial_admin_email="admin@example.test",
    )

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as client:
        yield client, db, settings
    app.dependency_overrides.clear()


def create_user(
    db,
    *,
    email="user@example.test",
    subject="subject-1",
    role="RESEARCHER",
    status="ACTIVE",
) -> User:
    user = User(
        email=email,
        display_name=email.split("@")[0].title(),
        provider="google",
        provider_subject=subject,
        role=role,
        account_status=status,
    )
    db.add(user)
    db.commit()
    return user


def use_real_session(auth_context, user):
    client, db, settings = auth_context
    token, session = create_session(db, user, settings)
    app.dependency_overrides.pop(get_current_user, None)
    client.cookies.set(settings.session_cookie_name, token)
    return token, session


def claims(**overrides):
    value = {
        "iss": "https://accounts.google.com",
        "aud": "google-client-id",
        "sub": "subject-new",
        "email": "new-user@example.test",
        "email_verified": True,
        "name": "New User",
        "picture": "https://example.test/avatar.png",
        "nonce": "server-nonce",
    }
    value.update(overrides)
    return value


def test_google_login_uses_state_nonce_pkce_and_safe_redirect(auth_context):
    client, db, _ = auth_context
    response = client.get(
        "/api/auth/google/login",
        params={"return_to": "https://evil.example/steal"},
        follow_redirects=False,
    )
    assert response.status_code == 302
    location = response.headers["location"]
    assert "code_challenge_method=S256" in location
    assert "nonce=" in location
    state = db.query(OAuthLoginState).one()
    assert state.return_to == "/"
    assert state.state_hash != ""
    assert state.code_verifier not in location
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "secure" in cookie
    assert "samesite=lax" in cookie


@pytest.mark.parametrize(
    "expected_error",
    [
        "invalid_identity_token",
        "unverified_email",
        "invalid_issuer",
        "invalid_audience",
        "invalid_nonce",
    ],
)
def test_callback_rejects_invalid_identity_claims(
    auth_context, monkeypatch, expected_error
):
    client, db, _ = auth_context
    login = client.get("/api/auth/google/login", follow_redirects=False)
    state_value = login.cookies["trialbridge_oauth_state"]
    async def verify(_self, _db, _code, _state):
        raise ValueError(expected_error)

    monkeypatch.setattr(
        "app.api.auth.GoogleOIDCService.exchange_and_verify", verify
    )
    response = client.get(
        "/api/auth/google/callback",
        params={"code": "valid-code", "state": state_value},
        cookies={"trialbridge_oauth_state": state_value},
        follow_redirects=False,
    )
    assert response.status_code in {302, 307}
    assert f"error={expected_error}" in response.headers["location"]
    assert not response.cookies.get("trialbridge_session")
    assert db.query(User).count() == 0


def test_callback_bootstraps_only_configured_admin_and_creates_hash_only_session(
    auth_context, monkeypatch
):
    client, db, settings = auth_context
    login = client.get(
        "/api/auth/google/login",
        params={"return_to": "/reports"},
        follow_redirects=False,
    )
    state = login.cookies["trialbridge_oauth_state"]
    saved = db.query(OAuthLoginState).one()

    async def verify(_self, _db, _code, _state):
        return claims(
            sub="admin-sub",
            email="admin@example.test",
            name="Initial Admin",
        ), saved

    monkeypatch.setattr(
        "app.api.auth.GoogleOIDCService.exchange_and_verify", verify
    )
    response = client.get(
        "/api/auth/google/callback",
        params={"code": "valid-code", "state": state},
        cookies={"trialbridge_oauth_state": state},
        follow_redirects=False,
    )
    assert response.headers["location"] == "http://localhost:3000/reports"
    user = db.query(User).one()
    session = db.query(UserSession).one()
    raw_cookie = response.cookies[settings.session_cookie_name]
    assert user.role == "ADMIN"
    assert user.account_status == "ACTIVE"
    assert session.token_hash == token_hash(raw_cookie, settings.session_secret)
    assert raw_cookie not in session.token_hash
    assert "httponly" in response.headers["set-cookie"].lower()
    event = db.query(AuthenticationAuditLog).filter_by(action="authentication.login").one()
    assert event.outcome == "SUCCESS"
    assert "token" not in event.safe_metadata


def test_new_verified_non_admin_is_pending_without_session(auth_context, monkeypatch):
    client, db, _ = auth_context
    login = client.get("/api/auth/google/login", follow_redirects=False)
    state = login.cookies["trialbridge_oauth_state"]
    saved = db.query(OAuthLoginState).one()

    async def verify(_self, _db, _code, _state):
        return claims(), saved

    monkeypatch.setattr(
        "app.api.auth.GoogleOIDCService.exchange_and_verify", verify
    )
    response = client.get(
        "/api/auth/google/callback",
        params={"code": "code", "state": state},
        cookies={"trialbridge_oauth_state": state},
        follow_redirects=False,
    )
    user = db.query(User).one()
    assert response.headers["location"].endswith("error=account_pending")
    assert user.role == "VIEWER"
    assert user.account_status == "PENDING"
    assert db.query(UserSession).count() == 0


def test_invalid_state_is_rejected_without_account_creation(auth_context):
    client, db, _ = auth_context
    client.get("/api/auth/google/login", follow_redirects=False)
    response = client.get(
        "/api/auth/google/callback",
        params={"code": "code", "state": "wrong"},
        cookies={"trialbridge_oauth_state": "different"},
        follow_redirects=False,
    )
    assert response.status_code in {302, 307}
    assert db.query(User).count() == 0
    assert db.query(AuthenticationAuditLog).one().outcome == "FAILURE"


def test_expired_session_is_rejected_and_revoked(auth_context):
    client, db, settings = auth_context
    user = create_user(db)
    token, session = use_real_session(auth_context, user)
    session.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()
    response = client.get("/api/auth/me")
    assert response.status_code == 401
    assert db.get(UserSession, session.id).revoked_at is not None
    assert settings.session_cookie_name in client.cookies
    assert token not in str(db.get(UserSession, session.id).token_hash)


def test_suspended_account_session_is_restricted_and_revoked(auth_context):
    client, db, _ = auth_context
    user = create_user(db)
    _, session = use_real_session(auth_context, user)
    user.account_status = "SUSPENDED"
    db.commit()
    response = client.get("/api/auth/me")
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "account_restricted"
    assert db.get(UserSession, session.id).revoked_at is not None
    assert db.query(AuthenticationAuditLog).filter_by(
        action="access.account_restricted"
    ).one()


def test_logout_revokes_current_session(auth_context):
    client, db, _ = auth_context
    user = create_user(db)
    _, session = use_real_session(auth_context, user)
    response = client.post(
        "/api/auth/logout",
        headers={"Origin": "http://localhost:3000"},
    )
    assert response.status_code == 204
    assert db.get(UserSession, session.id).revoked_at is not None
    assert "max-age=0" in response.headers["set-cookie"].lower()


def test_csrf_rejects_cross_origin_cookie_request(auth_context):
    client, db, _ = auth_context
    user = create_user(db)
    use_real_session(auth_context, user)
    response = client.post(
        "/api/auth/logout-all",
        headers={"Origin": "https://attacker.example"},
    )
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "csrf_rejected"
    assert db.query(UserSession).one().revoked_at is None


def test_logout_all_and_single_session_revocation(auth_context):
    client, db, settings = auth_context
    user = create_user(db)
    token, current = create_session(db, user, settings)
    _, other = create_session(db, user, settings)
    app.dependency_overrides.pop(get_current_user, None)
    client.cookies.set(settings.session_cookie_name, token)
    list_response = client.get("/api/auth/sessions")
    assert list_response.status_code == 200
    assert any(item["current"] for item in list_response.json())
    revoked = client.delete(
        f"/api/auth/sessions/{other.id}",
        headers={"Origin": "http://localhost:3000"},
    )
    assert revoked.status_code == 204
    assert db.get(UserSession, other.id).revoked_at is not None
    all_response = client.post(
        "/api/auth/logout-all",
        headers={"Origin": "http://localhost:3000"},
    )
    assert all_response.status_code == 204
    assert all(record.revoked_at is not None for record in db.query(UserSession).all())


@pytest.mark.parametrize("role", ["VIEWER", "REVIEWER", "RESEARCHER"])
def test_admin_apis_are_forbidden_to_non_admin(auth_context, role):
    client, db, _ = auth_context
    user = create_user(db, role=role)
    use_real_session(auth_context, user)
    response = client.get("/api/users")
    assert response.status_code == 403
    audit = db.query(AuthenticationAuditLog).filter_by(action="access.unauthorized").one()
    assert audit.outcome == "DENIED"


def test_unauthenticated_and_forbidden_research_write(auth_context):
    client, db, _ = auth_context
    app.dependency_overrides.pop(get_current_user, None)
    client.cookies.clear()
    unauthenticated = client.get("/api/synthetic/cohorts")
    assert unauthenticated.status_code == 401

    viewer = create_user(db, role="VIEWER", status="ACTIVE")
    use_real_session(auth_context, viewer)
    forbidden = client.post(
        "/api/synthetic/cohorts/generate",
        json={
            "scenario": "T2DM",
            "profile_type": "COMPLETE",
            "patient_count": 1,
        },
        headers={"Origin": "http://localhost:3000"},
    )
    assert forbidden.status_code == 403


def test_researcher_and_reviewer_permissions_are_distinct(auth_context):
    client, db, settings = auth_context
    researcher = create_user(db, email="research@example.test", role="RESEARCHER")
    use_real_session(auth_context, researcher)
    research = client.post(
        "/api/synthetic/cohorts/generate",
        json={
            "scenario": "T2DM",
            "profile_type": "COMPLETE",
            "patient_count": 1,
        },
        headers={"Origin": settings.frontend_base_url},
    )
    assert research.status_code == 201

    reviewer = create_user(
        db, email="review@example.test", subject="review-sub", role="REVIEWER"
    )
    use_real_session(auth_context, reviewer)
    research_denied = client.post(
        "/api/synthetic/cohorts/generate",
        json={
            "scenario": "T2DM",
            "profile_type": "COMPLETE",
            "patient_count": 1,
        },
        headers={"Origin": settings.frontend_base_url},
    )
    assert research_denied.status_code == 403
    review_allowed = client.patch(
        "/api/criteria/999/review",
        json={"review_status": "REJECTED"},
        headers={"Origin": settings.frontend_base_url},
    )
    assert review_allowed.status_code == 404


def test_self_role_change_and_last_admin_are_blocked(auth_context):
    client, db, settings = auth_context
    admin = create_user(db, email="admin@example.test", subject="admin", role="ADMIN")
    use_real_session(auth_context, admin)
    self_change = client.patch(
        f"/api/users/{admin.id}/role",
        json={"role": "VIEWER"},
        headers={"Origin": settings.frontend_base_url},
    )
    assert self_change.status_code == 403
    second_admin = create_user(
        db, email="admin2@example.test", subject="admin2", role="ADMIN"
    )
    second_admin.account_status = "SUSPENDED"
    db.commit()
    disable = client.patch(
        f"/api/users/{admin.id}/status",
        json={"account_status": "SUSPENDED"},
        headers={"Origin": settings.frontend_base_url},
    )
    assert disable.status_code == 409


def test_suspending_user_revokes_sessions_and_preserves_history(auth_context):
    client, db, settings = auth_context
    admin = create_user(db, email="admin@example.test", role="ADMIN", subject="admin")
    target = create_user(
        db, email="target@example.test", role="RESEARCHER", subject="target"
    )
    _, target_session = create_session(db, target, settings)
    use_real_session(auth_context, admin)
    response = client.patch(
        f"/api/users/{target.id}/status",
        json={"account_status": "SUSPENDED"},
        headers={"Origin": settings.frontend_base_url},
    )
    assert response.status_code == 200
    assert db.get(UserSession, target_session.id).revoked_at is not None
    assert target in db.query(User).all()
    assert db.query(AuthenticationAuditLog).filter_by(action="user.status_change").one()


def test_audit_read_and_response_do_not_expose_session_secrets(auth_context):
    client, db, settings = auth_context
    admin = create_user(db, email="admin@example.test", role="ADMIN")
    token, _ = use_real_session(auth_context, admin)
    response = client.get("/api/audit-logs")
    assert response.status_code == 200
    assert token not in response.text
    assert "token_hash" not in response.text
    assert response.json()["items"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "claim_updates,expected",
    [
        ({"email_verified": False}, "unverified_email"),
        ({"iss": "https://issuer.invalid"}, "invalid_issuer"),
        ({"aud": "wrong-client"}, "invalid_audience"),
        ({"nonce": "wrong-nonce"}, "invalid_nonce"),
    ],
)
async def test_google_claim_validation(
    auth_context, monkeypatch, claim_updates, expected
):
    client, db, settings = auth_context
    service_client = httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                request=request,
                json={"id_token": "signed-google-token"},
            )
        )
    )
    service = GoogleOIDCService(settings, service_client)
    _, _, _ = service.create_login_state(db, "/")
    state_record = db.query(OAuthLoginState).one()
    state_cookie = client.get("/api/auth/google/login", follow_redirects=False).cookies[
        "trialbridge_oauth_state"
    ]
    state_record = db.query(OAuthLoginState).order_by(OAuthLoginState.id.desc()).first()
    verified = claims(nonce=state_record.nonce)
    verified.update(claim_updates)
    monkeypatch.setattr(
        "google.oauth2.id_token.verify_oauth2_token",
        lambda *_args, **_kwargs: verified,
    )
    with pytest.raises(ValueError, match=expected):
        await service.exchange_and_verify(db, "code", state_cookie)
    await service_client.aclose()


@pytest.mark.asyncio
async def test_expired_or_invalid_signature_identity_token_is_rejected(
    auth_context, monkeypatch
):
    client, db, settings = auth_context
    service_client = httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200, request=request, json={"id_token": "expired"}
            )
        )
    )
    service = GoogleOIDCService(settings, service_client)
    state, _, _ = service.create_login_state(db, "/")
    monkeypatch.setattr(
        "google.oauth2.id_token.verify_oauth2_token",
        Mock(side_effect=ValueError("expired or invalid signature")),
    )
    with pytest.raises(ValueError, match="invalid_identity_token"):
        await service.exchange_and_verify(db, "code", state)
    await service_client.aclose()
