"""Wishlist, comparison and price alert tests."""
import uuid

from app.models import Notification, PriceAlert, Product, RetailerOffer
from app.services.alerts_service import evaluate_alerts
from tests.conftest import login_as


def _new_user(client):
    email = f"u-{uuid.uuid4().hex[:8]}@example.com"
    resp = client.post("/api/v1/auth/register", json={"email": email, "password": "StrongPass1"})
    assert resp.status_code == 200, resp.text
    return resp.headers.get("X-CSRF-Token") or client.cookies.get("pw_csrf")


def test_wishlist_add_list_remove(client):
    csrf = _new_user(client)
    headers = {"X-CSRF-Token": csrf}
    product = client.get("/api/v1/search", params={"q": "earbuds"}).json()["results"][0]
    pid = product["id"]
    empty = client.get("/api/v1/wishlist").json()
    assert empty["total"] == 0
    added = client.post("/api/v1/wishlist", json={"product_id": pid}, headers=headers)
    assert added.status_code == 201, added.text
    dup = client.post("/api/v1/wishlist", json={"product_id": pid}, headers=headers)
    assert dup.status_code == 409
    listed = client.get("/api/v1/wishlist").json()
    assert listed["total"] == 1 and listed["items"][0]["id"] == pid
    assert listed["items"][0]["pickwise_score"] is not None
    removed = client.delete(f"/api/v1/wishlist/{pid}", headers=headers)
    assert removed.status_code == 200
    assert client.get("/api/v1/wishlist").json()["total"] == 0
    assert client.delete(f"/api/v1/wishlist/{pid}", headers=headers).status_code == 404
    missing = client.post("/api/v1/wishlist", json={"product_id": 999999}, headers=headers)
    assert missing.status_code == 404


def test_compare_three_products(client):
    results = client.get("/api/v1/search", params={"q": "earbuds under 2000"}).json()["results"]
    ids = [c["id"] for c in results[:3]]
    assert len(ids) == 3
    resp = client.post("/api/v1/compare", json={"product_ids": ids, "query": "earbuds for calling under 2000"})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert len(data["products"]) == 3
    assert [p["id"] for p in data["products"]] == ids
    row_keys = {r["key"] for r in data["rows"]}
    for key in ("price", "rating", "pickwise_score", "value", "reliability", "warranty", "stores", "advantages", "disadvantage"):
        assert key in row_keys, key
    score_row = next(r for r in data["rows"] if r["key"] == "pickwise_score")
    assert score_row["best_index"] is not None
    assert score_row["values"][score_row["best_index"]] == max(score_row["values"])
    rec = data["recommendation"]
    for key in ("best_overall", "best_budget", "best_premium", "best_for_requirements"):
        assert rec.get(key) and rec[key]["reason"], key
    assert data["summary"]
    assert data["differences_only_rows"], "there should be rows that differ between products"
    # removing a product (not sending it) works
    resp2 = client.post("/api/v1/compare", json={"product_ids": ids[:2]}).json()
    assert len(resp2["products"]) == 2


def test_compare_limit_and_save_share(client):
    results = client.get("/api/v1/search", params={"q": "earbuds"}).json()["results"]
    csrf = _new_user(client)
    headers = {"X-CSRF-Token": csrf}
    ids = [c["id"] for c in results[:3]]
    saved = client.post("/api/v1/compare", json={"product_ids": ids, "save": True, "title": "My earbuds shortlist"}, headers=headers)
    assert saved.status_code == 200, saved.text
    token = saved.json()["saved"]["share_token"]
    shared = client.get(f"/api/v1/compare/{token}")
    assert shared.status_code == 200
    assert len(shared.json()["products"]) == 3
    assert shared.json()["saved"]["title"] == "My earbuds shortlist"
    mine = client.get("/api/v1/account/comparisons").json()
    assert any(c["share_token"] == token for c in mine["comparisons"])


def test_price_drop_triggers_notification(client, db):
    csrf = login_as(client, "demo@pickwise.local", "Demo@12345")
    headers = {"X-CSRF-Token": csrf}
    demo_user_id = client.get("/api/v1/auth/me").json()["user"]["id"]
    results = client.get("/api/v1/search", params={"q": "tshirts"}).json()["results"]
    target_product = results[0]
    pid = target_product["id"]
    current = target_product["total_cost"]
    # An alert above the current price is met immediately -> notification created on creation
    created = client.post("/api/v1/alerts", json={"product_id": pid, "target_price": current + 100}, headers=headers)
    assert created.status_code == 201, created.text
    alert_id = created.json()["alert"]["id"]
    assert created.json()["alert"]["met"] is True
    assert created.json()["checked_now"]["triggered"], "alert should trigger because price is below target"
    notes = client.get("/api/v1/account/notifications").json()["notifications"]
    assert any(n["type"] == "price_drop" and n["data"]["product_id"] == pid for n in notes)

    # Create/update an alert for another product with a target below the current price
    other = client.get("/api/v1/search", params={"q": "jeans"}).json()["results"][0]
    oid = other["id"]
    current_other = other["total_cost"]
    resp = client.post("/api/v1/alerts", json={"product_id": oid, "target_price": round(current_other - 200)}, headers=headers)
    assert resp.status_code == 201, resp.text
    other_alert_id = resp.json()["alert"]["id"]
    assert resp.json()["alert"]["met"] is False

    # Simulate a price drop on the cheapest offer of that product
    product = db.get(Product, oid)
    offer = sorted(product.offers, key=lambda o: float(o.price) + float(o.shipping_cost or 0))[0]
    old_price, old_shipping = float(offer.price), float(offer.shipping_cost or 0)
    offer.price = round(current_other - 250 - old_shipping, 2)
    db.commit()
    try:
        result = evaluate_alerts(db)
        triggered_ids = {t["product_id"] for t in result["triggered"]}
        assert oid in triggered_ids
        db.expire_all()
        notes = db.query(Notification).filter(Notification.user_id == demo_user_id, Notification.type == "price_drop").all()
        assert any((n.data or {}).get("product_id") == oid for n in notes)
    finally:
        offer = db.get(RetailerOffer, offer.id)
        offer.price = old_price
        offer.shipping_cost = old_shipping
        db.query(PriceAlert).filter(PriceAlert.user_id == demo_user_id, PriceAlert.product_id.in_([pid, oid])).delete(synchronize_session=False)
        db.query(Notification).filter(Notification.user_id == demo_user_id, Notification.type == "price_drop").delete(synchronize_session=False)
        db.commit()

    # cleanup alert by API too
    client.delete(f"/api/v1/alerts/{alert_id}", headers=headers)
    client.delete(f"/api/v1/alerts/{other_alert_id}", headers=headers)
