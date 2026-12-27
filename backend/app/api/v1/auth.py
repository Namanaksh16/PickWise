"""Authentication endpoints."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import check_csrf, get_optional_user, rate_limit
from app.core.errors import ApiError, bad_request, not_found, unauthorized
from app.core.mailer import smtp_configured
from app.core.security import GUEST_COOKIE, generate_token
from app.database.session import get_db
from app.models.user import User
from app.schemas import (
    ForgotPasswordIn,
    LoginIn,
    ProfileUpdateIn,
    RegisterIn,
    ResetPasswordIn,
    VerifyEmailIn,
)
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()
auth_limit = rate_limit("auth", settings.RATE_LIMIT_AUTH_PER_MINUTE)


def serialize_user(db: Session, user: User) -> dict[str, Any]:
    profile = user.profile
    return {
        "id": user.id, "email": user.email, "role": user.role, "email_verified": user.email_verified,
        "is_active": user.is_active, "full_name": profile.full_name if profile else None,
        "avatar_url": profile.avatar_url if profile else None, "bio": profile.bio if profile else None,
        "has_password": bool(user.password_hash),
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
    }


def serialize_preferences(user: User) -> dict[str, Any]:
    pref = user.preferences
    if not pref:
        return {}
    return {
        "preferred_brands": pref.preferred_brands, "preferred_retailers": pref.preferred_retailers, "sizes": pref.sizes,
        "budget_min": pref.budget_min, "budget_max": pref.budget_max, "currency": pref.currency, "country": pref.country,
        "notify_email_alerts": pref.notify_email_alerts, "notify_price_drops": pref.notify_price_drops,
        "notify_product_updates": pref.notify_product_updates, "notify_marketing": pref.notify_marketing,
    }


@router.post("/register", dependencies=[Depends(auth_limit)])
def register(payload: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    user, token = auth_service.register_user(db, payload.email, payload.password, payload.full_name)
    auth_service.begin_session(db, user, request, response)
    dev_url = None
    if settings.APP_ENV != "production" and not smtp_configured():
        dev_url = f"{settings.FRONTEND_URL}/verify-email?token={token}"
    return {"user": serialize_user(db, user), "next": "Verify your email to secure your account.",
            "dev_verification_url": dev_url}


@router.post("/login", dependencies=[Depends(auth_limit)])
def login(payload: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    user = auth_service.authenticate(db, payload.email, payload.password)
    auth_service.begin_session(db, user, request, response)
    return {"user": serialize_user(db, user)}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db), _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    auth_service.end_session(db, request, response)
    return {"message": "Signed out"}


@router.post("/forgot-password", dependencies=[Depends(auth_limit)])
def forgot_password(payload: ForgotPasswordIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    dev_url = auth_service.request_password_reset(db, payload.email)
    return {
        "message": "If an account exists for that email, a password reset link has been sent.",
        "dev_reset_url": dev_url,
    }


@router.post("/reset-password", dependencies=[Depends(auth_limit)])
def reset_password(payload: ResetPasswordIn, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    auth_service.reset_password(db, payload.token, payload.password)
    response.delete_cookie("pw_session", path="/")
    return {"message": "Password updated. Sign in with your new password."}


@router.post("/verify-email")
def verify_email(payload: VerifyEmailIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    user = auth_service.verify_email(db, payload.token)
    return {"message": "Email verified", "email_verified": user.email_verified}


@router.post("/resend-verification")
def resend_verification(user: User = Depends(get_optional_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    if not user:
        raise unauthorized()
    if user.email_verified:
        return {"message": "Email is already verified", "dev_verification_url": None}
    dev_url = auth_service.resend_verification(db, user)
    return {"message": "Verification email sent", "dev_verification_url": dev_url}


@router.get("/me")
def me(request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    user = get_optional_user(request, db)
    # ensure guest cookie exists so anonymous history works
    if not request.cookies.get(GUEST_COOKIE):
        guest_id = generate_token(12)
        response.set_cookie(GUEST_COOKIE, guest_id, max_age=3600 * 24 * 90, httponly=True, samesite="lax", path="/")
    if not user:
        return {"authenticated": False, "user": None}
    return {"authenticated": True, "user": serialize_user(db, user), "preferences": serialize_preferences(user)}


@router.patch("/me")
def update_me(payload: ProfileUpdateIn, user: User = Depends(get_optional_user), db: Session = Depends(get_db),
              _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    if not user:
        raise unauthorized()
    profile = user.profile
    if profile:
        if payload.full_name is not None:
            profile.full_name = payload.full_name.strip()[:120] or None
        if payload.avatar_url is not None:
            profile.avatar_url = payload.avatar_url.strip()[:500] or None
        if payload.bio is not None:
            profile.bio = payload.bio.strip()[:500] or None
    db.commit()
    db.refresh(user)
    return {"user": serialize_user(db, user)}


@router.get("/google")
def google_login() -> Any:
    if not auth_service.google_configured():
        raise ApiError(503, "not_configured", "Google sign-in is not configured on this server. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET.")
    state = generate_token(16)
    resp = RedirectResponse(auth_service.google_authorize_url(state))
    resp.set_cookie("pw_oauth_state", state, max_age=600, httponly=True, samesite="lax", path="/")
    return resp


@router.get("/google/callback")
def google_callback(code: str | None = None, state: str | None = None, error: str | None = None,
                     request: Request = None, db: Session = Depends(get_db)) -> Any:  # type: ignore[assignment]
    frontend = settings.FRONTEND_URL.rstrip("/")
    if error or not code:
        return RedirectResponse(f"{frontend}/login?oauth_error=cancelled")
    cookie_state = request.cookies.get("pw_oauth_state") if request else None
    if not auth_service.google_configured() or not state or not cookie_state or state != cookie_state:
        return RedirectResponse(f"{frontend}/login?oauth_error=state_mismatch")
    try:
        info = auth_service.google_exchange_code(code)
        user = auth_service.upsert_google_user(db, info)
    except Exception:  # noqa: BLE001
        return RedirectResponse(f"{frontend}/login?oauth_error=failed")
    redirect = RedirectResponse(f"{frontend}/dashboard")
    auth_service.begin_session(db, user, request, redirect)
    redirect.delete_cookie("pw_oauth_state", path="/")
    return redirect
