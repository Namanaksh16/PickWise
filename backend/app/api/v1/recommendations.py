"""Recommendation endpoints."""
from __future__ import annotations

from collections import Counter
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, selectinload

from app.core.deps import get_optional_user, get_session_id
from app.database.session import get_db
from app.models import PriceAlert, Product, SearchHistory, User, Wishlist, WishlistItem
from app.schemas import RecommendationIn
from app.services.catalog import get_category_map, get_known_brands
from app.services.ingest import recompute_product_aggregates  # noqa: F401
from app.services.nlp import ParsedQuery, merge_refinement, parse_query
from app.services.search_service import run_search_pipeline

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


@router.post("")
def recommend(payload: RecommendationIn, db: Session = Depends(get_db), user: User | None = Depends(get_optional_user),
              session_id: str = Depends(get_session_id)) -> dict[str, Any]:
    if payload.query:
        parsed = parse_query(payload.query, get_known_brands(db), get_category_map(db))
        if payload.conversation_context and payload.conversation_context.get("parsed"):
            parsed = merge_refinement(payload.conversation_context["parsed"], parsed, payload.query)
    else:
        parsed = ParsedQuery(raw="", intent="search")
    if payload.category and not parsed.category:
        parsed.category = payload.category
        parsed.intent = "search"
    if payload.max_price is not None:
        parsed.maximum_price = payload.max_price
    if payload.min_price is not None:
        parsed.minimum_price = payload.min_price
    if payload.features:
        parsed.features = list(dict.fromkeys(parsed.features + payload.features))
    if payload.use_case:
        parsed.use_case = payload.use_case
    if payload.brands:
        parsed.brands = list(dict.fromkeys(parsed.brands + payload.brands))
    result = run_search_pipeline(
        db, payload.query or parsed.raw or "", parsed, user_id=user.id if user else None, session_id=session_id,
        page_size=payload.limit, sort="best", record_history=False,
    )
    return {
        "summary": result["summary"], "parsed": result["parsed"], "results": result["results"],
        "total": result["total"], "sources": result["sources"], "data_mode": result["data_mode"],
        "synthetic_notice": result["synthetic_notice"], "relaxed_note": result["relaxed_note"],
        "ranking_version": result["ranking_version"], "took_ms": result["took_ms"],
    }


@router.get("/personalized")
def personalized(db: Session = Depends(get_db), user: User | None = Depends(get_optional_user),
                 session_id: str = Depends(get_session_id)) -> dict[str, Any]:
    if not user:
        return {
            "onboarding": True, "results": [], "basis": {},
            "message": "Sign in to get personalised recommendations based on your searches, wishlist and preferences.",
        }
    prefs = user.preferences
    wishlist_items = (
        db.query(WishlistItem.product_id).join(Wishlist, Wishlist.id == WishlistItem.wishlist_id)
        .filter(Wishlist.user_id == user.id).all()
    )
    wishlist_ids = [row[0] for row in wishlist_items]
    wishlist_cats: list[str] = []
    if wishlist_ids:
        products = db.query(Product).options(selectinload(Product.category)).filter(Product.id.in_(wishlist_ids)).all()
        wishlist_cats = [p.category.slug for p in products if p.category]
    history = (
        db.query(SearchHistory).filter(SearchHistory.user_id == user.id)
        .order_by(SearchHistory.created_at.desc()).limit(30).all()
    )
    cat_counter: Counter[str] = Counter(wishlist_cats)
    feature_counter: Counter[str] = Counter()
    brand_counter: Counter[str] = Counter()
    for h in history:
        parsed = h.parsed or {}
        if isinstance(parsed, dict):
            if parsed.get("category"):
                cat_counter[parsed["category"]] += 1
            for f in parsed.get("features") or []:
                feature_counter[f] += 1
            for b in parsed.get("brands") or []:
                brand_counter[b] += 1
    alert_cats: list[str] = []
    for alert in db.query(PriceAlert).filter(PriceAlert.user_id == user.id).limit(5).all():
        p = db.query(Product).options(selectinload(Product.category)).filter(Product.id == alert.product_id).first()
        if p and p.category:
            alert_cats.append(p.category.slug)
    cat_counter.update(alert_cats)

    basis: dict[str, Any] = {}
    if not cat_counter:
        return {
            "onboarding": True, "results": [], "basis": {},
            "message": "Search for a few products or save items to your wishlist. Personalised recommendations will appear here.",
        }
    category = cat_counter.most_common(1)[0][0]
    basis["category"] = category
    budget = prefs.budget_max if prefs and prefs.budget_max else None
    if budget:
        basis["budget_max"] = budget
    brands = list(dict.fromkeys((prefs.preferred_brands if prefs else []) + [b for b, _ in brand_counter.most_common(2)]))[:3]
    if brands:
        basis["brands"] = brands
    features = [f for f, _ in feature_counter.most_common(3)]
    if features:
        basis["features"] = features
    if prefs and prefs.sizes:
        basis["sizes"] = prefs.sizes

    parsed = ParsedQuery(
        raw="personalized", category=category, maximum_price=budget, features=features, brands=brands,
        country=(prefs.country if prefs else "IN"), currency=(prefs.currency if prefs else "INR"), intent="search",
    )
    result = run_search_pipeline(db, "personalized", parsed, user_id=user.id, session_id=session_id,
                                 page_size=6, sort="best", record_history=False)
    results = result["results"]
    if not results and brands:
        parsed.brands = []
        result = run_search_pipeline(db, "personalized", parsed, user_id=user.id, session_id=session_id,
                                     page_size=6, sort="best", record_history=False)
        results = result["results"]
        basis["brands"] = "relaxed: no matches in preferred brands"
    basis["signals"] = {
        "searches_considered": len(history),
        "wishlist_items": len(wishlist_ids),
        "price_alerts": len(alert_cats),
    }
    return {
        "onboarding": False, "results": results, "basis": basis,
        "summary": result["summary"], "data_mode": result["data_mode"], "sources": result["sources"],
    }
