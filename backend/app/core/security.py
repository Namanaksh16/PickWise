"""Password hashing, session tokens and cookie helpers."""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.user import UserSession, utcnow

settings = get_settings()
_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2, hash_len=32, salt_len=16)

SESSION_COOKIE = "pw_session"
CSRF_COOKIE = "pw_csrf"
GUEST_COOKIE = "pw_guest"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return False


def generate_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    return hmac.new(settings.SESSION_SECRET.encode(), token.encode(), hashlib.sha256).hexdigest()


def constant_time_compare(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def create_session(db: Session, user_id: int, ip: str | None, user_agent: str | None) -> tuple[str, UserSession]:
    raw = generate_token(40)
    session = UserSession(
        user_id=user_id,
        token_hash=hash_token(raw),
        ip_address=ip,
        user_agent=(user_agent or "")[:400] or None,
        expires_at=utcnow() + timedelta(days=settings.SESSION_TTL_DAYS),
    )
    db.add(session)
    db.flush()
    return raw, session


def _cookie_secure() -> bool:
    return settings.COOKIE_SECURE or settings.APP_ENV == "production"


def set_session_cookies(response: Response, raw_token: str, csrf_token: str) -> None:
    max_age = settings.SESSION_TTL_DAYS * 24 * 3600
    response.set_cookie(
        SESSION_COOKIE,
        raw_token,
        max_age=max_age,
        httponly=True,
        secure=_cookie_secure(),
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf_token,
        max_age=max_age,
        httponly=False,
        secure=_cookie_secure(),
        samesite="lax",
        path="/",
    )


def clear_session_cookies(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
