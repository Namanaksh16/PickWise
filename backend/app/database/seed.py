"""Development seed data: demo catalogue, analysis, demo users and sample preferences."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.ai.review_analysis import analyze_reviews
from app.core.logging import get_logger
from app.core.security import hash_password
from app.models import (
    Brand,
    Category,
    Comparison,
    ComparisonItem,
    PriceAlert,
    PriceHistory,
    Product,
    ProductImage,
    ProductSpecification,
    Retailer,
    RetailerOffer,
    Review,
    ReviewAnalysis,
    User,
    UserPreference,
    UserProfile,
    Wishlist,
    WishlistItem,
)
from app.models.user import utcnow
from app.providers.demo import demo_catalog
from app.services.catalog import get_active_ranking_version
from app.services.ingest import recompute_product_aggregates, review_hash

logger = get_logger("pickwise.seed")

DEMO_ADMIN = {"email": "admin@pickwise.local", "password": "Admin@12345", "name": "PickWise Admin"}
DEMO_USER = {"email": "demo@pickwise.local", "password": "Demo@12345", "name": "Demo Shopper"}


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def seed_users(db: Session) -> dict[str, User]:
    created: dict[str, User] = {}
    for spec, role, verified in ((DEMO_ADMIN, "admin", True), (DEMO_USER, "user", True)):
        user = db.query(User).filter(User.email == spec["email"]).first()
        if not user:
            user = User(
                email=spec["email"], password_hash=hash_password(spec["password"]), role=role,
                email_verified=verified, is_active=True,
            )
            db.add(user)
            db.flush()
            db.add(UserProfile(user_id=user.id, full_name=spec["name"]))
            db.add(UserPreference(
                user_id=user.id, preferred_brands=[], preferred_retailers=[], sizes={},
                budget_max=5000, currency="INR", country="IN", notify_email_alerts=True, notify_price_drops=True,
            ))
        created[role] = user
    db.flush()
    return created


def seed_demo_data(db: Session, force: bool = False) -> dict[str, Any]:
    """Insert the synthetic demo catalogue. Idempotent unless force=True."""
    existing = db.query(Product).filter(Product.is_synthetic.is_(True)).count()
    if existing > 0 and not force:
        return {"skipped": True, "products": existing}

    if force:
        # Re-seed: remove previous synthetic demo catalogue only.
        demo_products = db.query(Product).filter(Product.is_synthetic.is_(True)).all()
        for p in demo_products:
            db.delete(p)
        db.flush()

    categories_data, products_data = demo_catalog()
    cat_map: dict[str, Category] = {}
    for c in categories_data:
        cat = db.query(Category).filter(Category.slug == c["slug"]).first()
        if not cat:
            cat = Category(slug=c["slug"], name=c["name"])
            db.add(cat)
        cat.name = c["name"]
        cat.description = c["description"]
        cat.icon = c["icon"]
        cat.search_keywords = c["search_keywords"]
        cat.scoring_criteria = c["scoring_criteria"]
        cat.average_rating = c["average_rating"]
        cat.is_active = True
        db.flush()
        cat_map[c["slug"]] = cat

    retailer_map: dict[str, Retailer] = {}
    for r in db.query(Retailer).all():
        retailer_map[r.slug] = r

    brand_map: dict[str, Brand] = {}
    seeded = 0
    for pdata in products_data:
        bp = pdata["blueprint"]
        brand_slug = "".join(ch if ch.isalnum() else "-" for ch in pdata["brand"].lower()).strip("-")
        brand = brand_map.get(brand_slug) or db.query(Brand).filter(Brand.slug == brand_slug).first()
        if not brand:
            brand = Brand(name=pdata["brand"], slug=brand_slug, is_synthetic=True)
            db.add(brand)
            db.flush()
        brand_map[brand_slug] = brand

        attrs = dict(pdata["attributes"])
        if pdata.get("expert_score") is not None:
            attrs["expert_score"] = pdata["expert_score"]
            attrs["expert_source"] = "PickWise demo expert digest (synthetic)"
        product = Product(
            slug=pdata["slug"], name=pdata["name"], brand_id=brand.id, category_id=cat_map[pdata["category_slug"]].id,
            model_number=pdata.get("model_number"), gtin=pdata.get("gtin"), description=pdata["description"],
            image_url=pdata["image_url"], attributes=attrs, features=pdata["features"], tags=pdata["tags"],
            use_cases=pdata["use_cases"], variant_key="base", is_synthetic=True, data_mode="synthetic",
            average_rating=pdata["rating"], total_rating_count=pdata["rating_count"], last_refreshed_at=utcnow(),
        )
        db.add(product)
        db.flush()
        db.add(ProductImage(product_id=product.id, url=pdata["image_url"], alt=pdata["name"], position=0, is_primary=True))
        for pos, (name, value) in enumerate(pdata["specs"].items()):
            db.add(ProductSpecification(product_id=product.id, name=name, value=str(value), position=pos, group_name="Specifications"))

        offer_by_external: dict[str, RetailerOffer] = {}
        for o in pdata["offers"]:
            rslug = o["retailer_slug"]
            retailer = retailer_map.get(rslug)
            if not retailer:
                retailer = Retailer(name=o["retailer"], slug=rslug, is_synthetic=True, website_url=None)
                db.add(retailer)
                db.flush()
                retailer_map[rslug] = retailer
            offer = RetailerOffer(
                product_id=product.id, retailer_id=retailer.id, external_id=o["external_id"], title=o["title"],
                url=o["url"], price=o["price"], mrp=o["mrp"], currency=o["currency"], shipping_cost=o["shipping_cost"],
                delivery_estimate=o["delivery_estimate"], seller_name=o["seller_name"], in_stock=o["in_stock"],
                warranty=o["warranty"], return_policy=o["return_policy"], available_offers=o["available_offers"],
                rating=o["rating"], rating_count=o["rating_count"], last_checked_at=utcnow(), is_synthetic=True,
            )
            db.add(offer)
            db.flush()
            offer_by_external[o["external_id"]] = offer

        for h in pdata["price_history"]:
            offer = offer_by_external.get(h["external_id"])
            if not offer:
                continue
            db.add(PriceHistory(
                product_id=product.id, offer_id=offer.id, retailer_id=offer.retailer_id, price=h["price"],
                mrp=h["mrp"], in_stock=h["in_stock"], is_synthetic=True, recorded_at=_parse_dt(h["recorded_at"]) or utcnow(),
            ))

        for rev in pdata["reviews"]:
            h = review_hash(rev["text"])
            source = rev["source"]
            # make external ids unique per product while keeping dedupe protection
            external_id = f"{pdata['slug'][:80]}-{rev['external_id'][-12:]}-{len(h)}"
            exists = db.query(Review).filter(Review.source == source, Review.external_id == external_id).first()
            if exists:
                continue
            db.add(Review(
                product_id=product.id, retailer_id=offer.retailer_id if offer_by_external else None, source=source,
                external_id=external_id[:160], author_label=rev["author_label"], rating=rev["rating"], title=rev["title"],
                text=rev["text"], verified_purchase=rev["verified_purchase"], review_date=_parse_dt(rev["review_date"]),
                language=rev["language"], is_synthetic=True, dedupe_hash=h,
            ))
        db.flush()
        db.refresh(product)

        analysis_result = analyze_reviews(
            [{"rating": r["rating"], "title": r["title"], "text": r["text"], "review_date": r["review_date"],
              "verified_purchase": r["verified_purchase"], "source": r["source"]} for r in pdata["reviews"]],
            total_rating_count=pdata["rating_count"], rating_average=pdata["rating"],
            sources=sorted({r["source"] for r in pdata["reviews"]}), category_slug=pdata["category_slug"],
        )
        db.add(ReviewAnalysis(
            product_id=product.id, version=1, summary_text=analysis_result["summary_text"],
            positive_ratio=analysis_result["positive_ratio"], pros=analysis_result["pros"], cons=analysis_result["cons"],
            neutral_feedback=analysis_result["neutral_feedback"], complaints=analysis_result["complaints"],
            aspects=analysis_result["aspects"], durability_feedback=analysis_result["durability_feedback"],
            long_term_feedback=analysis_result["long_term_feedback"], who_should_buy=analysis_result["who_should_buy"],
            who_should_avoid=analysis_result["who_should_avoid"], reviews_analyzed=analysis_result["reviews_analyzed"],
            total_rating_count=analysis_result["total_rating_count"], rating_average=analysis_result["rating_average"],
            sources=analysis_result["sources"], trust_level=analysis_result["trust_level"],
            trust_indicators=analysis_result["trust_indicators"], evidence_confidence=analysis_result["evidence_confidence"],
            coverage_notes=analysis_result["coverage_notes"], analyzer="rule-based", is_synthetic=True,
            analysis_timestamp=utcnow(),
        ))
        recompute_product_aggregates(product)
        seeded += 1

    get_active_ranking_version(db)
    db.flush()
    logger.info("Seeded %s demo products", seeded)
    return {"skipped": False, "products": seeded}


def seed_demo_engagement(db: Session, demo_user: User | None) -> None:
    """Sample wishlist, comparison and price alert for the demo shopper account."""
    if not demo_user:
        return
    wishlist = db.query(Wishlist).filter(Wishlist.user_id == demo_user.id).first()
    if wishlist:
        return
    wishlist = Wishlist(user_id=demo_user.id, name="My Wishlist")
    db.add(wishlist)
    db.flush()
    picks = db.query(Product).filter(Product.is_synthetic.is_(True), Product.slug.like("demo-earbuds%")).limit(2).all()
    for p in picks:
        db.add(WishlistItem(wishlist_id=wishlist.id, product_id=p.id))
    if picks:
        db.add(PriceAlert(
            user_id=demo_user.id, product_id=picks[0].id,
            target_price=round(float(picks[0].lowest_price or 1000) * 0.85, 0), currency="INR", is_active=True,
        ))
    compare_picks = db.query(Product).filter(Product.is_synthetic.is_(True), Product.slug.like("demo-earbuds%")).limit(3).all()
    if len(compare_picks) >= 2:
        comp = Comparison(user_id=demo_user.id, share_token="demo-earbuds-compare", title="Earbuds comparison (demo)")
        db.add(comp)
        db.flush()
        for i, p in enumerate(compare_picks):
            db.add(ComparisonItem(comparison_id=comp.id, product_id=p.id, position=i))
    db.commit()


def run_seed(db: Session, force: bool = False) -> dict[str, Any]:
    users = seed_users(db)
    result = seed_demo_data(db, force=force)
    seed_demo_engagement(db, users.get("user"))
    db.commit()
    result["users"] = {"admin": DEMO_ADMIN["email"], "demo": DEMO_USER["email"]}
    return result
