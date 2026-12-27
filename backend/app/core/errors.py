"""Consistent API errors."""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status


class ApiError(HTTPException):
    def __init__(self, status_code: int, code: str, message: str, details: Any = None) -> None:
        super().__init__(
            status_code=status_code,
            detail={"code": code, "message": message, "details": details},
        )


def bad_request(message: str, code: str = "bad_request", details: Any = None) -> ApiError:
    return ApiError(status.HTTP_400_BAD_REQUEST, code, message, details)


def unauthorized(message: str = "Authentication required", code: str = "unauthorized") -> ApiError:
    return ApiError(status.HTTP_401_UNAUTHORIZED, code, message)


def forbidden(message: str = "You do not have access to this resource", code: str = "forbidden") -> ApiError:
    return ApiError(status.HTTP_403_FORBIDDEN, code, message)


def not_found(message: str = "Resource not found", code: str = "not_found") -> ApiError:
    return ApiError(status.HTTP_404_NOT_FOUND, code, message)


def conflict(message: str, code: str = "conflict") -> ApiError:
    return ApiError(status.HTTP_409_CONFLICT, code, message)


def too_many(message: str = "Too many requests. Please wait and try again.") -> ApiError:
    return ApiError(status.HTTP_429_TOO_MANY_REQUESTS, "rate_limited", message)
