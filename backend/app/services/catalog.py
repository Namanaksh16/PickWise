"""Catalog services: snapshots, review analysis persistence, scoring, serialization."""
from __future__ import annotations

import hashlib
import statistics
from datetime import datetime
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.ai.review_analysis import analyze_reviews
from app.core.cache import cache
from app.models import (
    Brand,
    Category,
    PriceHistory,
    Product,
    ProductScore,
    RankingVersion,
    Retailer,
    RetailerOffer,
    Review,
    ReviewAnalysis,
)
from app.models.user import utcnow
from app.ranking.config import DEFAULT_PARAMS, DEFAULT_WEIGHTS
from app.ranking.engine import rank_products, score_product
from app.services import nlp

ASPECT_LABELS = {
    "sound": "Sound Quality", "bass": "Bass", "microphone": "Microphone", "battery": "Battery Life",
    "connectivity": "Connectivity", "latency": "Latency / Gaming", "noise_cancellation": "Noise Cancellation",
    "comfort": "Comfort", "durability": "Durability", "build": "Build Quality", "charging": "Charging",
    "compatibility": "Compatibility", "heating": "Heating", "fabric": "Fabric Quality", "stitching": "Stitching",
    "fit_accuracy": "Fit Accuracy", "colour_accuracy": "Colour Accuracy", "shrinkage": "Shrinkage",
    "waterproof": "Water Resistance", "design": "Design", "value": "Value for Money",
}


# ---------------------------------------------------------------------------
# Ranking configuration
# ---------------------------------------------------------------------------

def get_active_ranking_version(db: Session) -> RankingVersion:
    version = db.query(RankingVersion).filter(RankingVersion.is_active.is_(True)).order_by(RankingVersion.id.desc()).first()
    if version:
        return version
    version = RankingVersion(
        version=DEFAULT_PARAMS["version"], description="Initial PickWise Score configuration",
        weights=dict(DEFAULT_WEIGHTS), params=dict(DEFAULT_PARAMS), is_active=True,
    )
    db.add(version)
    db.flush()
    return version


def get_known_brands(db: Session) -> list[str]:
    return [b.name for b in db.query(Brand).all()]


def get_category_map(db: Session) -> dict[str, list[str]]:
    return {c.slug: list(c.search_keywords or []) for c in db.query(Category).all()}


# ---------------------------------------------------------------------------
# Snapshots
# ---------------------------------------------------------------------------

def cheapest_offer(product: Product, in_stock_only: bool = True) -> RetailerOffer | None:
    offers = [o for o in product.offers if (o.in_stock or not in_stock_only)]
    if not offers:
        offers = list(product.offers)
    if not offers:
        return None

    def total(o: RetailerOffer) -> float:
        return float(o.price) + float(o.shipping_cost or 0)

    return min(offers, key=total)


def product_all_in_price(product: Product) -> float | None:
    offer = cheapest_offer(product)
    if not offer:
        return None
    return round(float(offer.price) + float(offer.shipping_cost or 0), 2)


def specs_dict(product: Product) -> dict[str, str]:
    return {s.name: s.value for s in sorted(product.specifications, key=lambda s: (s.position, s.id))}


def product_search_text(product: Product) -> str:
    specs = specs_dict(product)
    parts = [product.name, product.brand.name if product.brand else "", product.description or "",
             " ".join(product.features or []), " ".join(product.tags or []), " ".join(product.use_cases or []),
             " ".join(f"{k} {v}" for k, v in (product.attributes or {}).items()),
             " ".join(f"{k} {v}" for k, v in specs.items())]
    return " ".join(parts)


def analysis_to_dict(row: ReviewAnalysis | None) -> dict[str, Any] | None:
    if not row:
        return None
    return {
        "summary_text": row.summary_text,
        "positive_ratio": row.positive_ratio,
        "pros": row.pros, "cons": row.cons, "complaints": row.complaints, "neutral_feedback": row.neutral_feedback,
        "aspects": row.aspects, "durability_feedback": row.durability_feedback, "long_term_feedback": row.long_term_feedback,
        "who_should_buy": row.who_should_buy, "who_should_avoid": row.who_should_avoid,
        "reviews_analyzed": row.reviews_analyzed, "total_rating_count": row.total_rating_count,
        "rating_average": row.rating_average, "sources": row.sources, "trust_level": row.trust_level,
        "trust_indicators": row.trust_indicators, "evidence_confidence": row.evidence_confidence,
        "coverage_notes": row.coverage_notes, "analyzer": row.analyzer,
        "analysis_timestamp": row.analysis_timestamp.isoformat() if row.analysis_timestamp else None,
        "version": row.version,
    }


def empty_analysis(total_rating_count: int = 0, rating_average: float | None = None) -> dict[str, Any]:
    return {
        "summary_text": "No review text is available for this product. Ratings are shown from retailer data only.",
        "positive_ratio": None, "pros": [], "cons": [], "complaints": [], "neutral_feedback": [], "aspects": {},
        "durability_feedback": None, "long_term_feedback": None, "who_should_buy": [], "who_should_avoid": [],
        "reviews_analyzed": 0, "total_rating_count": total_rating_count, "rating_average": rating_average,
        "sources": [], "trust_level": "insufficient_data",
        "trust_indicators": [{"code": "insufficient_data", "label": "Insufficient review text", "affected": True,
                              "detail": "No review texts are available from permitted sources."}],
        "evidence_confidence": 0.0, "coverage_notes": ["No review texts are available for analysis."],
        "analyzer": "rule-based", "analysis_timestamp": None, "version": 0,
    }


def ensure_analysis(db: Session, product: Product, force: bool = False) -> dict[str, Any]:
    """Return the latest stored review analysis, recomputing when review data changed."""
    reviews = product.reviews if "reviews" in product.__dict__ else product.reviews
    latest = (
        db.query(ReviewAnalysis).filter(ReviewAnalysis.product_id == product.id)
        .order_by(ReviewAnalysis.version.desc()).first()
    )
    if latest and not force and latest.reviews_analyzed == len(reviews):
        return analysis_to_dict(latest)  # type: ignore[return-value]
    if not reviews and not latest:
        return empty_analysis(product.total_rating_count, product.average_rating)
    if not reviews and latest:
        return analysis_to_dict(latest)  # type: ignore[return-value]

    review_dicts = [
        {"rating": r.rating, "title": r.title, "text": r.text, "review_date": r.review_date,
         "verified_purchase": r.verified_purchase, "source": r.source}
        for r in reviews
    ]
    result = analyze_reviews(
        review_dicts,
        total_rating_count=product.total_rating_count,
        rating_average=product.average_rating,
        sources=sorted({r.source for r in reviews}),
        category_slug=product.category.slug if product.category else None,
    )
    row = ReviewAnalysis(
        product_id=product.id,
        version=(latest.version + 1) if latest else 1,
        summary_text=result["summary_text"],
        positive_ratio=result["positive_ratio"],
        pros=result["pros"], cons=result["cons"], neutral_feedback=result["neutral_feedback"],
        complaints=result["complaints"], aspects=result["aspects"],
        durability_feedback=result["durability_feedback"], long_term_feedback=result["long_term_feedback"],
        who_should_buy=result["who_should_buy"], who_should_avoid=result["who_should_avoid"],
        reviews_analyzed=result["reviews_analyzed"], total_rating_count=result["total_rating_count"],
        rating_average=result["rating_average"], sources=result["sources"], trust_level=result["trust_level"],
        trust_indicators=result["trust_indicators"], evidence_confidence=result["evidence_confidence"],
        coverage_notes=result["coverage_notes"], analyzer=result["analyzer"], is_synthetic=product.is_synthetic,
    )
    row.analysis_timestamp = utcnow()
    db.add(row)
    db.flush()
    data = analysis_to_dict(row)
    data["quality_complaint_ratio"] = result.get("quality_complaint_ratio")
    return data  # type: ignore[return-value]


def build_snapshot(product: Product, analysis: dict[str, Any] | None) -> dict[str, Any]:
    offer = cheapest_offer(product)
    price = float(offer.price) if offer else None
    total_cost = round(float(offer.price) + float(offer.shipping_cost or 0), 2) if offer else None
    mrp = float(offer.mrp) if offer and offer.mrp else None
    return {
        "id": product.id,
        "slug": product.slug,
        "name": product.name,
        "brand": product.brand.name if product.brand else None,
        "category_slug": product.category.slug if product.category else None,
        "category_name": product.category.name if product.category else None,
        "description": product.description,
        "image_url": product.image_url,
        "model_number": product.model_number,
        "price": price,
        "total_cost": total_cost,
        "mrp": mrp,
        "shipping_cost": float(offer.shipping_cost or 0) if offer else 0.0,
        "currency": offer.currency if offer else "INR",
        "rating": product.average_rating,
        "rating_count": product.total_rating_count,
        "features": list(product.features or []),
        "tags": list(product.tags or []),
        "use_cases": list(product.use_cases or []),
        "attributes": dict(product.attributes or {}),
        "specs": specs_dict(product),
        "expert_score": product_attributes_expert(product),
        "expert_source": (product.attributes or {}).get("expert_source"),
        "analysis": analysis,
        "is_synthetic": product.is_synthetic,
        "data_mode": product.data_mode,
        "in_stock": bool(offer and offer.in_stock),
        "last_checked_at": offer.last_checked_at.isoformat() if offer else None,
    }


def product_attributes_expert(product: Product) -> float | None:
    attrs = product.attributes or {}
    value = attrs.get("expert_score")
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Scoring helpers
# ---------------------------------------------------------------------------

def persist_score(db: Session, product_id: int, score: dict[str, Any], version: RankingVersion, is_synthetic: bool, parsed: dict[str, Any] | None) -> None:
    payload = {"id": product_id, "score": score.get("total_score"), "parsed": parsed}
    input_hash = hashlib.sha256(str(sorted(payload.items())).encode()).hexdigest()[:64]
    row = ProductScore(
        product_id=product_id, ranking_version_id=version.id, total_score=score["total_score"],
        components=score["components"], evidence_confidence=score["evidence_confidence"],
        explanation=score["explanation"], input_hash=input_hash, is_synthetic=is_synthetic,
    )
    db.add(row)


def rank_snapshots(
    db: Session,
    snapshots: list[dict[str, Any]],
    parsed: dict[str, Any] | None,
    category_average: float | None = None,
    category_criteria: list[str] | None = None,
    persist: bool = True,
) -> tuple[list[dict[str, Any]], RankingVersion]:
    version = get_active_ranking_version(db)
    weights = {**DEFAULT_WEIGHTS, **(version.weights or {})}
    params = {**DEFAULT_PARAMS, **(version.params or {})}
    prices = [s["total_cost"] for s in snapshots if s.get("total_cost") is not None]
    median_price = statistics.median(prices) if prices else None
    ratings = [s["rating"] for s in snapshots if s.get("rating") is not None]
    avg_rating = category_average or (statistics.mean(ratings) if ratings else 4.2)
    query_text = " ".join(
        [parsed.get("category") or ""] + (parsed.get("features") or []) + (parsed.get("keywords") or [])
        + ([parsed.get("use_case")] if parsed and parsed.get("use_case") else [])
    ) if parsed else ""
    results: list[dict[str, Any]] = []
    for snap in snapshots:
        snap["semantic_score"] = nlp.semantic_similarity(query_text, product_search_text_from_snapshot(snap)) if query_text else 0.0
        results.append(snap)
    context_base = {
        "category_average_rating": avg_rating,
        "category_median_price": median_price,
        "category_criteria": category_criteria or [],
    }
    ranked: list[dict[str, Any]] = []
    for snap in results:
        ctx = {**context_base, "semantic_score": snap.get("semantic_score", 0.0)}
        scored = score_product(snap, parsed, ctx, weights=weights, params=params)
        # badges, suggestion filled by rank_products wrapper; do single pass here
        ranked.append({**snap, "score": scored})
    from app.ranking.engine import build_suggestion, assign_badges, hash_score_input
    for item in ranked:
        reason, advantages, disadvantage = build_suggestion(item, item["score"], parsed)
        item["recommendation_reason"] = reason
        item["advantages"] = advantages
        item["disadvantage"] = disadvantage
        item["score"]["explanation"]["recommendation_reason"] = reason
    assign_badges(ranked, parsed, params)
    ranked.sort(key=lambda r: (r["score"]["total_score"], -(r.get("rating_count") or 0)), reverse=True)
    if persist:
        for item in ranked:
            persist_score(db, item["id"], item["score"], version, bool(item.get("is_synthetic")), parsed)
    return ranked, version


def product_search_text_from_snapshot(snap: dict[str, Any]) -> str:
    return " ".join([
        snap.get("name") or "", snap.get("brand") or "", snap.get("description") or "",
        " ".join(snap.get("features") or []), " ".join(snap.get("tags") or []), " ".join(snap.get("use_cases") or []),
        " ".join(f"{k} {v}" for k, v in (snap.get("attributes") or {}).items()),
        " ".join(f"{k} {v}" for k, v in (snap.get("specs") or {}).items()),
    ])


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------

def offer_to_dict(offer: RetailerOffer) -> dict[str, Any]:
    price = float(offer.price)
    mrp = float(offer.mrp) if offer.mrp else None
    shipping = float(offer.shipping_cost or 0)
    return {
        "id": offer.id,
        "retailer": offer.retailer.name if offer.retailer else "Unknown",
        "retailer_slug": offer.retailer.slug if offer.retailer else None,
        "title": offer.title,
        "url": offer.url,
        "price": round(price, 2),
        "mrp": round(mrp, 2) if mrp else None,
        "discount_pct": round((mrp - price) / mrp * 100) if mrp and mrp > price else None,
        "currency": offer.currency,
        "shipping_cost": round(shipping, 2),
        "total_cost": round(price + shipping, 2),
        "delivery_estimate": offer.delivery_estimate,
        "seller_name": offer.seller_name,
        "in_stock": offer.in_stock,
        "stock_note": offer.stock_note,
        "warranty": offer.warranty,
        "return_policy": offer.return_policy,
        "offers": offer.available_offers or [],
        "rating": offer.rating,
        "rating_count": offer.rating_count,
        "last_checked_at": offer.last_checked_at.isoformat() if offer.last_checked_at else None,
        "is_synthetic": offer.is_synthetic,
        "is_sponsored": offer.is_sponsored,
    }


def product_to_card(item: dict[str, Any], product: Product | None = None, include_offers: bool = True) -> dict[str, Any]:
    """Convert a ranked snapshot into an API-safe card."""
    offer = cheapest_offer(product) if product else None
    offers = sorted([offer_to_dict(o) for o in (product.offers if product else [])], key=lambda o: (not o["in_stock"], o["total_cost"]))
    price = item.get("price")
    mrp = item.get("mrp")
    discount = round((mrp - price) / mrp * 100) if mrp and price and mrp > price else None
    analysis = item.get("analysis") or {}
    score = item.get("score") or {}
    return {
        "id": item["id"],
        "slug": item["slug"],
        "name": item["name"],
        "brand": item.get("brand"),
        "category": item.get("category_slug"),
        "category_name": item.get("category_name"),
        "model_number": item.get("model_number"),
        "image_url": item.get("image_url"),
        "description": item.get("description"),
        "pickwise_score": score.get("total_score"),
        "score_breakdown": score.get("components"),
        "evidence_confidence": score.get("evidence_confidence"),
        "adjusted_rating": score.get("adjusted_rating"),
        "rating": item.get("rating"),
        "rating_count": item.get("rating_count"),
        "price": price,
        "mrp": mrp,
        "discount_pct": discount,
        "total_cost": item.get("total_cost"),
        "shipping_cost": item.get("shipping_cost"),
        "currency": item.get("currency", "INR"),
        "lowest_price": round(min((o["price"] for o in offers if o["in_stock"]), default=price or 0.0), 2) if any(o["in_stock"] for o in offers) else price,
        "in_stock": item.get("in_stock", True),
        "features": (item.get("features") or [])[:6],
        "key_specs": list((item.get("specs") or {}).items())[:4],
        "attributes": item.get("attributes") or {},
        "use_cases": item.get("use_cases") or [],
        "retailers": [
            {"name": o["retailer"], "price": o["price"], "total_cost": o["total_cost"], "in_stock": o["in_stock"], "url": o["url"], "shipping_cost": o["shipping_cost"]}
            for o in offers
        ],
        "offers": offers if include_offers else [],
        "badges": item.get("badges", []),
        "recommendation_reason": item.get("recommendation_reason"),
        "advantages": item.get("advantages", []),
        "disadvantage": item.get("disadvantage"),
        "matched_requirements": score.get("matched_requirements", []),
        "missed_requirements": score.get("missed_requirements", []),
        "review_confidence": analysis.get("trust_level", "insufficient_data"),
        "reviews_analyzed": analysis.get("reviews_analyzed", 0),
        "is_synthetic": bool(item.get("is_synthetic")),
        "data_mode": item.get("data_mode", "synthetic" if item.get("is_synthetic") else "live"),
        "last_checked_at": item.get("last_checked_at"),
    }


# ---------------------------------------------------------------------------
# Price history and deal indicator
# ---------------------------------------------------------------------------

def deal_indicator(prices: list[tuple[datetime, float]], current_price: float | None) -> dict[str, Any]:
    """Calculate deal quality from real stored price snapshots only."""
    if not prices:
        return {"code": "insufficient_history", "label": "Insufficient price history",
                "detail": "No price snapshots have been recorded yet.", "tracking_started": None,
                "average": None, "lowest": None, "highest": None, "vs_average_pct": None}
    prices_sorted = sorted(prices, key=lambda p: p[0])
    first_date = prices_sorted[0][0]
    span_days = (prices_sorted[-1][0] - first_date).days
    now = utcnow()
    recent = [p for p in prices_sorted if (now - p[0]).days <= 90] or prices_sorted
    values = [float(p[1]) for p in recent]
    if len(values) < 5 or (span_days < 7 and len(values) < 5) or current_price is None:
        return {
            "code": "insufficient_history", "label": "Insufficient price history",
            "detail": f"Price tracking started on {first_date.strftime('%d %b %Y')}. More snapshots are needed for a deal rating.",
            "tracking_started": first_date.isoformat(), "average": None, "lowest": None, "highest": None,
            "vs_average_pct": None, "snapshot_count": len(prices_sorted),
        }
    avg = statistics.mean(values)
    low = min(values)
    high = max(values)
    ratio = current_price / avg if avg else 1.0
    vs_avg = round((current_price - avg) / avg * 100, 1) if avg else None
    if current_price <= low * 1.02 or ratio <= 0.88:
        code, label = "excellent_deal", "Excellent deal"
    elif ratio <= 0.95:
        code, label = "good_deal", "Good deal"
    elif ratio <= 1.05:
        code, label = "average_price", "Average price"
    else:
        code, label = "above_usual", "Above usual price"
    return {
        "code": code, "label": label,
        "detail": f"Current price Rs {current_price:,.0f} is {abs(vs_avg):.1f}% {'below' if vs_avg and vs_avg < 0 else 'above'} the 90-day average of Rs {avg:,.0f} (lowest Rs {low:,.0f}).",
        "tracking_started": first_date.isoformat(), "average": round(avg, 2), "lowest": round(low, 2),
        "highest": round(high, 2), "vs_average_pct": vs_avg, "snapshot_count": len(prices_sorted), "span_days": span_days,
    }


def get_price_history(db: Session, product: Product, days: int = 90) -> dict[str, Any]:
    since = utcnow() - __import_delta(days)
    rows = (
        db.query(PriceHistory).filter(PriceHistory.product_id == product.id, PriceHistory.recorded_at >= since)
        .order_by(PriceHistory.recorded_at.asc()).all()
    )
    all_rows = db.query(PriceHistory).filter(PriceHistory.product_id == product.id).order_by(PriceHistory.recorded_at.asc()).all()
    tracking_started = all_rows[0].recorded_at if all_rows else None
    by_retailer: dict[str, list[dict[str, Any]]] = {}
    retailer_names = {o.id: (o.retailer.name if o.retailer else "Unknown") for o in product.offers}
    for row in rows:
        name = retailer_names.get(row.offer_id, "Unknown")
        by_retailer.setdefault(name, []).append({"date": row.recorded_at.isoformat(), "price": float(row.price), "in_stock": row.in_stock})
    # cheapest price series
    per_day: dict[str, list[float]] = {}
    for row in rows:
        key = row.recorded_at.strftime("%Y-%m-%d")
        per_day.setdefault(key, []).append(float(row.price))
    cheapest_series = [{"date": day, "price": min(vals)} for day, vals in sorted(per_day.items())]
    current_price = product_all_in_price(product)
    current_offer_price = float(cheapest_offer(product).price) if cheapest_offer(product) else None
    series_pairs = [(r.recorded_at, float(r.price)) for r in all_rows]
    deal = deal_indicator(series_pairs, current_offer_price)
    return {
        "product_id": product.id,
        "days": days,
        "tracking_started": tracking_started.isoformat() if tracking_started else None,
        "note": f"Price tracking started on {tracking_started.strftime('%d %b %Y')}." if tracking_started else "Price tracking has not started for this product.",
        "series": cheapest_series,
        "by_retailer": by_retailer,
        "deal": deal,
        "current_lowest": float(current_offer_price) if current_offer_price is not None else None,
        "current_total": current_price,
        "currency": "INR",
        "is_synthetic": product.is_synthetic,
    }


def __import_delta(days: int):
    from datetime import timedelta

    return timedelta(days=days)


def record_price_snapshot(db: Session, offer: RetailerOffer, product_id: int) -> None:
    """Store a price snapshot when tracking starts or the price changed."""
    last = (
        db.query(PriceHistory).filter(PriceHistory.offer_id == offer.id).order_by(PriceHistory.recorded_at.desc()).first()
    )
    now = utcnow()
    if last and float(last.price) == float(offer.price) and (now - last.recorded_at).total_seconds() < 3600:
        return
    db.add(PriceHistory(
        product_id=product_id, offer_id=offer.id, retailer_id=offer.retailer_id, price=float(offer.price),
        mrp=float(offer.mrp) if offer.mrp else None, in_stock=offer.in_stock, is_synthetic=offer.is_synthetic,
        recorded_at=now,
    ))


def product_card_quick(db: Session, product: Product, parsed: dict[str, Any] | None = None) -> dict[str, Any]:
    """Score a single product (no peer set) and serialise it as a card."""
    from app.ranking.engine import build_suggestion, score_product

    analysis = ensure_analysis(db, product)
    snap = build_snapshot(product, analysis)
    version = get_active_ranking_version(db)
    weights = {**DEFAULT_WEIGHTS, **(version.weights or {})}
    params = {**DEFAULT_PARAMS, **(version.params or {})}
    context = {
        "category_average_rating": product.category.average_rating if product.category else 4.2,
        "category_median_price": snap["price"],
        "category_criteria": (product.category.scoring_criteria if product.category else []) or [],
    }
    scored = score_product(snap, parsed, context, weights=weights, params=params)
    reason, advantages, disadvantage = build_suggestion(snap, scored, parsed)
    snap["score"] = scored
    snap["recommendation_reason"] = reason
    snap["advantages"] = advantages
    snap["disadvantage"] = disadvantage
    snap["badges"] = []
    return product_to_card(snap, product)
