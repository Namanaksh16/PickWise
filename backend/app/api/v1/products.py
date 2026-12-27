"""Product endpoints: list, details, offers, reviews, analysis, price history, alternatives, score."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, selectinload

from app.core.deps import get_optional_user, get_session_id
from app.core.errors import not_found
from app.database.session import get_db
from app.models import Category, Product, ProductScore, RetailerOffer, User, UserProductView
from app.models.user import utcnow
from app.services.catalog import (
    cheapest_offer,
    ensure_analysis,
    get_active_ranking_version,
    get_price_history,
    offer_to_dict,
    product_to_card,
    rank_snapshots,
    specs_dict,
)
from app.services import nlp
from app.services.ingest import recompute_product_aggregates

router = APIRouter(prefix="/products", tags=["products"])


def _product_query(db: Session):
    return db.query(Product).options(
        selectinload(Product.brand), selectinload(Product.category), selectinload(Product.specifications),
        selectinload(Product.reviews), selectinload(Product.images),
        selectinload(Product.sources), selectinload(Product.variants),
        selectinload(Product.offers).selectinload(RetailerOffer.retailer),
    )


def get_product_or_404(db: Session, product_id: int | str) -> Product:
    query = _product_query(db)
    if isinstance(product_id, int) or str(product_id).isdigit():
        product = query.filter(Product.id == int(product_id)).first()
    else:
        product = query.filter(Product.slug == product_id).first()
    if not product:
        raise not_found("Product not found")
    return product


def _ranked_in_category(db: Session, product: Product) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Rank the product together with its category peers so scores use a real category baseline."""
    peers = (
        _product_query(db)
        .filter(Product.category_id == product.category_id, Product.is_synthetic.is_(product.is_synthetic), Product.is_active.is_(True))
        .all()
    )
    from app.services.catalog import build_snapshot

    snapshots = []
    for p in peers:
        snapshots.append(build_snapshot(p, ensure_analysis(db, p)))
    ranked, _version = rank_snapshots(
        db, snapshots, {"raw": "", "category": product.category.slug if product.category else None},
        category_average=product.category.average_rating if product.category else None,
        category_criteria=product.category.scoring_criteria if product.category else None,
    )
    target = next((r for r in ranked if r["id"] == product.id), None)
    if target is None:
        # product not in DB list (should not happen); build minimal
        target = build_snapshot(product, ensure_analysis(db, product))
        target["score"] = {"total_score": 0, "components": {}, "evidence_confidence": 0, "explanation": {}, "adjusted_rating": None}
    return target, ranked


def _build_faqs(product: Product, analysis: dict[str, Any], offers: list[dict[str, Any]], deal: dict[str, Any]) -> list[dict[str, str]]:
    faqs: list[dict[str, str]] = []
    specs = specs_dict(product)
    in_stock = [o for o in offers if o["in_stock"]]
    cheapest = in_stock[0] if in_stock else (offers[0] if offers else None)
    if cheapest:
        faqs.append({
            "question": f"What is the lowest price of {product.name} right now?",
            "answer": f"Rs {cheapest['total_cost']:,.0f} including shipping at {cheapest['retailer']} (price checked {cheapest['last_checked_at'][:10] if cheapest['last_checked_at'] else 'recently'}).",
        })
        stores = ", ".join(sorted({o["retailer"] for o in offers}))
        faqs.append({"question": f"Where can I buy {product.name}?", "answer": f"Available from: {stores}. Use the Buy button to open the retailer listing."})
        faqs.append({
            "question": "Does it come with a warranty?",
            "answer": f"Warranty stated by the cheapest listing: {cheapest['warranty'] or 'not stated'}. Return policy: {cheapest['return_policy'] or 'not stated'}. Check the retailer page before purchase.",
        })
    for key, question in (("water resistance", f"Is {product.name} waterproof?"), ("waterproof", f"Is {product.name} waterproof?"),
                          ("water resistance", f"Can {product.name} handle rain or sweat?")):
        if key in specs and not any(f["question"].lower() == question.lower() for f in faqs):
            faqs.append({"question": question, "answer": f"The documented specification says: {specs[key]}."})
            break
    if analysis.get("cons"):
        faqs.append({
            "question": f"What do buyers complain about most in {product.name}?",
            "answer": "; ".join(f"{c['text']} ({c['mentions']} mention(s))" for c in analysis["cons"][:3]) + ".",
        })
    if analysis.get("aspects"):
        top_aspects = sorted(analysis["aspects"].items(), key=lambda kv: (-kv[1]["score"], -kv[1]["mentions"]))[:2]
        for key, aspect in top_aspects:
            faqs.append({
                "question": f"Is {product.name} good for {aspect['label'].lower()}?",
                "answer": f"Review evidence: {aspect['label']} scored {aspect['score']:.1f}/10 from {aspect['mentions']} mention(s) ({aspect['positive']} positive, {aspect['negative']} negative).",
            })
    faqs.append({"question": "Is the current price a good deal?", "answer": f"{deal['label']}. {deal['detail']}"})
    return faqs[:8]


@router.get("")
def list_products(
    category: str | None = Query(default=None),
    q: str | None = Query(default=None),
    sort: str = Query(default="best"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=48),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
    session_id: str = Depends(get_session_id),
) -> dict[str, Any]:
    from app.services.search_service import run_search_pipeline

    text = (q or "").strip()
    parsed = nlp.parse_query(text, None, None) if text else nlp.ParsedQuery(raw="", category=category, intent="search")
    if category and not parsed.category:
        parsed.category = category
        parsed.intent = "search"
    return run_search_pipeline(db, text, parsed, user_id=user.id if user else None, session_id=session_id,
                               sort=sort, page=page, page_size=page_size, record_history=False)


@router.get("/{product_id}")
def product_details(
    product_id: str,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
    session_id: str = Depends(get_session_id),
) -> dict[str, Any]:
    product = get_product_or_404(db, product_id)
    analysis = ensure_analysis(db, product)
    target, ranked = _ranked_in_category(db, product)
    card = product_to_card(target, product)
    history = get_price_history(db, product, days=180)
    offers = card["offers"]
    gallery = [img.url for img in sorted(product.images, key=lambda i: (not i.is_primary, i.position))] or ([product.image_url] if product.image_url else [])
    specs = [{"group": s.group_name, "name": s.name, "value": s.value} for s in sorted(product.specifications, key=lambda s: (s.position, s.id))]

    peers = [r for r in ranked if r["id"] != product.id]
    peers_by_id = {p.id: p for p in _product_query(db).filter(Product.id.in_([r["id"] for r in peers])).all()} if peers else {}
    similar = [product_to_card(r, peers_by_id.get(r["id"]), include_offers=False) for r in peers[:4]]
    better_peers = [r for r in peers if r["score"]["total_score"] > target["score"]["total_score"]]
    better = [product_to_card(r, peers_by_id.get(r["id"]), include_offers=False) for r in better_peers[:3]]

    expert_source = (product.attributes or {}).get("expert_source")
    expert_summary = (
        f"An evidence-backed expert digest is indexed for this product ({expert_source}). "
        f"Expert assessment component: {target['score']['components'].get('expert_assessment', {}).get('score', 0) * 100:.0f}/100."
        if expert_source else
        "No evidence-backed expert review is indexed for this product. The expert component uses a neutral value and lowers evidence confidence."
    )
    sources_refs: list[dict[str, Any]] = []
    seen_review_sources: set[str] = set()
    for offer in offers:
        sources_refs.append({"type": "retailer_listing", "name": offer["retailer"], "url": offer["url"],
                             "last_checked_at": offer["last_checked_at"], "note": "Synthetic demo listing" if offer["is_synthetic"] else "Live listing"})
    for rev in product.reviews:
        if rev.source not in seen_review_sources:
            seen_review_sources.add(rev.source)
            sources_refs.append({"type": "review_source", "name": rev.source, "url": None, "last_checked_at": None,
                                 "note": f"{sum(1 for r in product.reviews if r.source == rev.source)} review text(s)"})
    for src in product.sources:
        sources_refs.append({"type": "provider_source", "name": src.provider, "url": src.source_url,
                             "last_checked_at": src.fetched_at.isoformat() if src.fetched_at else None,
                             "note": "Raw listing stored for audit"})

    # record browsing history
    if user or session_id:
        existing = (
            db.query(UserProductView).filter(
                UserProductView.product_id == product.id,
                UserProductView.user_id == user.id if user else UserProductView.session_id == session_id,
            ).order_by(UserProductView.viewed_at.desc()).first()
        )
        if not existing or (utcnow() - existing.viewed_at).total_seconds() > 600:
            db.add(UserProductView(user_id=user.id if user else None, session_id=None if user else session_id, product_id=product.id))
            db.commit()

    return {
        **card,
        "gallery": gallery,
        "specifications": specs,
        "specs": specs_dict(product),
        "variants": [{"id": v.id, "name": v.name, "attributes": v.attributes} for v in product.variants],
        "review_analysis": analysis,
        "review_confidence": analysis.get("trust_level"),
        "price_history": history,
        "deal": history["deal"],
        "score_explanation": target["score"]["explanation"],
        "ai_verdict": target["score"]["explanation"].get("summary", ""),
        "who_should_buy": analysis.get("who_should_buy", []),
        "who_should_avoid": analysis.get("who_should_avoid", []),
        "pros": analysis.get("pros", []),
        "cons": analysis.get("cons", []),
        "complaints": analysis.get("complaints", []),
        "feature_ratings": analysis.get("aspects", {}),
        "expert_review_summary": expert_summary,
        "expert_score": target.get("expert_score"),
        "faqs": _build_faqs(product, analysis, offers, history["deal"]),
        "sources_references": sources_refs,
        "similar_products": similar,
        "better_alternatives": better,
        "share_path": f"/products/{product.slug}",
        "data_mode": "synthetic" if product.is_synthetic else "live",
        "synthetic_notice": "Synthetic demo product: prices, ratings and reviews are sample data." if product.is_synthetic else "Live product data from configured authorised sources.",
        "created_at": product.created_at.isoformat() if product.created_at else None,
        "updated_at": product.updated_at.isoformat() if product.updated_at else None,
    }


@router.get("/{product_id}/offers")
def product_offers(product_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    product = get_product_or_404(db, product_id)
    offers = sorted([offer_to_dict(o) for o in product.offers], key=lambda o: (not o["in_stock"], o["total_cost"]))
    return {"product_id": product.id, "offers": offers, "is_synthetic": product.is_synthetic}


@router.get("/{product_id}/reviews")
def product_reviews(product_id: str, page: int = Query(default=1, ge=1), page_size: int = Query(default=10, ge=1, le=50),
                    db: Session = Depends(get_db)) -> dict[str, Any]:
    product = get_product_or_404(db, product_id)
    total = len(product.reviews)
    reviews = sorted(product.reviews, key=lambda r: r.review_date or utcnow(), reverse=True)
    start = (page - 1) * page_size
    page_items = reviews[start:start + page_size]
    return {
        "product_id": product.id,
        "total_review_texts": total,
        "total_rating_count": product.total_rating_count,
        "rating_average": product.average_rating,
        "page": page, "page_size": page_size,
        "reviews": [
            {"id": r.id, "source": r.source, "rating": r.rating, "title": r.title, "text": r.text,
             "verified_purchase": r.verified_purchase, "review_date": r.review_date.isoformat() if r.review_date else None,
             "author_label": r.author_label, "is_synthetic": r.is_synthetic}
            for r in page_items
        ],
        "notice": "Review texts are shown from indexed sources only. Retailer rating counts and analysed review texts are reported separately.",
    }


@router.get("/{product_id}/analysis")
def product_analysis(product_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    product = get_product_or_404(db, product_id)
    analysis = ensure_analysis(db, product)
    return {"product_id": product.id, "is_synthetic": product.is_synthetic, **analysis}


@router.get("/{product_id}/price-history")
def product_price_history(product_id: str, days: int = Query(default=90, ge=1, le=365), db: Session = Depends(get_db)) -> dict[str, Any]:
    product = get_product_or_404(db, product_id)
    return get_price_history(db, product, days=days)


@router.get("/{product_id}/alternatives")
def product_alternatives(product_id: str, limit: int = Query(default=5, ge=1, le=10), db: Session = Depends(get_db)) -> dict[str, Any]:
    product = get_product_or_404(db, product_id)
    target, ranked = _ranked_in_category(db, product)
    peers = [r for r in ranked if r["id"] != product.id][:limit]
    peers_products = {p.id: p for p in _product_query(db).filter(Product.id.in_([r["id"] for r in peers])).all()} if peers else {}
    better = [product_to_card(r, peers_products.get(r["id"]), include_offers=False) for r in peers if r["score"]["total_score"] > target["score"]["total_score"]]
    similar = [product_to_card(r, peers_products.get(r["id"]), include_offers=False) for r in peers]
    return {"product_id": product.id, "better_alternatives": better[:3], "similar_products": similar, "current_score": target["score"]["total_score"]}


@router.get("/{product_id}/score")
def product_score(product_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    product = get_product_or_404(db, product_id)
    target, _ranked = _ranked_in_category(db, product)
    version = get_active_ranking_version(db)
    latest = (
        db.query(ProductScore).filter(ProductScore.product_id == product.id).order_by(ProductScore.created_at.desc()).first()
    )
    return {
        "product_id": product.id,
        "pickwise_score": target["score"]["total_score"],
        "evidence_confidence": target["score"]["evidence_confidence"],
        "components": target["score"]["components"],
        "explanation": target["score"]["explanation"],
        "ranking_version": version.version,
        "weights": version.weights,
        "stored_scores_count": db.query(ProductScore).filter(ProductScore.product_id == product.id).count(),
        "latest_stored_score": {
            "total_score": latest.total_score, "created_at": latest.created_at.isoformat(), "ranking_version_id": latest.ranking_version_id,
        } if latest else None,
    }
