"""Provider registry: builds adapters from configuration and runs them concurrently."""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger
from app.providers.base import BaseProvider, ProviderError, ProviderNotConfigured, ProviderStatus
from app.providers.demo import DemoProvider
from app.providers.generic_feed import GenericFeedProvider
from app.providers.retailer_stubs import (
    AmazonPAAPIProvider,
    FlipkartAffiliateProvider,
    WebSearchProvider,
)

logger = get_logger("pickwise.providers")
settings = get_settings()


@dataclass
class ProviderRunResult:
    provider: str
    status: str  # ok | error | not_configured
    listings: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None
    latency_ms: float | None = None
    http_status: int | None = None
    is_synthetic: bool = False


class ProviderRegistry:
    def __init__(self) -> None:
        self._providers: dict[str, BaseProvider] = {
            "demo_catalog": DemoProvider(),
            "generic_feed": GenericFeedProvider(),
            "amazon_paapi": AmazonPAAPIProvider(),
            "flipkart_affiliate": FlipkartAffiliateProvider(),
            "web_search": WebSearchProvider(),
        }

    def get(self, name: str) -> BaseProvider | None:
        return self._providers.get(name)

    def all(self) -> list[BaseProvider]:
        return list(self._providers.values())

    def statuses(self) -> list[ProviderStatus]:
        return [p.status() for p in self._providers.values()]

    def active_for_mode(self) -> list[BaseProvider]:
        """Providers that may contribute data in the current DATA_MODE."""
        mode = settings.DATA_MODE
        active: list[BaseProvider] = []
        if mode in ("demo", "hybrid"):
            active.append(self._providers["demo_catalog"])
        if mode in ("live", "hybrid"):
            for name in sorted(self._providers):
                provider = self._providers[name]
                if provider.is_synthetic or provider.kind not in ("feed", "retailer_api"):
                    continue
                if provider.is_configured():
                    active.append(provider)
        return active

    def run_search(self, query: str, parsed: dict[str, Any] | None, limit: int = 20) -> list[ProviderRunResult]:
        """Query all active providers concurrently. A failing provider never breaks the search."""
        providers = self.active_for_mode()
        results: list[ProviderRunResult] = []

        def _call(provider: BaseProvider) -> ProviderRunResult:
            started = time.perf_counter()
            try:
                listings = provider.search_products(query, parsed, limit)
                latency = round((time.perf_counter() - started) * 1000, 1)
                return ProviderRunResult(
                    provider=provider.name, status="ok", listings=listings, latency_ms=latency,
                    is_synthetic=provider.is_synthetic,
                )
            except ProviderNotConfigured as exc:
                return ProviderRunResult(provider=provider.name, status="not_configured", error=str(exc),
                                         latency_ms=round((time.perf_counter() - started) * 1000, 1),
                                         is_synthetic=provider.is_synthetic)
            except ProviderError as exc:
                logger.warning("provider failed", extra={"provider": provider.name})
                return ProviderRunResult(provider=provider.name, status="error", error=str(exc), http_status=exc.http_status,
                                         latency_ms=round((time.perf_counter() - started) * 1000, 1),
                                         is_synthetic=provider.is_synthetic)
            except Exception as exc:  # noqa: BLE001 - isolation boundary
                logger.exception("unexpected provider error: %s", provider.name)
                return ProviderRunResult(provider=provider.name, status="error", error=f"Unexpected error: {exc}",
                                         latency_ms=round((time.perf_counter() - started) * 1000, 1),
                                         is_synthetic=provider.is_synthetic)

        if not providers:
            return results
        max_workers = max(1, min(settings.MAX_CONCURRENT_REQUESTS, len(providers)))
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {pool.submit(_call, p): p for p in providers}
            done, _ = wait(futures, timeout=settings.REQUEST_TIMEOUT_SECONDS * 3)
            for future, provider in futures.items():
                if future in done:
                    results.append(future.result())
                else:
                    results.append(ProviderRunResult(provider=provider.name, status="error", error="Provider timed out",
                                                     is_synthetic=provider.is_synthetic))
        results.sort(key=lambda r: r.provider)
        return results


_registry: ProviderRegistry | None = None


def get_registry() -> ProviderRegistry:
    global _registry
    if _registry is None:
        _registry = ProviderRegistry()
    return _registry
