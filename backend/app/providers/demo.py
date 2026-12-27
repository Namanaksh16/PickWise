"""Demo mode provider.

Serves the clearly labelled synthetic demo catalogue. It implements the same
adapter interface as real providers, and is the only provider that returns
synthetic data. Live mode never instantiates or queries it.
"""
from __future__ import annotations

from typing import Any

from app.providers.base import BaseProvider, ProviderNotConfigured
from app.providers.demo_data import build_demo_catalog

_CATALOG_CACHE: tuple[list[dict[str, Any]], list[dict[str, Any]]] | None = None


def demo_catalog() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    global _CATALOG_CACHE
    if _CATALOG_CACHE is None:
        _CATALOG_CACHE = build_demo_catalog()
    return _CATALOG_CACHE


class DemoProvider(BaseProvider):
    name = "demo_catalog"
    label = "PickWise demo catalogue (synthetic)"
    kind = "demo"
    is_synthetic = True
    requires = "None (works without credentials)"

    def is_configured(self) -> bool:
        return True

    def _products(self) -> list[dict[str, Any]]:
        return demo_catalog()[1]

    def search_products(self, query: str, parsed: dict[str, Any] | None = None, limit: int = 20) -> list[dict[str, Any]]:
        parsed = parsed or {}
        category = parsed.get("category")
        max_price = parsed.get("maximum_price")
        q = (query or "").lower()
        out: list[dict[str, Any]] = []
        for p in self._products():
            if category and p["category_slug"] != category:
                continue
            listing = self._to_listing(p)
            if max_price and listing["price"] is not None and listing["price"] > max_price:
                continue
            if q and not category:
                blob = f"{p['name']} {p['brand']} {' '.join(p['features'])}".lower()
                if not any(tok in blob for tok in q.split() if len(tok) > 2):
                    continue
            out.append(listing)
            if len(out) >= limit:
                break
        return out

    def _find(self, product_slug: str) -> dict[str, Any] | None:
        for p in self._products():
            if p["slug"] == product_slug:
                return p
        return None

    def _to_listing(self, p: dict[str, Any]) -> dict[str, Any]:
        offer = p["offers"][0] if p["offers"] else None
        listing = {
            "provider": self.name, "source_id": p["slug"], "title": p["name"], "brand": p["brand"],
            "model_number": p.get("model_number"), "gtin": p.get("gtin"), "category_slug": p["category_slug"],
            "description": p["description"], "image_url": p["image_url"], "attributes": p["attributes"],
            "features": p["features"], "tags": p["tags"], "use_cases": p["use_cases"], "specs": p["specs"],
            "price": offer["price"] if offer else None, "mrp": offer["mrp"] if offer else None, "currency": "INR",
            "retailer": offer["retailer"] if offer else self.label, "retailer_url": offer["url"] if offer else None,
            "shipping_cost": offer["shipping_cost"] if offer else 0, "in_stock": offer["in_stock"] if offer else False,
            "rating": p["rating"], "rating_count": p["rating_count"], "reviews": p["reviews"],
            "is_synthetic": True,
        }
        return self.normalize_listing(listing)

    def get_product_details(self, product_id: str) -> dict[str, Any] | None:
        p = self._find(product_id)
        return self._to_listing(p) if p else None

    def get_product_prices(self, product_id: str) -> list[dict[str, Any]]:
        p = self._find(product_id)
        if not p:
            return []
        return [
            {"retailer": o["retailer"], "price": o["price"], "mrp": o["mrp"], "currency": o["currency"], "url": o["url"], "in_stock": o["in_stock"], "shipping_cost": o["shipping_cost"]}
            for o in p["offers"]
        ]

    def get_product_reviews(self, product_id: str) -> list[dict[str, Any]]:
        p = self._find(product_id)
        return list(p["reviews"]) if p else []

    def get_product_availability(self, product_id: str) -> dict[str, Any]:
        p = self._find(product_id)
        if not p:
            return {"in_stock": False}
        return {"in_stock": any(o["in_stock"] for o in p["offers"]), "offers_in_stock": sum(1 for o in p["offers"] if o["in_stock"])}

    def get_product_images(self, product_id: str) -> list[str]:
        p = self._find(product_id)
        return [p["image_url"]] if p and p.get("image_url") else []

    def get_product_specifications(self, product_id: str) -> dict[str, str]:
        p = self._find(product_id)
        return dict(p["specs"]) if p else {}
