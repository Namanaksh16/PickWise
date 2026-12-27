"""Listing ingestion, duplicate merging and review queue integration tests."""
from app.models import Product, ProductMatch, ProductSource, RetailerOffer, Review
from app.services.ingest import ingest_listing


def _listing(source_id, title, retailer, price, brand="TestCo", model=None, attrs=None, **extra):
    return {
        "provider": "generic_feed", "source_id": source_id, "title": title, "brand": brand, "model_number": model,
        "category_slug": "speaker", "description": "Test listing", "image_url": "/images/speaker.svg",
        "attributes": attrs or {}, "features": ["bluetooth 5.3", "waterproof"], "tags": ["testco"], "use_cases": ["music"],
        "specs": {"Battery": "10 hours"}, "price": price, "mrp": price * 1.5, "currency": "INR", "retailer": retailer,
        "retailer_url": f"https://feed.example.test/{source_id}", "shipping_cost": 0, "in_stock": True,
        "rating": 4.3, "rating_count": 120, "reviews": [], "is_synthetic": False, **extra,
    }


def test_duplicate_retailer_listings_merge_into_one_product(db):
    a = _listing("t-1", "TestCo Nova Bluetooth Speaker 20W", "Store One", 1499, model="Nova 20W",
                 reviews=[{"external_id": "r1", "source": "Store One", "rating": 5,
                           "title": "Great", "text": "Sound quality is excellent and bass is strong."}])
    first, action1 = ingest_listing(db, a)
    assert action1 == "created"
    b = _listing("t-2", "TestCo Nova Bluetooth Speaker 20W (Black)", "Store Two", 1399, model="Nova 20W")
    second, action2 = ingest_listing(db, b)
    assert action2 == "merged"
    assert second.id == first.id, "same product from another retailer must attach to the canonical product"
    db.flush()
    db.refresh(first)
    offers = db.query(RetailerOffer).filter(RetailerOffer.product_id == first.id).all()
    assert len(offers) == 2
    assert {float(o.price) for o in offers} == {1499.0, 1399.0}
    assert first.lowest_price == 1399.0
    sources = db.query(ProductSource).filter(ProductSource.product_id == first.id).all()
    assert len(sources) == 2
    # re-ingesting the same source does not duplicate the offer
    ingest_listing(db, _listing("t-2", "TestCo Nova Bluetooth Speaker 20W (Black)", "Store Two", 1349, model="Nova 20W"))
    db.flush()
    offers = db.query(RetailerOffer).filter(RetailerOffer.product_id == first.id).all()
    assert len(offers) == 2
    assert min(float(o.price) for o in offers) == 1349.0


def test_different_variants_are_not_merged(db):
    a, _ = ingest_listing(db, _listing("v-1", "TestCo Aero Laptop 512GB SSD 16GB RAM", "Store One", 49999,
                                       brand="TestCoLaptop", attrs={"storage": "512gb"}) | {"category_slug": "laptop"})
    b, _ = ingest_listing(db, _listing("v-2", "TestCo Aero Laptop 1TB SSD 16GB RAM", "Store Two", 59999,
                                       brand="TestCoLaptop", attrs={"storage": "1tb"}) | {"category_slug": "laptop"})
    assert a.id != b.id
    assert a.slug != b.slug


def test_uncertain_match_goes_to_review_queue_then_admin_resolves(db, client):
    from tests.conftest import login_as

    a, _ = ingest_listing(db, _listing("q-1", "TestCo Beta Bluetooth Speaker 20W Black", "Store One", 1999,
                                       brand="TestCoQ", model=None))
    db.commit()
    b, _ = ingest_listing(db, _listing("q-2", "TestCo Beta Bluetooth Speaker 20W Blue", "Store Two", 1899,
                                       brand="TestCoQ", model=None))
    db.commit()
    assert a.id != b.id
    matches = db.query(ProductMatch).filter(ProductMatch.product_b_id == b.id, ProductMatch.status == "pending").all()
    assert matches, "uncertain matches must be queued for admin review"
    match = matches[0]
    assert 0.78 <= match.confidence < 0.95

    csrf = login_as(client, "admin@pickwise.local", "Admin@12345")
    headers = {"X-CSRF-Token": csrf}
    queue = client.get("/api/v1/admin/review-queue").json()
    assert any(item["id"] == match.id for item in queue["pending"])
    decide = client.patch(f"/api/v1/admin/review-queue/{match.id}", json={"decision": "reject"}, headers=headers)
    assert decide.status_code == 200
    assert decide.json()["status"] == "rejected"
    queue_after = client.get("/api/v1/admin/review-queue").json()
    assert all(item["id"] != match.id for item in queue_after["pending"])
    # both products still exist after rejection
    assert db.get(Product, a.id) and db.get(Product, b.id)


def test_merge_decision_moves_offers_and_removes_duplicate(db):
    a, _ = ingest_listing(db, {
        "provider": "generic_feed", "source_id": "m-1", "title": "TestCo Gamma Bluetooth Speaker 10W Black", "brand": "TestCoM",
        "category_slug": "speaker", "price": 999, "retailer": "Store One", "retailer_url": "https://feed.example.test/m1",
        "attributes": {}, "features": ["bluetooth"], "specs": {}, "reviews": [], "is_synthetic": False,
    })
    db.commit()
    b, _ = ingest_listing(db, {
        "provider": "generic_feed", "source_id": "m-2", "title": "TestCo Gamma Bluetooth Speaker 10W Red", "brand": "TestCoM",
        "category_slug": "speaker", "price": 899, "retailer": "Store Two", "retailer_url": "https://feed.example.test/m2",
        "attributes": {}, "features": ["bluetooth"], "specs": {}, "reviews": [], "is_synthetic": False,
    })
    db.commit()
    match = db.query(ProductMatch).filter(ProductMatch.product_b_id == b.id, ProductMatch.status == "pending").first()
    assert match is not None
    from app.api.v1.admin import decide_match
    from app.schemas import MatchDecisionIn

    class _Admin:
        id = 1

    decide_match(match.id, MatchDecisionIn(decision="merge"), db=db, admin=_Admin(), _csrf=None)  # type: ignore[arg-type]
    db.expire_all()
    assert db.get(Product, b.id) is None
    merged = db.get(Product, a.id)
    assert len(merged.offers) == 2


def test_syndicated_review_text_not_double_counted(db):
    listing = {
        "provider": "generic_feed", "source_id": "s-1", "title": "TestCo Sigma Speaker 15W", "brand": "TestCoS",
        "category_slug": "speaker", "price": 1299, "retailer": "Store One", "retailer_url": "https://feed.example.test/s1",
        "attributes": {}, "features": ["bluetooth"], "specs": {}, "is_synthetic": False,
        "reviews": [
            {"external_id": "s-r1", "source": "Store One", "rating": 5, "title": "Nice", "text": "Battery life is excellent and lasts all day."},
            {"external_id": "s-r2", "source": "Store One", "rating": 5, "title": "Nice", "text": "Battery life is excellent and lasts all day."},
        ],
    }
    product, _ = ingest_listing(db, listing)
    db.flush()
    assert len(product.reviews) == 1, "identical syndicated review text must be stored once"
