"""Generic authorised product feed adapter.

Connects to a JSON product feed that the operator is licensed to use
(PRODUCT_FEED_URL). The feed contract is documented in docs/INTEGRATIONS.md.
This is the only live retail data adapter that works from configuration alone.
"""
from __future__ import annotations

import time
from typing import Any

import httpx

from app.core.cache import cache
from app.core.config import get_settings
from app.core.logging import get_logger
from app.providers.base import BaseProvider, ProviderError, ProviderNotConfigured

logger = get_logger("pickwise.providers.feed")
settings = get_settings()


class GenericFeedProvider(BaseProvider):
    name = "generic_feed"
    label = "Authorised product feed"
    kind = "feed"
    is_synthetic = False
    requires = "PRODUCT_FEED_URL (and PRODUCT_FEED_API_KEY if your feed requires it)"

    def is_configured(self) -> bool:
        return bool(settings.PRODUCT_FEED_URL)

    def _require(self) -> None:
        if not self.is_configured():
            raise ProviderNotConfigured("PRODUCT_FEED_URL is not set")

    def _fetch(self) -> dict[str, Any] | None:
        self._require()
        cache_key = "feed:full"
        cached = cache.get(cache_key)
        if cached:
            return cached
        headers = {"Accept": "application/json", "User-Agent": "PickWise/1.0 (+product-research)"}
        if settings.PRODUCT_FEED_API_KEY:
            headers["X-API-Key"] = settings.PRODUCT_FEED_API_KEY
        started = time.perf_counter()
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                with httpx.Client(timeout=settings.REQUEST_TIMEOUT_SECONDS) as client:
                    resp = client.get(settings.PRODUCT_FEED_URL, headers=headers)
                    if resp.status_code == 429 or resp.status_code >= 500:
                        raise ProviderError(f"Feed returned HTTP {resp.status_code}", resp.status_code)
                    resp.raise_for_status()
                    data = resp.json()
                self._last_latency_ms = round((time.perf_counter() - started) * 1000, 1)
                self._last_error = None
                if not isinstance(data, dict) or not isinstance(data.get("products", []), list):
                    raise ProviderError("Feed payload does not match the documented format")
                cache.set(cache_key, data)
                return data
            except ProviderError as exc:
                if exc.http_status == 429 and attempt >= 2:
                    raise
                last_exc = exc
            except Exception as exc:  # noqa: BLE001 - network errors
                last_exc = exc
            # exponential backoff: 0.4s, 0.8s
            time.sleep(0.4 * (2 ** attempt))
        self._last_error = str(last_exc)
        raise ProviderError(f"Feed request failed after retries: {last_exc}")

    def _products(self) -> list[dict[str, Any]]:
        data = self._fetch() or {}
        return data.get("products", []) or []

    def search_products(self, query: str, parsed: dict[str, Any] | None = None, limit: int = 20) -> list[dict[str, Any]]:
        parsed = parsed or {}
        results: list[dict[str, Any]] = []
        q = (query or "").lower()
        category = parsed.get("category")
        for item in self._products():
            blob = f"{item.get('title', '')} {item.get('brand', '')} {' '.join(item.get('features', []) or [])} {item.get('category_slug', '')}".lower()
            if category and item.get("category_slug") and item.get("category_slug") != category:
                continue
            if q and not category and not any(tok in blob for tok in q.split() if len(tok) > 2):
                continue
            listing = dict(item)
            listing["provider"] = self.name
            listing["source_id"] = str(item.get("id") or item.get("source_id") or "")
            listing["is_synthetic"] = False
            results.append(self.normalize_listing(listing))
            if len(results) >= limit:
                break
        return results

    def _find(self, product_id: str) -> dict[str, Any] | None:
        for item in self._products():
            if str(item.get("id")) == str(product_id) or str(item.get("source_id")) == str(product_id):
                return item
        return None

    def get_product_details(self, product_id: str) -> dict[str, Any] | None:
        item = self._find(product_id)
        if not item:
            return None
        listing = dict(item)
        listing["provider"] = self.name
        listing["source_id"] = str(item.get("id"))
        return self.normalize_listing(listing)

    def get_product_prices(self, product_id: str) -> list[dict[str, Any]]:
        item = self._find(product_id)
        if not item or item.get("price") is None:
            return []
        return [{
            "retailer": item.get("retailer") or self.name,
            "price": float(item["price"]),
            "mrp": item.get("mrp"),
            "currency": item.get("currency", "INR"),
            "url": item.get("url"),
            "in_stock": bool(item.get("in_stock", True)),
        }]

    def get_product_reviews(self, product_id: str) -> list[dict[str, Any]]:
        item = self._find(product_id)
        if not item:
            return []
        return list(item.get("reviews") or [])

    def get_product_availability(self, product_id: str) -> dict[str, Any]:
        item = self._find(product_id)
        return {"in_stock": bool((item or {}).get("in_stock", False)), "note": (item or {}).get("stock_note")}

    def get_product_images(self, product_id: str) -> list[str]:
        item = self._find(product_id)
        return list((item or {}).get("images") or ([item["image_url"]] if item and item.get("image_url") else []))

    def get_product_specifications(self, product_id: str) -> dict[str, str]:
        item = self._find(product_id)
        return dict((item or {}).get("specs") or {})
