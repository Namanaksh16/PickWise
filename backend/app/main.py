"""PickWise FastAPI application entry point."""
from __future__ import annotations

import logging
import threading
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.logging import get_logger, setup_logging
from app.core.security import CSRF_COOKIE, GUEST_COOKIE, SESSION_COOKIE, constant_time_compare, generate_token
from app.database.seed import run_seed
from app.database.session import SessionLocal, init_db

settings = get_settings()
setup_logging()
logger = get_logger("pickwise.main")

CSRF_EXEMPT_PATHS = {
    f"{settings.API_PREFIX}/auth/login",
    f"{settings.API_PREFIX}/auth/register",
    f"{settings.API_PREFIX}/auth/forgot-password",
    f"{settings.API_PREFIX}/auth/reset-password",
    f"{settings.API_PREFIX}/auth/verify-email",
    f"{settings.API_PREFIX}/auth/google/callback",
}

_worker_stop = threading.Event()


def _inline_worker() -> None:
    """In-process scheduler: evaluates price alerts and refreshes live catalog periodically."""
    from app.services.alerts_service import evaluate_alerts

    while not _worker_stop.wait(max(30, settings.WORKER_INTERVAL_SECONDS)):
        db = SessionLocal()
        try:
            result = evaluate_alerts(db)
            if result["triggered"]:
                logger.info("Inline worker triggered %s price alert(s)", len(result["triggered"]))
        except Exception as exc:  # noqa: BLE001
            logger.warning("Inline worker error: %s", exc)
            db.rollback()
        finally:
            db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    # Synthetic demo data is never seeded in live mode: live mode shows live data only.
    if settings.DEMO_SEED_ON_START and settings.APP_ENV != "test" and settings.DATA_MODE in ("demo", "hybrid"):
        db = SessionLocal()
        try:
            result = run_seed(db)
            if not result.get("skipped"):
                logger.info("Demo data seeded: %s products", result.get("products"))
        except Exception as exc:  # noqa: BLE001
            logger.warning("Seeding skipped: %s", exc)
            db.rollback()
        finally:
            db.close()
    worker_thread = None
    if settings.APP_ENV != "test":
        worker_thread = threading.Thread(target=_inline_worker, daemon=True, name="pickwise-inline-worker")
        worker_thread.start()
    try:
        yield
    finally:
        _worker_stop.set()


app = FastAPI(
    title="PickWise API",
    version="1.0.0",
    description=(
        "AI-powered shopping research API: natural language search, multi-source product aggregation, "
        "price comparison, review analysis, transparent PickWise ranking, WiseBot assistant, price alerts and admin tools."
    ),
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token", "Accept"],
    expose_headers=["X-CSRF-Token", "X-Request-ID"],
)


@app.middleware("http")
async def security_and_logging_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
    started = time.perf_counter()
    method = request.method.upper()
    path = request.url.path

    # Issue a guest identifier before route handling so anonymous history works on the first request
    new_guest: str | None = None
    if not request.cookies.get(GUEST_COOKIE):
        new_guest = generate_token(12)
        headers = [(k, v + f"; {GUEST_COOKIE}={new_guest}".encode()) if k.lower() == b"cookie" else (k, v) for k, v in request.scope.get("headers", [])]
        if not any(k.lower() == b"cookie" for k, _ in headers):
            headers.append((b"cookie", f"{GUEST_COOKIE}={new_guest}".encode()))
        request.scope["headers"] = headers
        request.scope.pop("cookies", None)

    # CSRF double-submit protection for cookie-authenticated unsafe requests
    if method in ("POST", "PUT", "PATCH", "DELETE") and path not in CSRF_EXEMPT_PATHS and request.cookies.get(SESSION_COOKIE):
        csrf_cookie = request.cookies.get(CSRF_COOKIE)
        header_token = request.headers.get("X-CSRF-Token")
        if not csrf_cookie or not header_token or not constant_time_compare(csrf_cookie, header_token):
            return JSONResponse(
                status_code=403,
                content={"error": {"code": "csrf_invalid", "message": "CSRF token missing or invalid. Refresh the page and try again.", "details": None}},
            )

    response = await call_next(request)

    if new_guest:
        response.set_cookie(
            GUEST_COOKIE, new_guest, max_age=3600 * 24 * 90, httponly=True,
            secure=settings.COOKIE_SECURE or settings.APP_ENV == "production", samesite="lax", path="/",
        )
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(self), camera=()"
    duration_ms = round((time.perf_counter() - started) * 1000, 1)
    logger.info("request", extra={"request_id": request_id, "method": method, "path": path, "status": response.status_code, "duration_ms": duration_ms})
    return response


# ---------------------------------------------------------------------------
# Error handlers: consistent JSON error shape
# ---------------------------------------------------------------------------

@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(_request: Request, exc: StarletteHTTPException):
    detail = exc.detail
    if isinstance(detail, dict) and "code" in detail:
        payload = {"error": {"code": detail.get("code"), "message": detail.get("message"), "details": detail.get("details")}}
    else:
        codes = {400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found", 405: "method_not_allowed", 409: "conflict", 429: "rate_limited"}
        payload = {"error": {"code": codes.get(exc.status_code, "http_error"), "message": str(detail), "details": None}}
    return JSONResponse(status_code=exc.status_code, content=payload)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError):
    errors = []
    for err in exc.errors():
        errors.append({"field": ".".join(str(x) for x in err.get("loc", [])[1:]), "message": err.get("msg")})
    return JSONResponse(
        status_code=422,
        content={"error": {"code": "validation_error", "message": "Invalid request data", "details": errors}},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception):
    logger.exception("Unhandled error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"error": {"code": "internal_error", "message": "Something went wrong on our side. Please try again.", "details": None}},
    )


app.include_router(api_router, prefix=settings.API_PREFIX)


@app.get("/", include_in_schema=False)
def root() -> dict[str, str]:
    return {"name": "PickWise API", "docs": "/api/docs", "health": f"{settings.API_PREFIX}/health"}
