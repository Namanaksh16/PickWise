"""Pydantic request/response schemas."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RegisterIn(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=120)


class LoginIn(BaseModel):
    email: str
    password: str


class ForgotPasswordIn(BaseModel):
    email: str


class ResetPasswordIn(BaseModel):
    token: str
    password: str = Field(min_length=8, max_length=128)


class VerifyEmailIn(BaseModel):
    token: str


class ProfileUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    avatar_url: str | None = Field(default=None, max_length=500)
    bio: str | None = Field(default=None, max_length=500)


class PreferencesUpdateIn(BaseModel):
    preferred_brands: list[str] | None = None
    preferred_retailers: list[str] | None = None
    sizes: dict[str, str] | None = None
    budget_min: float | None = Field(default=None, ge=0)
    budget_max: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=3)
    country: str | None = Field(default=None, max_length=2)
    notify_email_alerts: bool | None = None
    notify_price_drops: bool | None = None
    notify_product_updates: bool | None = None
    notify_marketing: bool | None = None


class NaturalSearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    conversation_id: int | None = None
    context: dict[str, Any] | None = None
    filters: dict[str, Any] | None = None
    sort: str = "best"
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=12, ge=1, le=48)


class RecommendationIn(BaseModel):
    query: str | None = Field(default=None, max_length=500)
    category: str | None = None
    max_price: float | None = Field(default=None, ge=0)
    min_price: float | None = Field(default=None, ge=0)
    features: list[str] | None = None
    use_case: str | None = None
    brands: list[str] | None = None
    limit: int = Field(default=8, ge=1, le=20)
    conversation_context: dict[str, Any] | None = None


class CompareIn(BaseModel):
    product_ids: list[int] = Field(min_length=1, max_length=5)
    query: str | None = Field(default=None, max_length=500)
    save: bool = False
    title: str | None = Field(default=None, max_length=300)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: int | None = None
    product_id: int | None = None


class WishlistIn(BaseModel):
    product_id: int


class AlertIn(BaseModel):
    product_id: int
    target_price: float = Field(gt=0, le=10_000_000)


class AlertUpdateIn(BaseModel):
    target_price: float | None = Field(default=None, gt=0, le=10_000_000)
    is_active: bool | None = None


class RankingConfigIn(BaseModel):
    weights: dict[str, float] | None = None
    params: dict[str, Any] | None = None
    description: str | None = None

    @field_validator("weights")
    @classmethod
    def _weights_valid(cls, v: dict[str, float] | None) -> dict[str, float] | None:
        if v is None:
            return v
        allowed = {"adjusted_rating", "review_quantity", "review_sentiment", "value_for_money", "requirement_match", "reliability", "expert_assessment"}
        unknown = set(v) - allowed
        if unknown:
            raise ValueError(f"Unknown weight keys: {sorted(unknown)}")
        if any(w < 0 for w in v.values()):
            raise ValueError("Weights must not be negative")
        total = sum(v.values())
        if total <= 0:
            raise ValueError("Weight sum must be greater than zero")
        # normalise to sum 1
        return {k: round(w / total, 4) for k, w in v.items()}


class AdminProductUpdateIn(BaseModel):
    is_active: bool | None = None
    name: str | None = Field(default=None, max_length=300)
    description: str | None = Field(default=None, max_length=4000)
    features: list[str] | None = None


class MatchDecisionIn(BaseModel):
    decision: Literal["merge", "reject"]


class AdminCategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    slug: str = Field(min_length=1, max_length=120)
    description: str | None = None
    icon: str | None = None
    search_keywords: list[str] = []
    scoring_criteria: list[str] = []
    average_rating: float = Field(default=4.2, ge=1, le=5)


class AdminUserUpdateIn(BaseModel):
    is_active: bool | None = None
    role: Literal["user", "admin"] | None = None


class RunJobIn(BaseModel):
    job_type: Literal["price_alerts", "refresh_catalog"]


class ExportOut(BaseModel):
    model_config = ConfigDict(extra="allow")
    exported_at: str
    user: dict[str, Any]
