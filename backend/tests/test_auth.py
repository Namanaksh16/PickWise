"""Authentication, session, CSRF and admin authorization tests."""
import uuid

from tests.conftest import login_as


def _email():
    return f"user-{uuid.uuid4().hex[:10]}@example.com"


def test_register_login_me_logout(client):
    email = _email()
    reg = client.post("/api/v1/auth/register", json={"email": email, "password": "StrongPass1", "full_name": "New Shopper"})
    assert reg.status_code == 200, reg.text
    body = reg.json()
    assert body["user"]["email"] == email
    assert body["dev_verification_url"], "dev verification link expected when SMTP is not configured"
    me = client.get("/api/v1/auth/me").json()
    assert me["authenticated"] is True and me["user"]["email"] == email
    csrf = reg.headers.get("X-CSRF-Token") or client.cookies.get("pw_csrf")
    logout = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert logout.status_code == 200
    assert client.get("/api/v1/auth/me").json()["authenticated"] is False
    # login again
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPass1"})
    assert login.status_code == 200
    bad = client.post("/api/v1/auth/login", json={"email": email, "password": "WrongPass1"})
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "invalid_credentials"


def test_weak_password_rejected(client):
    resp = client.post("/api/v1/auth/register", json={"email": _email(), "password": "short"})
    assert resp.status_code == 422 or (resp.status_code == 400)
    email = _email()
    resp = client.post("/api/v1/auth/register", json={"email": email, "password": "alllowercase1"})
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "weak_password"


def test_email_verification_flow(client):
    email = _email()
    reg = client.post("/api/v1/auth/register", json={"email": email, "password": "StrongPass1"})
    assert reg.json()["user"]["email_verified"] is False
    token = reg.json()["dev_verification_url"].split("token=")[1]
    verify = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert verify.status_code == 200
    assert client.get("/api/v1/auth/me").json()["user"]["email_verified"] is True
    # token is single use
    again = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert again.status_code == 400


def test_password_reset_flow(client):
    email = _email()
    client.post("/api/v1/auth/register", json={"email": email, "password": "StrongPass1"})
    forgot = client.post("/api/v1/auth/forgot-password", json={"email": email}).json()
    assert "dev_reset_url" in forgot and forgot["dev_reset_url"]
    token = forgot["dev_reset_url"].split("token=")[1]
    reset = client.post("/api/v1/auth/reset-password", json={"token": token, "password": "NewStrongPass2"})
    assert reset.status_code == 200, reset.text
    assert client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPass1"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": email, "password": "NewStrongPass2"}).status_code == 200
    # unknown email returns the same message (no account enumeration)
    unknown = client.post("/api/v1/auth/forgot-password", json={"email": "nobody-here@example.com"}).json()
    assert unknown["dev_reset_url"] is None and "If an account exists" in unknown["message"]


def test_csrf_protection_for_cookie_sessions(client):
    login_as(client, "demo@pickwise.local", "Demo@12345")
    no_token = client.post("/api/v1/wishlist", json={"product_id": 1})
    assert no_token.status_code == 403
    assert no_token.json()["error"]["code"] == "csrf_invalid"
    token = client.cookies.get("pw_csrf")
    ok = client.post("/api/v1/wishlist", json={"product_id": 1}, headers={"X-CSRF-Token": token})
    assert ok.status_code in (201, 409)  # 409 if demo user already has it in the seeded wishlist


def test_guest_cannot_access_wishlist_or_alerts(client):
    assert client.get("/api/v1/wishlist").status_code == 401
    assert client.get("/api/v1/alerts").status_code == 401
    assert client.get("/api/v1/account/summary").status_code == 401


def test_regular_user_cannot_access_admin(client):
    login_as(client, "demo@pickwise.local", "Demo@12345")
    for path in ("/api/v1/admin/stats", "/api/v1/admin/providers", "/api/v1/admin/jobs", "/api/v1/admin/products",
                 "/api/v1/admin/users", "/api/v1/admin/logs", "/api/v1/admin/review-queue", "/api/v1/admin/ranking-config"):
        resp = client.get(path)
        assert resp.status_code == 403, path
        assert resp.json()["error"]["code"] == "forbidden"
    csrf = client.cookies.get("pw_csrf")
    patch = client.patch("/api/v1/admin/ranking-config", json={"weights": {"adjusted_rating": 0.9}}, headers={"X-CSRF-Token": csrf})
    assert patch.status_code == 403


def test_unauthenticated_admin_returns_401(client):
    assert client.get("/api/v1/admin/stats").status_code == 401


def test_google_oauth_not_configured_reports_503(client):
    resp = client.get("/api/v1/auth/google", follow_redirects=False)
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "not_configured"


def test_guests_can_search_and_compare(client):
    search = client.get("/api/v1/search", params={"q": "best sneakers under 3000"})
    assert search.status_code == 200
    ids = [c["id"] for c in search.json()["results"][:3]]
    assert len(ids) >= 2
    comp = client.post("/api/v1/compare", json={"product_ids": ids[:2]})
    # anonymous request with no session cookie passes CSRF; with guest cookie only also passes
    assert comp.status_code == 200, comp.text
    assert len(comp.json()["products"]) == 2
