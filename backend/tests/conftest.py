"""Pytest fixtures. Uses a temporary SQLite database and seeded synthetic demo data."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TEST_DB = Path(tempfile.gettempdir()) / "pickwise_test_suite.db"
if TEST_DB.exists():
    TEST_DB.unlink()

os.environ["APP_ENV"] = "test"
os.environ["DATA_MODE"] = "demo"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["DEMO_SEED_ON_START"] = "false"
os.environ["AI_PROVIDER"] = "none"
os.environ["REDIS_URL"] = ""
os.environ["FRONTEND_URL"] = "http://localhost:3000"
os.environ["BACKEND_URL"] = "http://localhost:8000"
os.environ["SESSION_SECRET"] = "test-session-secret-do-not-use-in-production"
os.environ["GOOGLE_CLIENT_ID"] = ""
os.environ["GOOGLE_CLIENT_SECRET"] = ""
os.environ["PRODUCT_FEED_URL"] = ""
os.environ["CACHE_TTL_SECONDS"] = "60"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.database.seed import seed_users, run_seed  # noqa: E402
from app.database.session import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Product  # noqa: E402

settings = get_settings()


@pytest.fixture(scope="session", autouse=True)
def seeded_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        run_seed(db)
    finally:
        db.close()
    yield
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    if TEST_DB.exists():
        try:
            TEST_DB.unlink()
        except PermissionError:
            pass


@pytest.fixture()
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def register_and_login(client: TestClient, email: str = "shopper@example.com", password: str = "StrongPass1") -> dict:
    resp = client.post("/api/v1/auth/register", json={"email": email, "password": password, "full_name": "Test Shopper"})
    if resp.status_code == 409:
        resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    csrf = resp.headers.get("X-CSRF-Token") or client.cookies.get("pw_csrf")
    return {"user": resp.json()["user"], "csrf": csrf, "cookies": dict(client.cookies)}


def login_as(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.headers.get("X-CSRF-Token") or client.cookies.get("pw_csrf") or ""


@pytest.fixture()
def demo_user_client(client):
    csrf = login_as(client, "demo@pickwise.local", "Demo@12345")
    return client, csrf


@pytest.fixture()
def admin_client(client):
    csrf = login_as(client, "admin@pickwise.local", "Admin@12345")
    return client, csrf


@pytest.fixture()
def demo_products(db):
    return db.query(Product).filter(Product.is_synthetic.is_(True)).all()
