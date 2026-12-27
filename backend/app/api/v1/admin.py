"""Admin dashboard endpoints. Every route requires an authenticated admin (server-side role check)."""
from __future__ import annotations

import copy
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.core.cache import cache
from app.core.config import get_settings
from app.core.deps import check_csrf, require_admin
from app.core.errors import bad_request, conflict, not_found
from app.database.session import get_db
from app.models import (
    AdminAuditLog,
    BackgroundJob,
    Brand,
    Category,
    PriceAlert,
    Product,
    ProductMatch,
    ProductSource,
    ProviderRequest,
    RankingVersion,
    Retailer,
    RetailerOffer,
    Review,
    SearchHistory,
    User,
)
from app.models.user import utcnow
from app.providers.registry import get_registry
from app.schemas import (
    AdminCategoryIn,
    AdminProductUpdateIn,
    AdminUserUpdateIn,
    MatchDecisionIn,
    RankingConfigIn,
    RunJobIn,
)
from app.services.alerts_service import evaluate_alerts
from app.services.catalog import get_active_ranking_version
from app.services.ingest import ingest_listing, recompute_product_aggregates

router = APIRouter(prefix="/admin", tags=["admin"])
settings = get_settings()


def _audit(db: Session, admin: User, action: str, entity_type: str | None = None, entity_id: Any = None, details: dict[str, Any] | None = None) -> None:
    db.add(AdminAuditLog(admin_id=admin.id, action=action, entity_type=entity_type, entity_id=str(entity_id) if entity_id is not None else None,
                         details=details or {}))


@router.get("/stats")
def stats(db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> dict[str, Any]:
    now = utcnow()
    week_ago = now - timedelta(days=7)
    month_ago = now - timedelta(days=30)
    day_ago = now - timedelta(hours=24)
    users = db.query(User).all()
    active_users = [u for u in users if u.last_login_at and u.last_login_at >= month_ago]
    searches_total = db.query(SearchHistory).count()
    searches_7d = db.query(SearchHistory).filter(SearchHistory.created_at >= week_ago).count()
    recent_searches = db.query(SearchHistory).filter(SearchHistory.created_at >= month_ago).all()
    from collections import Counter

    query_counter: Counter[str] = Counter()
    cat_counter: Counter[str] = Counter()
    for s in recent_searches:
        if s.query_text:
            query_counter[s.query_text.strip()] += 1
        parsed = s.parsed or {}
        if isinstance(parsed, dict) and parsed.get("category"):
            cat_counter[parsed["category"]] += 1
    provider_rows = db.query(ProviderRequest).filter(ProviderRequest.requested_at >= month_ago).all()
    usage: dict[str, dict[str, int]] = {}
    for row in provider_rows:
        entry = usage.setdefault(row.provider, {"requests": 0, "errors": 0})
        entry["requests"] += 1
        if row.status == "error":
            entry["errors"] += 1
    failed_24h = db.query(ProviderRequest).filter(ProviderRequest.status == "error", ProviderRequest.requested_at >= day_ago).count()
    latest_offer = db.query(func.max(RetailerOffer.last_checked_at)).scalar()
    stale_products = db.query(Product).filter(Product.last_refreshed_at < day_ago).count()
    latest_job = db.query(BackgroundJob).order_by(BackgroundJob.id.desc()).first()
    return {
        "generated_at": now.isoformat(),
        "data_mode": settings.DATA_MODE,
        "users": {
            "total": len(users), "active_30d": len(active_users),
            "new_7d": sum(1 for u in users if u.created_at >= week_ago),
            "admins": sum(1 for u in users if u.role == "admin"),
            "verified": sum(1 for u in users if u.email_verified),
        },
        "searches": {
            "total": searches_total, "last_7d": searches_7d,
            "top_queries": [{"query": q, "count": c} for q, c in query_counter.most_common(8)],
            "top_categories": [{"category": c, "count": n} for c, n in cat_counter.most_common(8)],
        },
        "catalog": {
            "products": db.query(Product).count(),
            "products_synthetic": db.query(Product).filter(Product.is_synthetic.is_(True)).count(),
            "products_live": db.query(Product).filter(Product.is_synthetic.is_(False)).count(),
            "active_products": db.query(Product).filter(Product.is_active.is_(True)).count(),
            "offers": db.query(RetailerOffer).count(),
            "reviews": db.query(Review).count(),
            "categories": db.query(Category).count(),
            "brands": db.query(Brand).count(),
            "retailers": db.query(Retailer).count(),
        },
        "providers": {
            "statuses": [s.to_dict() for s in get_registry().statuses()],
            "failed_requests_24h": failed_24h,
            "usage_30d": [{"provider": k, **v} for k, v in sorted(usage.items())],
            "estimated_api_cost": {
                "currency": "USD", "amount": 0.0,
                "note": "No paid provider credentials are configured, so no API spend is expected. Cost appears only for providers you enable with a paid plan.",
            },
        },
        "jobs": {
            "total": db.query(BackgroundJob).count(),
            "running": db.query(BackgroundJob).filter(BackgroundJob.status.in_(["queued", "running"])).count(),
            "failed": db.query(BackgroundJob).filter(BackgroundJob.status == "failed").count(),
            "latest": {
                "id": latest_job.id, "job_type": latest_job.job_type, "status": latest_job.status,
                "created_at": latest_job.created_at.isoformat() if latest_job.created_at else None,
                "finished_at": latest_job.finished_at.isoformat() if latest_job.finished_at else None,
            } if latest_job else None,
        },
        "cache": cache.stats(),
        "data_freshness": {
            "latest_offer_checked_at": latest_offer.isoformat() if latest_offer else None,
            "products_not_refreshed_24h": stale_products,
            "synthetic_products": db.query(Product).filter(Product.is_synthetic.is_(True)).count(),
        },
    }


@router.get("/providers")
def providers(db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> dict[str, Any]:
    month_ago = utcnow() - timedelta(days=30)
    rows = db.query(ProviderRequest).filter(ProviderRequest.requested_at >= month_ago).all()
    from collections import defaultdict

    usage: dict[str, dict[str, Any]] = defaultdict(lambda: {"requests": 0, "errors": 0, "avg_latency_ms": 0.0, "_lat": []})
    for r in rows:
        u = usage[r.provider]
        u["requests"] += 1
        if r.status == "error":
            u["errors"] += 1
        if r.latency_ms is not None:
            u["_lat"].append(r.latency_ms)
    usage_out = []
    for name, u in usage.items():
        lat = u.pop("_lat")
        u["avg_latency_ms"] = round(sum(lat) / len(lat), 1) if lat else None
        usage_out.append({"provider": name, **u})
    errors = (
        db.query(ProviderRequest).filter(ProviderRequest.status == "error")
        .order_by(ProviderRequest.requested_at.desc()).limit(20).all()
    )
    return {
        "providers": [s.to_dict() for s in get_registry().statuses()],
        "active_for_mode": [p.name for p in get_registry().active_for_mode()],
        "usage_30d": usage_out,
        "recent_errors": [
            {"provider": e.provider, "operation": e.operation, "error": e.error, "http_status": e.http_status,
             "requested_at": e.requested_at.isoformat() if e.requested_at else None}
            for e in errors
        ],
    }


@router.get("/jobs")
def jobs(db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> dict[str, Any]:
    rows = db.query(BackgroundJob).order_by(BackgroundJob.id.desc()).limit(30).all()
    return {
        "jobs": [
            {"id": j.id, "job_type": j.job_type, "status": j.status, "error": j.error,
             "progress": j.progress,
             "created_at": j.created_at.isoformat() if j.created_at else None,
             "started_at": j.started_at.isoformat() if j.started_at else None,
             "finished_at": j.finished_at.isoformat() if j.finished_at else None}
            for j in rows
        ],
        "worker": {
            "redis_configured": bool(settings.REDIS_URL),
            "celery_available": _celery_available(),
            "inline_scheduler": True,
            "interval_seconds": settings.WORKER_INTERVAL_SECONDS,
            "note": "In-process scheduler runs price-alert checks. With Redis, run the Celery worker for dedicated background processing.",
        },
    }


def _celery_available() -> bool:
    try:
        import celery  # noqa: F401

        return True
    except Exception:  # noqa: BLE001
        return False


@router.post("/jobs/run")
def run_job(payload: RunJobIn, db: Session = Depends(get_db), admin: User = Depends(require_admin),
            _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    job = BackgroundJob(job_type=payload.job_type, status="running", progress={}, result={}, started_at=utcnow())
    db.add(job)
    db.flush()
    try:
        if payload.job_type == "price_alerts":
            result = evaluate_alerts(db)
            job.result = {"checked": result["checked"], "triggered": len(result["triggered"])}
        else:
            registry = get_registry()
            refreshed = 0
            if settings.DATA_MODE == "demo":
                job.result = {"refreshed": 0, "note": "Demo mode uses the static demo catalogue; no live refresh performed."}
            else:
                for provider in registry.active_for_mode():
                    if provider.is_synthetic:
                        continue
                    for listing in provider.search_products("", None, 50):
                        try:
                            ingest_listing(db, listing)
                            refreshed += 1
                        except Exception:  # noqa: BLE001
                            continue
                job.result = {"refreshed": refreshed, "note": "Live listings re-fetched and snapshots recorded."}
        job.status = "done"
        job.finished_at = utcnow()
        _audit(db, admin, "run_job", "background_job", job.id, {"job_type": payload.job_type, "result": job.result})
        db.commit()
    except Exception as exc:  # noqa: BLE001
        job.status = "failed"
        job.error = str(exc)[:500]
        job.finished_at = utcnow()
        db.commit()
    return {"job": {"id": job.id, "job_type": job.job_type, "status": job.status, "result": job.result, "error": job.error}}


@router.get("/products")
def admin_products(q: str | None = Query(default=None), page: int = Query(default=1, ge=1), page_size: int = Query(default=20, ge=1, le=100),
                   db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> dict[str, Any]:
    query = db.query(Product).options(selectinload(Product.brand), selectinload(Product.category), selectinload(Product.offers))
    if q:
        query = query.filter(func.lower(Product.name).like(f"%{q.lower()}%"))
    total = query.count()
    rows = query.order_by(Product.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total, "page": page, "page_size": page_size,
        "products": [
            {"id": p.id, "name": p.name, "slug": p.slug, "brand": p.brand.name if p.brand else None,
             "category": p.category.name if p.category else None, "is_synthetic": p.is_synthetic,
             "is_active": p.is_active, "lowest_price": float(p.lowest_price) if p.lowest_price is not None else None,
             "offers": len(p.offers), "rating": p.average_rating, "rating_count": p.total_rating_count,
             "updated_at": p.updated_at.isoformat() if p.updated_at else None}
            for p in rows
        ],
    }


@router.patch("/products/{product_id}")
def update_product(product_id: int, payload: AdminProductUpdateIn, db: Session = Depends(get_db),
                   admin: User = Depends(require_admin), _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    product = db.get(Product, product_id)
    if not product:
        raise not_found("Product not found")
    changes: dict[str, Any] = {}
    for key, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(product, key, value)
            changes[key] = value
    _audit(db, admin, "update_product", "product", product.id, changes)
    db.commit()
    return {"message": "Product updated", "product_id": product.id, "changes": changes}


@router.get("/review-queue")
def review_queue(db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> dict[str, Any]:
    rows = db.query(ProductMatch).filter(ProductMatch.status == "pending").order_by(ProductMatch.confidence.desc()).all()
    out = []
    for m in rows:
        a = db.get(Product, m.product_a_id)
        b = db.get(Product, m.product_b_id)
        out.append({
            "id": m.id, "confidence": m.confidence, "reason": m.reason, "status": m.status,
            "created_at": m.created_at.isoformat() if m.created_at else None,
            "product_a": {"id": a.id, "name": a.name, "brand": a.brand.name if a and a.brand else None, "offers": len(a.offers) if a else 0} if a else None,
            "product_b": {"id": b.id, "name": b.name, "brand": b.brand.name if b and b.brand else None, "offers": len(b.offers) if b else 0} if b else None,
        })
    return {"pending": out, "total": len(out)}


@router.patch("/review-queue/{match_id}")
def decide_match(match_id: int, payload: MatchDecisionIn, db: Session = Depends(get_db),
                 admin: User = Depends(require_admin), _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    match = db.get(ProductMatch, match_id)
    if not match:
        raise not_found("Match not found")
    if match.status != "pending":
        raise conflict("This match was already reviewed", code="already_reviewed")
    a = db.get(Product, match.product_a_id)
    b = db.get(Product, match.product_b_id)
    if payload.decision == "merge":
        if not a or not b:
            raise bad_request("One of the products no longer exists")
        # Move offers, sources and reviews from B to A, skipping duplicates
        existing_offer_keys = {(o.retailer_id, o.external_id) for o in a.offers}
        for offer in list(b.offers):
            if (offer.retailer_id, offer.external_id) in existing_offer_keys:
                db.delete(offer)
            else:
                offer.product = a  # moves the offer between collections (avoids delete-orphan cascade)
        existing_sources = {(s.provider, s.source_id) for s in a.sources}
        for source in list(b.sources):
            if (source.provider, source.source_id) in existing_sources:
                db.delete(source)
            else:
                source.product = a
        existing_hashes = {r.dedupe_hash for r in a.reviews}
        for rev in list(b.reviews):
            if rev.dedupe_hash in existing_hashes:
                db.delete(rev)
            else:
                rev.product = a
                existing_hashes.add(rev.dedupe_hash)
        a.features = list(dict.fromkeys(list(a.features or []) + list(b.features or [])))
        match.status = "merged"
        match.reviewed_by = admin.id
        _audit(db, admin, "merge_products", "product_match", match.id,
               {"product_a": match.product_a_id, "product_b": match.product_b_id, "decision": payload.decision})
        db.flush()
        db.delete(b)
        db.flush()
        db.refresh(a)
        recompute_product_aggregates(a)
        db.commit()
        return {"message": "Match merged", "id": match.id, "status": "merged"}
    match.status = "rejected"
    match.reviewed_by = admin.id
    _audit(db, admin, "reject_match", "product_match", match.id, {"product_a": match.product_a_id, "product_b": match.product_b_id, "decision": payload.decision})
    db.commit()
    return {"message": f"Match {match.status}", "id": match.id, "status": match.status}


@router.get("/ranking-config")
def ranking_config(db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> dict[str, Any]:
    active = get_active_ranking_version(db)
    history = db.query(RankingVersion).order_by(RankingVersion.id.desc()).limit(10).all()
    return {
        "active": {"id": active.id, "version": active.version, "weights": active.weights, "params": active.params,
                   "description": active.description, "created_at": active.created_at.isoformat() if active.created_at else None},
        "versions": [
            {"id": v.id, "version": v.version, "is_active": v.is_active, "weights": v.weights,
             "created_at": v.created_at.isoformat() if v.created_at else None}
            for v in history
        ],
    }


@router.patch("/ranking-config")
def update_ranking_config(payload: RankingConfigIn, db: Session = Depends(get_db), admin: User = Depends(require_admin),
                          _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    active = get_active_ranking_version(db)
    new_weights = dict(active.weights or {})
    if payload.weights:
        new_weights.update(payload.weights)
        total = sum(new_weights.values())
        if total <= 0:
            raise bad_request("Weight sum must be greater than zero")
        new_weights = {k: round(v / total, 4) for k, v in new_weights.items()}
    new_params = {**(active.params or {})}
    if payload.params:
        allowed = {"min_confidence_m", "review_count_scale", "price_ratio_cap", "complaint_penalty", "neutral_missing", "badge_min_results", "badge_score_gap"}
        for key, value in payload.params.items():
            if key not in allowed:
                raise bad_request(f"Unknown parameter: {key}")
            new_params[key] = value
    if new_weights == active.weights and new_params == active.params and not payload.description:
        return {"message": "No changes", "version": active.version}
    active.is_active = False
    next_number = db.query(RankingVersion).count() + 1
    version = RankingVersion(
        version=f"pickwise-score/1.{next_number - 1}",
        description=payload.description or "Updated via admin dashboard",
        weights=new_weights, params=new_params, is_active=True, created_by=admin.id,
    )
    db.add(version)
    db.flush()
    _audit(db, admin, "update_ranking_config", "ranking_version", version.id,
           {"weights": new_weights, "params": new_params, "replaces": active.version})
    db.commit()
    return {"message": "Ranking configuration updated", "version": version.version, "weights": new_weights, "params": new_params}


@router.get("/categories")
def admin_categories(db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> dict[str, Any]:
    cats = db.query(Category).order_by(Category.name).all()
    counts = dict(db.query(Product.category_id, func.count(Product.id)).group_by(Product.category_id).all())
    return {
        "categories": [
            {"id": c.id, "name": c.name, "slug": c.slug, "description": c.description, "icon": c.icon,
             "search_keywords": c.search_keywords, "scoring_criteria": c.scoring_criteria,
             "average_rating": c.average_rating, "is_active": c.is_active, "products": int(counts.get(c.id, 0))}
            for c in cats
        ]
    }


@router.post("/categories", status_code=201)
def create_category(payload: AdminCategoryIn, db: Session = Depends(get_db), admin: User = Depends(require_admin),
                    _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    if db.query(Category).filter(Category.slug == payload.slug).first():
        raise conflict("A category with this slug already exists", code="slug_exists")
    cat = Category(**payload.model_dump(), is_active=True)
    db.add(cat)
    db.flush()
    _audit(db, admin, "create_category", "category", cat.id, payload.model_dump())
    db.commit()
    return {"message": "Category created", "id": cat.id, "slug": cat.slug}


@router.patch("/categories/{category_id}")
def update_category(category_id: int, payload: AdminCategoryIn, db: Session = Depends(get_db),
                    admin: User = Depends(require_admin), _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    cat = db.get(Category, category_id)
    if not cat:
        raise not_found("Category not found")
    clash = db.query(Category).filter(Category.slug == payload.slug, Category.id != category_id).first()
    if clash:
        raise conflict("A category with this slug already exists", code="slug_exists")
    for key, value in payload.model_dump().items():
        setattr(cat, key, value)
    _audit(db, admin, "update_category", "category", cat.id, payload.model_dump())
    db.commit()
    return {"message": "Category updated", "id": cat.id}


@router.get("/users")
def admin_users(page: int = Query(default=1, ge=1), page_size: int = Query(default=20, ge=1, le=100),
                db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> dict[str, Any]:
    query = db.query(User).order_by(User.id.desc())
    total = query.count()
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total, "page": page, "page_size": page_size,
        "users": [
            {"id": u.id, "email": u.email, "role": u.role, "is_active": u.is_active, "email_verified": u.email_verified,
             "full_name": u.profile.full_name if u.profile else None,
             "created_at": u.created_at.isoformat() if u.created_at else None,
             "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None}
            for u in rows
        ],
    }


@router.patch("/users/{user_id}")
def update_user(user_id: int, payload: AdminUserUpdateIn, db: Session = Depends(get_db), admin: User = Depends(require_admin),
                _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    user = db.get(User, user_id)
    if not user:
        raise not_found("User not found")
    if user.id == admin.id and (payload.role == "user" or payload.is_active is False):
        raise bad_request("You cannot demote or disable your own admin account", code="self_lock")
    changes = payload.model_dump(exclude_unset=True)
    if payload.role:
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active
    _audit(db, admin, "update_user", "user", user.id, changes)
    db.commit()
    return {"message": "User updated", "id": user.id}


@router.get("/logs")
def admin_logs(limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db),
               admin: User = Depends(require_admin)) -> dict[str, Any]:
    logs = db.query(AdminAuditLog).order_by(AdminAuditLog.id.desc()).limit(limit).all()
    failures = (
        db.query(ProviderRequest).filter(ProviderRequest.status == "error")
        .order_by(ProviderRequest.requested_at.desc()).limit(20).all()
    )
    return {
        "audit_logs": [
            {"id": l.id, "admin_id": l.admin_id, "action": l.action, "entity_type": l.entity_type,
             "entity_id": l.entity_id, "details": l.details, "created_at": l.created_at.isoformat() if l.created_at else None}
            for l in logs
        ],
        "provider_failures": [
            {"provider": f.provider, "operation": f.operation, "error": f.error, "http_status": f.http_status,
             "requested_at": f.requested_at.isoformat() if f.requested_at else None}
            for f in failures
        ],
    }


@router.get("/cache")
def admin_cache(db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> dict[str, Any]:
    return {"cache": cache.stats(), "cache_ttl_seconds": settings.CACHE_TTL_SECONDS}


@router.get("/affiliate-config")
def affiliate_config(db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> dict[str, Any]:
    return {
        "affiliate_links_enabled": False,
        "sponsored_placements_enabled": False,
        "ranking_influence": "none",
        "disclosure": "PickWise rankings are never influenced by commissions. Sponsored placements, if enabled later, are kept separate from organic rankings and labelled clearly.",
        "note": "Retailer links currently go directly to the source URL as returned by the provider. Affiliate tag injection is not implemented because no affiliate programmes are configured.",
    }
