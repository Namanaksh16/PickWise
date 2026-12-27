"""Shared FastAPI dependencies for auth, guest sessions and rate limiting."""
from __future__ import annotations

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from app.core.cache import cache
from app.core.config import get_settings
from app.core.errors import forbidden, too_many, unauthorized
from app.core.security import CSRF_COOKIE, GUEST_COOKIE, SESSION_COOKIE, hash_token
from app.database.session import get_db
from app.models.user import User, UserSession, utcnow

settings = get_settings()


def _resolve_session(db: Session, request: Request) -> tuple[User | None, UserSession | None]:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None, None
    session = (
        db.query(UserSession)
        .filter(UserSession.token_hash == hash_token(token), UserSession.revoked_at.is_(None))
        .first()
    )
    if not session or session.expires_at < utcnow():
        return None, None
    user = db.get(User, session.user_id)
    if not user or not user.is_active:
        return None, session
    return user, session


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    user, _ = _resolve_session(db, request)
    return user


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user, _ = _resolve_session(db, request)
    if not user:
        raise unauthorized()
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise forbidden("Administrator access required")
    return user


def get_session_id(request: Request) -> str:
    """Stable anonymous identifier for guest history (cookie is set by middleware)."""
    return request.cookies.get(GUEST_COOKIE) or "anonymous"


def check_csrf(request: Request, x_csrf_token: str | None = Header(default=None)) -> None:
    """Double-submit cookie check for cookie-authenticated state changes."""
    csrf_cookie = request.cookies.get(CSRF_COOKIE)
    if csrf_cookie and not x_csrf_token:
        raise forbidden("Missing CSRF token", code="csrf_missing")
    if csrf_cookie and x_csrf_token != csrf_cookie:
        raise forbidden("Invalid CSRF token", code="csrf_invalid")


def rate_limit(bucket: str, limit: int) -> None:
    """Dependency factory: simple fixed-window rate limit per client IP + bucket."""

    def _check(request: Request) -> None:
        if settings.APP_ENV == "test":
            return
        client_ip = request.client.host if request.client else "unknown"
        key = f"rl:{bucket}:{client_ip}"
        count = cache.incr(key, ttl=60)
        if count > limit:
            raise too_many()

    return _check
