"""Common provider adapter interface.

Every integration implements the same methods, normalises data into a common
shape and reports honest availability. A provider without credentials reports
"not_configured" and never returns fabricated data.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any

from app.models.user import utcnow


class ProviderError(Exception):
    """Recoverable provider failure (network, bad response, rate limit...)."""

    def __init__(self, message: str, http_status: int | None = None) -> None:
        super().__init__(message)
        self.http_status = http_status


class ProviderNotConfigured(ProviderError):
    """Provider credentials or approval are not available."""


@dataclass
class ProviderStatus:
    name: str
    label: str
    configured: bool
    status: str  # ok | not_configured | error | disabled
    kind: str  # demo | feed | retailer_api | search
    is_synthetic: bool
    message: str = ""
    requires: str = ""
    last_checked_at: str = field(default_factory=lambda: utcnow().isoformat())
    last_latency_ms: float | None = None
    last_error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class BaseProvider(ABC):
    name: str = "base"
    label: str = "Base provider"
    kind: str = "retailer_api"
    is_synthetic: bool = False
    requires: str = ""

    def __init__(self) -> None:
        self._last_latency_ms: float | None = None
        self._last_error: str | None = None

    # -- availability -------------------------------------------------------
    @abstractmethod
    def is_configured(self) -> bool:
        ...

    def status(self) -> ProviderStatus:
        configured = self.is_configured()
        if not configured:
            return ProviderStatus(
                name=self.name, label=self.label, configured=False, status="not_configured",
                kind=self.kind, is_synthetic=self.is_synthetic,
                message=f"{self.label} is not configured on this server.",
                requires=self.requires, last_latency_ms=self._last_latency_ms, last_error=self._last_error,
            )
        return ProviderStatus(
            name=self.name, label=self.label, configured=True, status="ok", kind=self.kind,
            is_synthetic=self.is_synthetic, message=f"{self.label} is ready.",
            requires=self.requires, last_latency_ms=self._last_latency_ms, last_error=self._last_error,
        )

    # -- interface ----------------------------------------------------------
    @abstractmethod
    def search_products(self, query: str, parsed: dict[str, Any] | None = None, limit: int = 20) -> list[dict[str, Any]]:
        """Return normalised listings for a query."""

    @abstractmethod
    def get_product_details(self, product_id: str) -> dict[str, Any] | None:
        ...

    @abstractmethod
    def get_product_prices(self, product_id: str) -> list[dict[str, Any]]:
        ...

    @abstractmethod
    def get_product_reviews(self, product_id: str) -> list[dict[str, Any]]:
        ...

    @abstractmethod
    def get_product_availability(self, product_id: str) -> dict[str, Any]:
        ...

    @abstractmethod
    def get_product_images(self, product_id: str) -> list[str]:
        ...

    @abstractmethod
    def get_product_specifications(self, product_id: str) -> dict[str, str]:
        ...

    @staticmethod
    def normalize_listing(listing: dict[str, Any]) -> dict[str, Any]:
        """Normalise a raw listing into the common structure used by the pipeline."""
        price = listing.get("price")
        return {
            "provider": listing.get("provider"),
            "source_id": str(listing.get("source_id") or listing.get("id") or ""),
            "title": str(listing.get("title") or "").strip(),
            "brand": listing.get("brand"),
            "model_number": listing.get("model_number"),
            "gtin": listing.get("gtin"),
            "category_slug": listing.get("category_slug") or listing.get("category"),
            "description": listing.get("description"),
            "image_url": listing.get("image_url"),
            "attributes": listing.get("attributes") or {},
            "features": listing.get("features") or [],
            "tags": listing.get("tags") or [],
            "use_cases": listing.get("use_cases") or [],
            "specs": listing.get("specs") or {},
            "price": float(price) if price is not None else None,
            "mrp": float(listing["mrp"]) if listing.get("mrp") is not None else None,
            "currency": listing.get("currency") or "INR",
            "retailer": listing.get("retailer") or listing.get("provider"),
            "retailer_url": listing.get("retailer_url") or listing.get("url"),
            "shipping_cost": float(listing.get("shipping_cost") or 0),
            "delivery_estimate": listing.get("delivery_estimate"),
            "seller_name": listing.get("seller_name"),
            "in_stock": bool(listing.get("in_stock", True)),
            "warranty": listing.get("warranty"),
            "return_policy": listing.get("return_policy"),
            "offers": listing.get("offers") or [],
            "rating": listing.get("rating"),
            "rating_count": listing.get("rating_count"),
            "reviews": listing.get("reviews") or [],
            "is_synthetic": bool(listing.get("is_synthetic", False)),
            "fetched_at": datetime.utcnow().isoformat(),
        }
