"""Placeholders for retailer APIs that require partner approval.

No endpoints are invented here. These adapters exist so the provider registry
reports their real state ("not_configured") instead of hiding them or faking
live results. See docs/INTEGRATIONS.md for the approval process of each partner.
"""
from __future__ import annotations

from typing import Any

from app.core.config import get_settings
from app.providers.base import BaseProvider, ProviderNotConfigured


class PartnerRetailerProvider(BaseProvider):
    kind = "retailer_api"
    is_synthetic = False

    def is_configured(self) -> bool:
        # Partner approval + credentials are required; enabling the flag alone is not enough.
        return False

    def _not_ready(self) -> None:
        raise ProviderNotConfigured(
            f"{self.label} requires an approved affiliate/partner agreement and API credentials. "
            "See docs/INTEGRATIONS.md."
        )

    def search_products(self, query: str, parsed: dict[str, Any] | None = None, limit: int = 20) -> list[dict[str, Any]]:
        self._not_ready()
        return []

    def get_product_details(self, product_id: str) -> dict[str, Any] | None:
        self._not_ready()
        return None

    def get_product_prices(self, product_id: str) -> list[dict[str, Any]]:
        self._not_ready()
        return []

    def get_product_reviews(self, product_id: str) -> list[dict[str, Any]]:
        self._not_ready()
        return []

    def get_product_availability(self, product_id: str) -> dict[str, Any]:
        self._not_ready()
        return {}

    def get_product_images(self, product_id: str) -> list[str]:
        self._not_ready()
        return []

    def get_product_specifications(self, product_id: str) -> dict[str, str]:
        self._not_ready()
        return {}


class AmazonPAAPIProvider(PartnerRetailerProvider):
    name = "amazon_paapi"
    label = "Amazon India (Product Advertising API)"
    requires = "Approved Amazon Associates account + PA-API access key, secret and partner tag"


class FlipkartAffiliateProvider(PartnerRetailerProvider):
    name = "flipkart_affiliate"
    label = "Flipkart (Affiliate API)"
    requires = "Approved Flipkart affiliate account + API credentials"


class WebSearchProvider(BaseProvider):
    """Authorised web research adapter placeholder.

    A real implementation needs an approved search API. Until then the provider
    reports not_configured and the app shows that web research was not used.
    """

    name = "web_search"
    label = "Web research (authorised search API)"
    kind = "search"
    is_synthetic = False
    requires = "SEARCH_PROVIDER and SEARCH_API_KEY for an authorised search API"

    def is_configured(self) -> bool:
        return False

    def _not_ready(self) -> None:
        raise ProviderNotConfigured("No authorised web search provider is configured")

    def search_products(self, query: str, parsed: dict[str, Any] | None = None, limit: int = 20) -> list[dict[str, Any]]:
        self._not_ready()
        return []

    def get_product_details(self, product_id: str) -> dict[str, Any] | None:
        self._not_ready()
        return None

    def get_product_prices(self, product_id: str) -> list[dict[str, Any]]:
        self._not_ready()
        return []

    def get_product_reviews(self, product_id: str) -> list[dict[str, Any]]:
        self._not_ready()
        return []

    def get_product_availability(self, product_id: str) -> dict[str, Any]:
        self._not_ready()
        return {}

    def get_product_images(self, product_id: str) -> list[str]:
        self._not_ready()
        return []

    def get_product_specifications(self, product_id: str) -> dict[str, str]:
        self._not_ready()
        return {}
