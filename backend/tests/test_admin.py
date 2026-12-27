"""Admin dashboard, ranking configuration and audit log tests."""
from tests.conftest import login_as


def test_admin_stats_and_sections(client):
    csrf = login_as(client, "admin@pickwise.local", "Admin@12345")
    headers = {"X-CSRF-Token": csrf}
    stats = client.get("/api/v1/admin/stats").json()
    assert stats["users"]["total"] >= 2
    assert stats["users"]["admins"] >= 1
    assert stats["catalog"]["products"] >= 50
    assert stats["catalog"]["products_synthetic"] >= 50
    assert "statuses" in stats["providers"]
    assert "estimated_api_cost" in stats["providers"]
    assert stats["data_mode"] in ("demo", "live", "hybrid")
    providers = client.get("/api/v1/admin/providers").json()
    names = {p["name"] for p in providers["providers"]}
    assert {"demo_catalog", "generic_feed", "amazon_paapi", "flipkart_affiliate", "web_search"} <= names
    assert any(p["status"] == "not_configured" for p in providers["providers"])
    jobs = client.get("/api/v1/admin/jobs").json()
    assert "jobs" in jobs and "worker" in jobs
    products = client.get("/api/v1/admin/products", params={"page": 1}).json()
    assert products["total"] >= 50 and products["products"]
    users = client.get("/api/v1/admin/users").json()
    assert users["total"] >= 2
    logs = client.get("/api/v1/admin/logs").json()
    assert "audit_logs" in logs
    cache = client.get("/api/v1/admin/cache").json()
    assert cache["cache"]["backend"] in ("memory", "redis")
    cats = client.get("/api/v1/admin/categories").json()
    assert len(cats["categories"]) >= 10
    affiliate = client.get("/api/v1/admin/affiliate-config").json()
    assert affiliate["ranking_influence"] == "none"


def test_admin_ranking_config_update_versions_and_audits(client):
    csrf = login_as(client, "admin@pickwise.local", "Admin@12345")
    headers = {"X-CSRF-Token": csrf}
    before = client.get("/api/v1/admin/ranking-config").json()["active"]
    original_weights = dict(before["weights"])
    original_params = dict(before["params"])
    # invalid weight key rejected
    bad = client.patch("/api/v1/admin/ranking-config", json={"weights": {"secret_commission": 0.5}}, headers=headers)
    assert bad.status_code == 422
    try:
        updated = client.patch(
            "/api/v1/admin/ranking-config",
            json={"weights": {"value_for_money": 0.30}, "params": {"min_confidence_m": 40}, "description": "Test tuning"},
            headers=headers,
        )
        assert updated.status_code == 200, updated.text
        body = updated.json()
        assert body["version"] != before["version"]
        assert body["params"]["min_confidence_m"] == 40
        total = sum(body["weights"][k] for k in original_weights)
        assert abs(total - 1.0) < 0.01
        cfg = client.get("/api/v1/admin/ranking-config").json()
        assert cfg["active"]["version"] == body["version"]
        assert any(v["version"] == before["version"] and v["is_active"] is False for v in cfg["versions"])
        logs = client.get("/api/v1/admin/logs").json()["audit_logs"]
        assert any(l["action"] == "update_ranking_config" for l in logs)
    finally:
        restore = client.patch(
            "/api/v1/admin/ranking-config",
            json={"weights": original_weights, "params": {"min_confidence_m": original_params.get("min_confidence_m", 25)},
                  "description": "Restore defaults after test"},
            headers=headers,
        )
        assert restore.status_code == 200


def test_admin_can_run_jobs_and_update_product(client):
    csrf = login_as(client, "admin@pickwise.local", "Admin@12345")
    headers = {"X-CSRF-Token": csrf}
    job = client.post("/api/v1/admin/jobs/run", json={"job_type": "price_alerts"}, headers=headers)
    assert job.status_code == 200
    assert job.json()["job"]["status"] == "done"
    product = client.get("/api/v1/admin/products").json()["products"][0]
    patched = client.patch(f"/api/v1/admin/products/{product['id']}", json={"is_active": True}, headers=headers)
    assert patched.status_code == 200
    # self lock protection
    admin_id = client.get("/api/v1/auth/me").json()["user"]["id"]
    self_demote = client.patch(f"/api/v1/admin/users/{admin_id}", json={"role": "user"}, headers=headers)
    assert self_demote.status_code == 400
    logs = client.get("/api/v1/admin/logs").json()["audit_logs"]
    assert any(l["action"] == "run_job" for l in logs)
