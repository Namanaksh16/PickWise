"""Authentication service: registration, login, sessions, tokens, OAuth helpers."""
from __future__ import annotations

import re
from datetime import timedelta
from typing import Any

from fastapi import Request, Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import bad_request, conflict, unauthorized
from app.core.mailer import send_email
from app.core.security import (
    clear_session_cookies,
    create_session,
    generate_token,
    hash_password,
    hash_token,
    set_session_cookies,
    verify_password,
)
from app.models import AuthToken, User, UserPreference, UserProfile, UserSession, Wishlist
from app.models.user import utcnow

settings = get_settings()
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LEN = 8


def _client_info(request: Request | None) -> tuple[str | None, str | None]:
    if request is None:
        return None, None
    ip = request.client.host if request.client else None
    return ip, request.headers.get("user-agent")


def validate_email(email: str) -> str:
    email = (email or "").strip().lower()
    if not EMAIL_RE.match(email) or len(email) > 255:
        raise bad_request("Enter a valid email address", code="invalid_email")
    return email


def validate_password(password: str) -> None:
    if len(password or "") < MIN_PASSWORD_LEN:
        raise bad_request(f"Password must be at least {MIN_PASSWORD_LEN} characters", code="weak_password")
    if password.lower() == password or password.upper() == password or not re.search(r"\d", password):
        raise bad_request("Password must include upper and lower case letters and a number", code="weak_password")


def register_user(db: Session, email: str, password: str, full_name: str | None) -> tuple[User, str]:
    email = validate_email(email)
    validate_password(password)
    if db.query(User).filter(User.email == email).first():
        raise conflict("An account with this email already exists", code="email_taken")
    user = User(email=email, password_hash=hash_password(password), role="user", is_active=True, email_verified=False)
    db.add(user)
    db.flush()
    db.add(UserProfile(user_id=user.id, full_name=(full_name or "").strip()[:120] or None))
    db.add(UserPreference(user_id=user.id))
    db.flush()
    db.add(Wishlist(user_id=user.id, name="My Wishlist"))
    token = create_auth_token(db, user.id, "verify_email", hours=48)
    verify_url = f"{settings.FRONTEND_URL}/verify-email?token={token}"
    send_email(email, "Verify your PickWise email", f"Welcome to PickWise!\n\nVerify your email: {verify_url}\n\nThis link expires in 48 hours.")
    db.commit()
    db.refresh(user)
    return user, token


def authenticate(db: Session, email: str, password: str) -> User:
    email = (email or "").strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(password, user.password_hash):
        raise unauthorized("Invalid email or password", code="invalid_credentials")
    if not user.is_active:
        raise unauthorized("This account is disabled", code="account_disabled")
    return user


def begin_session(db: Session, user: User, request: Request | None, response: Response) -> str:
    from app.core.security import CSRF_COOKIE

    raw, _session = create_session(db, user.id, *_client_info(request))
    user.last_login_at = utcnow()
    csrf_token = generate_token(24)
    set_session_cookies(response, raw, csrf_token)
    response.headers["X-CSRF-Token"] = csrf_token
    db.commit()
    return csrf_token


def end_session(db: Session, request: Request, response: Response) -> None:
    from app.core.security import SESSION_COOKIE

    token = request.cookies.get(SESSION_COOKIE)
    if token:
        session = db.query(UserSession).filter(UserSession.token_hash == hash_token(token)).first()
        if session and not session.revoked_at:
            session.revoked_at = utcnow()
            db.commit()
    clear_session_cookies(response)


def create_auth_token(db: Session, user_id: int, kind: str, hours: int = 24) -> str:
    raw = generate_token(32)
    db.add(AuthToken(user_id=user_id, kind=kind, token_hash=hash_token(raw), expires_at=utcnow() + timedelta(hours=hours)))
    db.flush()
    return raw


def consume_auth_token(db: Session, raw_token: str, kind: str) -> User:
    token_row = db.query(AuthToken).filter(AuthToken.token_hash == hash_token(raw_token or ""), AuthToken.kind == kind).first()
    if not token_row or token_row.used_at is not None or token_row.expires_at < utcnow():
        raise bad_request("This link is invalid or has expired", code="invalid_token")
    user = db.get(User, token_row.user_id)
    if not user:
        raise bad_request("This link is invalid or has expired", code="invalid_token")
    token_row.used_at = utcnow()
    return user


def request_password_reset(db: Session, email: str) -> str | None:
    """Always returns success to callers; returns raw token for dev responses when SMTP is missing."""
    user = db.query(User).filter(User.email == (email or "").strip().lower()).first()
    if not user or not user.is_active:
        return None
    raw = create_auth_token(db, user.id, "reset_password", hours=2)
    reset_url = f"{settings.FRONTEND_URL}/reset-password?token={raw}"
    result = send_email(user.email, "Reset your PickWise password", f"Reset your password: {reset_url}\n\nThis link expires in 2 hours.")
    db.commit()
    if settings.APP_ENV != "production" and not result.get("sent"):
        return reset_url
    return None


def reset_password(db: Session, token: str, new_password: str) -> User:
    validate_password(new_password)
    user = consume_auth_token(db, token, "reset_password")
    user.password_hash = hash_password(new_password)
    # revoke all existing sessions after password change
    db.query(UserSession).filter(UserSession.user_id == user.id, UserSession.revoked_at.is_(None)).update(
        {"revoked_at": utcnow()}
    )
    db.commit()
    return user


def verify_email(db: Session, token: str) -> User:
    user = consume_auth_token(db, token, "verify_email")
    user.email_verified = True
    db.commit()
    return user


def resend_verification(db: Session, user: User) -> str | None:
    raw = create_auth_token(db, user.id, "verify_email", hours=48)
    verify_url = f"{settings.FRONTEND_URL}/verify-email?token={raw}"
    result = send_email(user.email, "Verify your PickWise email", f"Verify your email: {verify_url}")
    db.commit()
    if settings.APP_ENV != "production" and not result.get("sent"):
        return verify_url
    return None


# -- Google OAuth (implemented with Google's documented OAuth 2.0 endpoints) ---
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"


def google_configured() -> bool:
    return bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)


def google_redirect_url() -> str:
    return f"{settings.BACKEND_URL.rstrip('/')}/api/v1/auth/google/callback"


def google_authorize_url(state: str) -> str:
    from urllib.parse import urlencode

    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": google_redirect_url(),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "online",
        "prompt": "select_account",
    }
    return GOOGLE_AUTH_URL + "?" + urlencode(params)


def google_exchange_code(code: str) -> dict[str, Any]:
    import httpx

    with httpx.Client(timeout=10) as client:
        token_resp = client.post(GOOGLE_TOKEN_URL, data={
            "code": code, "client_id": settings.GOOGLE_CLIENT_ID, "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "redirect_uri": google_redirect_url(), "grant_type": "authorization_code",
        })
        token_resp.raise_for_status()
        access_token = token_resp.json().get("access_token")
        if not access_token:
            raise bad_request("Google sign-in failed", code="oauth_failed")
        info_resp = client.get(GOOGLE_USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"})
        info_resp.raise_for_status()
        return info_resp.json()


def upsert_google_user(db: Session, info: dict[str, Any]) -> User:
    email = (info.get("email") or "").strip().lower()
    if not email:
        raise bad_request("Google account did not return an email", code="oauth_failed")
    user = db.query(User).filter(User.email == email).first()
    if user:
        if not user.is_active:
            raise unauthorized("This account is disabled", code="account_disabled")
        if info.get("email_verified"):
            user.email_verified = True
        return user
    user = User(email=email, password_hash=None, role="user", is_active=True, email_verified=bool(info.get("email_verified", True)))
    db.add(user)
    db.flush()
    db.add(UserProfile(user_id=user.id, full_name=info.get("name"), avatar_url=info.get("picture")))
    db.add(UserPreference(user_id=user.id))
    db.add(Wishlist(user_id=user.id, name="My Wishlist"))
    db.commit()
    db.refresh(user)
    return user
