"""System endpoints: health, readiness, metadata and homepage data."""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, text
from sqlalchemy.orm import Session, selectinload

from app.core.cache import cache
from app.core.config import get_settings
from app.core.mailer import smtp_configured
from app.database.session import get_db
from app.models import Category, Product, RetailerOffer, SearchHistory
from app.models.user import utcnow
from app.providers.registry import get_registry
from app.services import nlp
from app.services.auth_service import google_configured
from app.services.catalog import (
    build_snapshot,
    ensure_analysis,
    get_price_history,
    product_to_card,
    rank_snapshots,
)

router = APIRouter(tags=["system"])
settings = get_settings()

POPULAR_QUERIES = [
    "Best wireless earbuds under ₹2,000",
    "Best headphones for gaming under ₹5,000",
    "Best 65W fast charger for Samsung",
    "Oversized black cotton T-shirt under ₹800",
    "Best sneakers under ₹3,000",
    "Best smartwatch with accurate fitness tracking",
    "Power bank for travelling",
    "Best jeans for men under ₹1,500",
    "Best budget noise-cancelling headphones",
    "Best laptop for coding under ₹60,000",
    "Cotton shirts for summer",
    "Waterproof Bluetooth speaker",
]


@router.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "app": settings.APP_NAME, "env": settings.APP_ENV, "data_mode": settings.DATA_MODE, "time": utcnow().isoformat()}


@router.get("/ready")
def ready(db: Session = Depends(get_db)) -> dict[str, Any]:
    checks: dict[str, Any] = {}
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = {"ok": True}
    except Exception as exc:  # noqa: BLE001
        checks["database"] = {"ok": False, "error": str(exc)[:200]}
    cache_stats = cache.stats()
    checks["cache"] = {"ok": True, "backend": cache_stats.get("backend")}
    statuses = [s.to_dict() for s in get_registry().statuses()]
    checks["providers"] = {
        "ok": any(s["configured"] for s in statuses),
        "configured": [s["name"] for s in statuses if s["configured"]],
        "not_configured": [s["name"] for s in statuses if not s["configured"]],
    }
    overall = "ready" if checks["database"]["ok"] else "not_ready"
    return {"status": overall, "checks": checks}


@router.get("/meta")
def meta(db: Session = Depends(get_db)) -> dict[str, Any]:
    categories = db.query(Category).filter(Category.is_active.is_(True)).order_by(Category.name).all()
    statuses = [s.to_dict() for s in get_registry().statuses()]
    return {
        "app": settings.APP_NAME,
        "data_mode": settings.DATA_MODE,
        "synthetic_notice": (
            "Demo Mode: products, prices and reviews are synthetic sample data." if settings.DATA_MODE == "demo"
            else ("Live Mode: only configured authorised providers are used." if settings.DATA_MODE == "live"
                  else "Hybrid Mode: live and demo data are labelled separately.")
        ),
        "providers": statuses,
        "categories": [
            {"id": c.id, "name": c.name, "slug": c.slug, "description": c.description, "icon": c.icon,
             "average_rating": c.average_rating, "scoring_criteria": c.scoring_criteria}
            for c in categories
        ],
        "popular_queries": POPULAR_QUERIES,
        "features": {
            "google_oauth": google_configured(),
            "ai_enabled": settings.ai_enabled,
            "smtp_configured": smtp_configured(),
            "currency": "INR",
            "max_compare": 5,
        },
    }


def _mode_query(db: Session):
    q = (
        db.query(Product)
        .options(
            selectinload(Product.brand), selectinload(Product.category), selectinload(Product.specifications),
            selectinload(Product.reviews), selectinload(Product.offers).selectinload(RetailerOffer.retailer),
        )
        .filter(Product.is_active.is_(True))
    )
    if settings.DATA_MODE == "demo":
        q = q.filter(Product.is_synthetic.is_(True))
    elif settings.DATA_MODE == "live":
        q = q.filter(Product.is_synthetic.is_(False))
    return q


@router.get("/home")
def home(db: Session = Depends(get_db)) -> dict[str, Any]:
    products = _mode_query(db).all()
    snapshots = []
    product_map: dict[int, Product] = {}
    for p in products:
        analysis = ensure_analysis(db, p)
        snapshots.append(build_snapshot(p, analysis))
        product_map[p.id] = p
    ranked: list[dict[str, Any]] = []
    if snapshots:
        ranked, version = rank_snapshots(db, snapshots, None, persist=False)
    else:
        version = None

    def cards(items: list[dict[str, Any]], limit: int = 6, with_deal: bool = False) -> list[dict[str, Any]]:
        out = []
        for item in items[:limit]:
            card = product_to_card(item, product_map.get(item["id"]))
            if with_deal:
                history = get_price_history(db, product_map[item["id"]], days=90)
                card["deal"] = history["deal"]
            out.append(card)
        return out

    trending = list(ranked)
    top_rated = sorted(ranked, key=lambda r: r["score"].get("adjusted_rating") or 0, reverse=True)
    best_value = sorted(ranked, key=lambda r: r["score"]["components"]["value_for_money"]["score"], reverse=True)
    under_1000 = [r for r in ranked if r.get("total_cost") is not None and r["total_cost"] <= 1000]

    def discount_of(r: dict[str, Any]) -> float:
        price, mrp = r.get("price"), r.get("mrp")
        return ((mrp - price) / mrp * 100) if mrp and price and mrp > price else 0

    deals_pool = [r for r in ranked if r.get("in_stock") and discount_of(r) >= 20]
    deals = sorted(deals_pool, key=discount_of, reverse=True)[:6]
    if not deals:
        deals = [r for r in ranked if r.get("in_stock")][:6]

    since = utcnow() - timedelta(days=14)
    trending_rows = (
        db.query(SearchHistory.query_text, func.count(SearchHistory.id).label("count"))
        .filter(SearchHistory.created_at >= since, SearchHistory.query_text != "")
        .group_by(SearchHistory.query_text).order_by(func.count(SearchHistory.id).desc()).limit(8).all()
    )

    cat_counts = (
        db.query(Product.category_id, func.count(Product.id))
        .filter(Product.is_active.is_(True))
        .group_by(Product.category_id).all()
    )
    cat_count_map = dict(cat_counts)
    categories = db.query(Category).filter(Category.is_active.is_(True)).order_by(Category.name).all()

    statuses = [s.to_dict() for s in get_registry().statuses()]
    return {
        "data_mode": settings.DATA_MODE,
        "synthetic_notice": meta(db)["synthetic_notice"],
        "ranking_version": version.version if version else None,
        "sections": {
            "trending": cards(trending, 8),
            "todays_deals": cards(deals, 6, with_deal=True),
            "under_1000": cards(under_1000, 6),
            "best_value": cards(best_value, 6),
            "top_rated": cards(top_rated, 6),
        },
        "categories": [
            {"id": c.id, "name": c.name, "slug": c.slug, "description": c.description, "icon": c.icon,
             "average_rating": c.average_rating, "product_count": int(cat_count_map.get(c.id, 0))}
            for c in categories
        ],
        "trending_searches": [{"query": q, "count": c} for q, c in trending_rows],
        "popular_queries": POPULAR_QUERIES,
        "providers": statuses,
        "total_products": len(products),
    }
