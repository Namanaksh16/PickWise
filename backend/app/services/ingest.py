"""Listing ingestion: normalise provider results, merge duplicates, store offers.

Uses the matching engine to group listings into canonical products and to send
uncertain matches to the admin review queue.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models import (
    Brand,
    Category,
    Product,
    ProductImage,
    ProductMatch,
    ProductSource,
    ProductSpecification,
    Retailer,
    RetailerOffer,
    Review,
)
from app.models.user import utcnow
from app.services.catalog import record_price_snapshot
from app.services.matching import evaluate_match, make_slug, normalize_title

logger = get_logger("pickwise.ingest")


def _get_or_create_brand(db: Session, name: str | None, synthetic: bool) -> Brand:
    name = (name or "Unknown").strip() or "Unknown"
    slug = make_slug(name)
    brand = db.query(Brand).filter(Brand.slug == slug).first()
    if brand:
        return brand
    brand = Brand(name=name, slug=slug, is_synthetic=synthetic)
    db.add(brand)
    db.flush()
    return brand


def _get_or_create_category(db: Session, slug: str, name: str | None) -> Category:
    slug = make_slug(slug or "other") or "other"
    category = db.query(Category).filter(Category.slug == slug).first()
    if category:
        return category
    category = Category(
        name=name or slug.replace("-", " ").title(), slug=slug, description=f"Products in {slug}",
        search_keywords=[slug.replace("-", " ")], scoring_criteria=[], average_rating=4.2,
    )
    db.add(category)
    db.flush()
    return category


def _get_or_create_retailer(db: Session, name: str, synthetic: bool) -> Retailer:
    slug = make_slug(name)
    retailer = db.query(Retailer).filter(Retailer.slug == slug).first()
    if retailer:
        return retailer
    retailer = Retailer(name=name, slug=slug, is_synthetic=synthetic, website_url=None)
    db.add(retailer)
    db.flush()
    return retailer


def review_hash(text: str) -> str:
    normalized = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", "", (text or "").lower())).strip()
    return hashlib.sha256(normalized.encode()).hexdigest()


def recompute_product_aggregates(product: Product) -> None:
    offers = list(product.offers)
    rating_sum = 0.0
    rating_weight = 0
    total_count = 0
    lowest = None
    for o in offers:
        price_total = float(o.price) + float(o.shipping_cost or 0)
        if o.in_stock and (lowest is None or price_total < lowest):
            lowest = price_total
        if o.rating and o.rating_count:
            rating_sum += float(o.rating) * int(o.rating_count)
            rating_weight += int(o.rating_count)
        total_count += int(o.rating_count or 0)
    if lowest is None and offers:
        lowest = min(float(o.price) + float(o.shipping_cost or 0) for o in offers)
    product.lowest_price = round(lowest, 2) if lowest is not None else None
    product.total_rating_count = total_count
    if rating_weight:
        product.average_rating = round(rating_sum / rating_weight, 2)
    elif product.reviews:
        product.average_rating = round(sum(float(r.rating) for r in product.reviews) / len(product.reviews), 2)


def _attach_offer(db: Session, product: Product, listing: dict[str, Any], retailer: Retailer) -> RetailerOffer:
    external_id = str(listing.get("source_id") or listing.get("external_id") or "")
    offer = (
        db.query(RetailerOffer)
        .filter(RetailerOffer.retailer_id == retailer.id, RetailerOffer.external_id == external_id)
        .first()
    )
    now = utcnow()
    if offer:
        offer.price = float(listing["price"]) if listing.get("price") is not None else offer.price
        offer.mrp = float(listing["mrp"]) if listing.get("mrp") is not None else offer.mrp
        offer.in_stock = bool(listing.get("in_stock", True))
        offer.url = listing.get("retailer_url") or offer.url
        offer.last_checked_at = now
        record_price_snapshot(db, offer, product.id)
        return offer
    offer = RetailerOffer(
        product_id=product.id,
        retailer_id=retailer.id,
        external_id=external_id or f"{retailer.slug}-{product.id}",
        title=listing.get("title") or product.name,
        url=listing.get("retailer_url") or "#",
        price=float(listing.get("price") or 0),
        mrp=float(listing["mrp"]) if listing.get("mrp") is not None else None,
        currency=listing.get("currency") or "INR",
        shipping_cost=float(listing.get("shipping_cost") or 0),
        delivery_estimate=listing.get("delivery_estimate"),
        seller_name=listing.get("seller_name") or retailer.name,
        in_stock=bool(listing.get("in_stock", True)),
        warranty=listing.get("warranty"),
        return_policy=listing.get("return_policy"),
        available_offers=listing.get("offers") or [],
        rating=listing.get("rating"),
        rating_count=listing.get("rating_count"),
        last_checked_at=now,
        is_synthetic=bool(listing.get("is_synthetic", False)),
    )
    db.add(offer)
    db.flush()
    db.refresh(product)
    record_price_snapshot(db, offer, product.id)
    return offer


def _attach_reviews(db: Session, product: Product, listing: dict[str, Any], retailer: Retailer) -> None:
    existing_hashes = {r.dedupe_hash for r in product.reviews}
    for idx, rev in enumerate(listing.get("reviews") or []):
        text = str(rev.get("text") or "").strip()
        if not text:
            continue
        h = review_hash(text)
        external_id = str(rev.get("external_id") or rev.get("id") or h[:24])
        source = str(rev.get("source") or retailer.name)
        exists = db.query(Review).filter(Review.source == source, Review.external_id == external_id).first()
        if exists:
            continue
        # Avoid double counting syndicated review text already stored for this product
        if h in existing_hashes:
            continue
        review_date = None
        if rev.get("review_date"):
            try:
                review_date = datetime.fromisoformat(str(rev["review_date"]).replace("Z", ""))
            except ValueError:
                review_date = None
        db.add(Review(
            product_id=product.id, retailer_id=retailer.id, source=source, external_id=external_id,
            author_label=rev.get("author_label") or rev.get("author"), rating=float(rev.get("rating") or 0),
            title=rev.get("title"), text=text, verified_purchase=rev.get("verified_purchase"),
            review_date=review_date, language=rev.get("language", "en"),
            is_synthetic=bool(rev.get("is_synthetic", listing.get("is_synthetic", False))), dedupe_hash=h,
        ))
        existing_hashes.add(h)
    db.flush()


def ingest_listing(db: Session, listing: dict[str, Any]) -> tuple[Product, str]:
    """Ingest one normalised provider listing. Returns (product, action)."""
    synthetic = bool(listing.get("is_synthetic", False))
    provider = listing.get("provider") or "unknown"
    source_id = str(listing.get("source_id") or "")
    if not source_id:
        raise ValueError("listing has no source_id")

    existing_source = db.query(ProductSource).filter(ProductSource.provider == provider, ProductSource.source_id == source_id).first()
    if existing_source:
        product = db.get(Product, existing_source.product_id)
        retailer = _get_or_create_retailer(db, listing.get("retailer") or provider, synthetic)
        if listing.get("price") is not None:
            _attach_offer(db, product, listing, retailer)  # type: ignore[arg-type]
            recompute_product_aggregates(product)  # type: ignore[arg-type]
        return product, "existing"  # type: ignore[return-value]

    brand = _get_or_create_brand(db, listing.get("brand"), synthetic)
    category = _get_or_create_category(db, listing.get("category_slug") or "other", None)
    retailer = _get_or_create_retailer(db, listing.get("retailer") or provider, synthetic)
    title = listing.get("title") or "Untitled product"
    attrs = dict(listing.get("attributes") or {})
    if listing.get("model_number"):
        attrs.setdefault("model_number", listing["model_number"])

    best: tuple[float, Product, Any] | None = None
    candidates = (
        db.query(Product)
        .filter(Product.category_id == category.id, Product.is_synthetic.is_(synthetic), Product.is_active.is_(True))
        .all()
    )
    for cand in candidates:
        decision = evaluate_match(
            brand_a=cand.brand.name if cand.brand else None, title_a=cand.name, attrs_a=dict(cand.attributes or {}),
            gtin_a=cand.gtin, model_a=cand.model_number,
            brand_b=brand.name, title_b=title, attrs_b=attrs, gtin_b=listing.get("gtin"),
            model_b=listing.get("model_number"),
        )
        if decision.decision == "merge":
            if best is None or decision.score > best[0]:
                best = (decision.score, cand, decision)

    review_match = None
    if best is None:
        for cand in candidates:
            decision = evaluate_match(
                brand_a=cand.brand.name if cand.brand else None, title_a=cand.name, attrs_a=dict(cand.attributes or {}),
                gtin_a=cand.gtin, model_a=cand.model_number,
                brand_b=brand.name, title_b=title, attrs_b=attrs, gtin_b=listing.get("gtin"),
                model_b=listing.get("model_number"),
            )
            if decision.decision == "review":
                if review_match is None or decision.score > review_match[0]:
                    review_match = (decision.score, cand, decision)

    provider_url = listing.get("retailer_url")

    if best is not None:
        product = best[1]
        action = "merged"
        # enrich missing canonical data from the new listing
        product.features = list(dict.fromkeys(list(product.features or []) + list(listing.get("features") or [])))
        product.tags = list(dict.fromkeys(list(product.tags or []) + list(listing.get("tags") or [])))
        product.use_cases = list(dict.fromkeys(list(product.use_cases or []) + list(listing.get("use_cases") or [])))
        if not product.description and listing.get("description"):
            product.description = listing["description"]
        if not product.image_url and listing.get("image_url"):
            product.image_url = listing["image_url"]
        product.last_refreshed_at = utcnow()
        _attach_specs(db, product, listing.get("specs") or {})
    else:
        action = "created"
        product = Product(
            slug=_unique_slug(db, make_slug(f"{brand.name}-{title}")),
            name=title, brand_id=brand.id, category_id=category.id,
            model_number=listing.get("model_number"), gtin=listing.get("gtin"),
            description=listing.get("description"), image_url=listing.get("image_url"),
            attributes=attrs, features=list(listing.get("features") or []), tags=list(listing.get("tags") or []),
            use_cases=list(listing.get("use_cases") or []), variant_key="base",
            is_synthetic=synthetic, data_mode="synthetic" if synthetic else "live",
            last_refreshed_at=utcnow(),
        )
        db.add(product)
        db.flush()
        db.refresh(product)
        if listing.get("image_url"):
            db.add(ProductImage(product_id=product.id, url=listing["image_url"], alt=title, position=0, is_primary=True))
        _attach_specs(db, product, listing.get("specs") or {})
        if review_match is not None:
            db.add(ProductMatch(
                product_a_id=review_match[1].id, product_b_id=product.id, listing_provider=provider,
                listing_external_id=source_id, confidence=review_match[0], status="pending",
                reason=f"{review_match[2].reason} (confidence {review_match[0]:.2f}): '{title}' vs '{review_match[1].name}'",
            ))

    # audit source row (raw data retained for debugging where permitted)
    raw = json.dumps(listing, default=str)
    raw_data = json.loads(raw)
    if len(raw) > 60000:
        raw_data = {"truncated": True, "title": title, "keys": sorted(listing.keys())}
    db.add(ProductSource(
        product_id=product.id, provider=provider, source_id=source_id, source_url=provider_url,
        raw_title=title, raw_data=raw_data, is_synthetic=synthetic, fetched_at=utcnow(),
    ))
    _attach_offer(db, product, listing, retailer)
    _attach_reviews(db, product, listing, retailer)
    db.flush()
    db.refresh(product)
    recompute_product_aggregates(product)
    db.flush()
    return product, action


def _unique_slug(db: Session, base: str) -> str:
    slug = base[:190] or "product"
    candidate = slug
    n = 2
    while db.query(Product).filter(Product.slug == candidate).first():
        candidate = f"{slug}-{n}"
        n += 1
    return candidate


def _attach_specs(db: Session, product: Product, specs: dict[str, Any]) -> None:
    existing = {s.name for s in product.specifications}
    pos = len(existing)
    for name, value in specs.items():
        if name in existing or value in (None, ""):
            continue
        db.add(ProductSpecification(product_id=product.id, name=str(name)[:160], value=str(value)[:500], position=pos))
        pos += 1
    db.flush()
