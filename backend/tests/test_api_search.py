"""API search tests: budget exclusion, provider failure isolation, live mode honesty, progressive jobs."""
from app.core.config import get_settings
from app.providers.demo import DemoProvider
from app.providers.generic_feed import GenericFeedProvider
from app.providers.registry import get_registry

settings = get_settings()


def test_health_and_ready(client):
    assert client.get("/api/v1/health").json()["status"] == "ok"
    ready = client.get("/api/v1/ready").json()
    assert ready["status"] == "ready"
    assert ready["checks"]["database"]["ok"] is True


def test_demo_seed_has_at_least_50_products(client):
    data = client.get("/api/v1/home").json()
    assert data["total_products"] >= 50
    assert data["data_mode"] == "demo"
    assert "synthetic" in data["synthetic_notice"].lower()
    assert data["categories"] and all(c["product_count"] > 0 for c in data["categories"])
    assert data["sections"]["trending"], "trending section should be populated in demo mode"


def test_search_earbuds_under_2000_excludes_over_budget(client):
    resp = client.get("/api/v1/search", params={"q": "Best wireless earbuds under ₹2,000"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["parsed"]["category"] == "earbuds"
    assert data["parsed"]["maximum_price"] == 2000
    assert data["total"] > 0
    for card in data["results"]:
        assert card["total_cost"] <= 2000, f"{card['name']} costs {card['total_cost']}"
        assert card["category"] == "earbuds"
        assert card["pickwise_score"] is not None
        assert card["recommendation_reason"]
        assert card["advantages"] is not None
        assert card["is_synthetic"] is True
    assert data["results"] == sorted(data["results"], key=lambda c: c["pickwise_score"], reverse=True)
    assert data["summary"] and "Demo" in data["synthetic_notice"] or data["data_mode"] == "demo"


def test_strict_budget_excludes_expensive_products(client):
    resp = client.get("/api/v1/search", params={"q": "headphones", "max_price": 1000})
    data = resp.json()
    assert data["total"] >= 1
    assert all(card["total_cost"] <= 1000 for card in data["results"])
    assert all("Zebronics" in card["brand"] or card["price"] <= 1000 for card in data["results"])


def test_sources_reported_with_statuses(client):
    data = client.get("/api/v1/search", params={"q": "earbuds"}).json()
    names = {s["name"]: s for s in data["sources"]}
    assert names["demo_catalog"]["status"] == "ok"
    assert names["amazon_paapi"]["status"] == "not_configured"
    assert names["generic_feed"]["status"] == "not_configured"
    assert names["amazon_paapi"]["configured"] is False


def test_failed_provider_does_not_break_search(client, monkeypatch):
    class FailingProvider(GenericFeedProvider):
        name = "failing_feed"
        label = "Failing test provider"

        def is_configured(self) -> bool:
            return True

        def search_products(self, query, parsed=None, limit=20):
            raise RuntimeError("simulated provider outage")

    registry = get_registry()
    monkeypatch.setattr(settings, "DATA_MODE", "hybrid")
    monkeypatch.setitem(registry._providers, "failing_feed", FailingProvider())
    data = client.get("/api/v1/search", params={"q": "earbuds under 2000"}).json()
    assert data["total"] > 0, "search must continue with working providers"
    sources = {s["name"]: s for s in data["sources"]}
    assert sources["failing_feed"]["status"] == "error"
    assert "outage" in (sources["failing_feed"]["message"] or "").lower() or sources["failing_feed"]["last_error"]
    # demo results still present in hybrid mode and labelled
    assert all(c["is_synthetic"] for c in data["results"])


def test_live_mode_never_returns_synthetic_data(client, monkeypatch):
    monkeypatch.setattr(settings, "DATA_MODE", "live")
    # ensure the feed is not configured for this part
    monkeypatch.setattr(settings, "PRODUCT_FEED_URL", None)
    data = client.get("/api/v1/search", params={"q": "earbuds under 2000"}).json()
    assert data["data_mode"] == "live"
    assert data["total"] == 0
    assert data["results"] == []
    assert all(not c["is_synthetic"] for c in data["results"])
    assert "No live data providers are configured" in data["summary"]
    # home page must not show synthetic sections in live mode
    home = client.get("/api/v1/home").json()
    assert home["data_mode"] == "live"
    assert home["sections"]["trending"] == [] or all(not c["is_synthetic"] for c in home["sections"]["trending"])


def test_live_mode_ingests_configured_feed_and_does_not_mix_demo(client, monkeypatch):
    feed_payload = {
        "products": [
            {
                "id": "feed-live-speaker-1", "title": "TestFeed Live Speaker X1", "brand": "TestFeedAudio",
                "category_slug": "speaker", "model_number": "TFX1", "price": 1899, "mrp": 2999, "currency": "INR",
                "retailer": "TestFeed Store", "url": "https://feed.example.test/p/1",
                "description": "Live feed test product", "features": ["bluetooth 5.3", "waterproof IPX7", "12 hour battery"],
                "specs": {"Battery": "12 hours", "Water resistance": "IPX7"}, "attributes": {"waterproof": "true"},
                "use_cases": ["travelling"], "in_stock": True, "rating": 4.4, "rating_count": 200,
                "reviews": [{"external_id": "fr1", "source": "TestFeed Store", "rating": 5,
                             "title": "Good", "text": "Sound quality is excellent and bass is strong.", "verified_purchase": True}],
            }
        ]
    }
    monkeypatch.setattr(settings, "DATA_MODE", "live")
    monkeypatch.setattr(settings, "PRODUCT_FEED_URL", "https://feed.example.test/products.json")
    monkeypatch.setattr(GenericFeedProvider, "_fetch", lambda self: feed_payload)
    data = client.get("/api/v1/search", params={"q": "waterproof speaker under 2000"}).json()
    assert data["total"] >= 1
    names = [c["name"] for c in data["results"]]
    assert "TestFeed Live Speaker X1" in names
    assert all(c["is_synthetic"] is False for c in data["results"]), "live mode must not mix demo data"
    assert all(c["data_mode"] == "live" for c in data["results"])
    sources = {s["name"]: s for s in data["sources"]}
    assert sources["generic_feed"]["status"] == "ok"
    assert sources["generic_feed"]["results_count"] == 1


def test_natural_search_job_reports_real_stages(client):
    resp = client.post("/api/v1/search/natural", json={"query": "Best 65W fast charger for Samsung", "page_size": 6})
    assert resp.status_code == 200
    job_id = resp.json()["job_id"]
    import time

    status = None
    for _ in range(60):
        status = client.get(f"/api/v1/search/status/{job_id}").json()
        if status["status"] in ("done", "failed"):
            break
        time.sleep(0.1)
    assert status and status["status"] == "done", status
    stages = status["progress"]["stages"]
    assert [s["key"] for s in stages] == ["understanding", "searching", "comparing", "analyzing", "ranking", "preparing"]
    assert all(s["status"] == "done" for s in stages)
    result = status["result"]
    assert result["total"] >= 1
    assert all(c["category"] == "charger" for c in result["results"])
    assert result["parsed"]["maximum_price"] is None
    # "for Samsung" describes the device to charge, so it must not filter out other charger brands
    feature_text = " ".join(" ".join(c["features"]) for c in result["results"]).lower()
    assert "65w" in feature_text or "67w" in feature_text


def test_suggestions_and_trending(client):
    client.get("/api/v1/search", params={"q": "earbuds under 2000"})
    sug = client.get("/api/v1/search/suggestions", params={"q": "ear"}).json()
    assert sug["suggestions"]
    trending = client.get("/api/v1/search/trending").json()
    assert trending["window_days"] == 14
    assert "trending" in trending
    assert any(t["query"].lower().startswith("earbuds") for t in trending["trending"])


def test_product_details_sections(client):
    results = client.get("/api/v1/search", params={"q": "earbuds under 2000"}).json()["results"]
    pid = results[0]["id"]
    detail = client.get(f"/api/v1/products/{pid}").json()
    for key in ("price_history", "deal", "review_analysis", "score_explanation", "specifications", "faqs",
                "sources_references", "similar_products", "better_alternatives", "offers", "gallery", "expert_review_summary"):
        assert key in detail, key
    assert detail["price_history"]["note"].startswith("Price tracking started on")
    assert detail["faqs"] and detail["sources_references"]
    for endpoint in ("offers", "reviews", "analysis", "price-history", "alternatives", "score"):
        r = client.get(f"/api/v1/products/{pid}/{endpoint}")
        assert r.status_code == 200, endpoint
    assert client.get("/api/v1/products/999999").status_code == 404
