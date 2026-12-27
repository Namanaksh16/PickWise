"""Search endpoints: keyword/natural search, progressive jobs, suggestions, trending."""
from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.cache import cache
from app.core.config import get_settings
from app.core.deps import get_optional_user, get_session_id, rate_limit
from app.core.errors import not_found
from app.database.session import SessionLocal, get_db
from app.models import BackgroundJob, Category, Product, SearchHistory
from app.models.user import User, utcnow
from app.schemas import NaturalSearchIn
from app.services import nlp
from app.services.catalog import get_category_map, get_known_brands
from app.services.search_service import (
    SORT_OPTIONS,
    job_to_dict,
    run_search_pipeline,
    start_search_job,
)
from app.services.nlp import ParsedQuery, parse_query

router = APIRouter(prefix="/search", tags=["search"])
settings = get_settings()
search_limit = rate_limit("search", settings.RATE_LIMIT_API_PER_MINUTE)


def _filters_from_query(request: Request) -> dict[str, Any]:
    qp = request.query_params
    keys = ["brands", "stores", "min_price", "max_price", "min_rating", "min_score", "min_discount", "in_stock",
            "colour", "size", "material", "fit", "features"]
    filters: dict[str, Any] = {}
    for key in keys:
        if key in qp and qp.get(key) not in ("", None):
            filters[key] = qp.get(key)
    return filters


@router.get("", dependencies=[Depends(search_limit)])
def keyword_search(
    request: Request,
    q: str | None = Query(default=None),
    query: str | None = Query(default=None),
    category: str | None = Query(default=None),
    sort: str = Query(default="best"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=48),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
    session_id: str = Depends(get_session_id),
) -> dict[str, Any]:
    text = (q or query or "").strip()
    filters = _filters_from_query(request)
    if text:
        parsed = parse_query(text, get_known_brands(db), get_category_map(db))
        if category and not parsed.category:
            parsed.category = category
            if parsed.intent == "unknown":
                parsed.intent = "search"
    else:
        parsed = ParsedQuery(raw="", category=category, intent="search" if category else "empty")
    if sort not in SORT_OPTIONS:
        sort = "best"
    return run_search_pipeline(
        db, text, parsed, user_id=user.id if user else None, session_id=session_id,
        filters=filters, sort=sort, page=page, page_size=page_size,
    )


@router.post("/natural", dependencies=[Depends(search_limit)])
def natural_search(
    payload: NaturalSearchIn,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
    session_id: str = Depends(get_session_id),
) -> dict[str, Any]:
    parsed = parse_query(payload.query, get_known_brands(db), get_category_map(db))
    if payload.context:
        prev = payload.context
        if payload.context.get("parsed"):
            from app.services.nlp import merge_refinement

            parsed = merge_refinement(payload.context["parsed"], parsed, payload.query)
    sort = payload.sort if payload.sort in SORT_OPTIONS else "best"
    job = start_search_job(
        db, payload.query, parsed, user.id if user else None, session_id, payload.filters or {}, sort,
        payload.page, payload.page_size,
    )
    return {"job_id": job.id, "status": job.status, "progress": job.progress, "parsed": parsed.to_dict(),
            "status_url": f"{settings.API_PREFIX}/search/status/{job.id}",
            "stream_url": f"{settings.API_PREFIX}/search/stream/{job.id}"}


@router.get("/status/{job_id}")
def search_status(job_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    job = db.get(BackgroundJob, job_id)
    if not job or job.job_type != "search":
        raise not_found("Search job not found")
    return job_to_dict(job)


@router.get("/stream/{job_id}")
async def search_stream(job_id: int) -> StreamingResponse:
    """Server-Sent Events stream of real search progress updates."""

    async def event_generator():
        last_payload = None
        terminal_sent = False
        for _ in range(600):  # up to ~2 minutes
            db = SessionLocal()
            try:
                job = db.get(BackgroundJob, job_id)
                if not job:
                    yield f"event: error\ndata: {json.dumps({'error': 'Search job not found'})}\n\n"
                    return
                data = job_to_dict(job)
            finally:
                db.close()
            snapshot = json.dumps({"status": data["status"], "progress": data["progress"]}, default=str)
            if snapshot != last_payload:
                last_payload = snapshot
                yield f"event: progress\ndata: {json.dumps({'status': data['status'], 'progress': data['progress']}, default=str)}\n\n"
            if data["status"] in ("done", "failed") and not terminal_sent:
                terminal_sent = True
                yield f"event: {data['status']}\ndata: {json.dumps(data, default=str)}\n\n"
                return
            await asyncio.sleep(0.25)
        yield f"event: error\ndata: {json.dumps({'error': 'Timed out waiting for search job'})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/suggestions")
def suggestions(q: str = Query(default="", max_length=120), db: Session = Depends(get_db)) -> dict[str, Any]:
    text = q.strip().lower()
    cache_key = f"suggest:{text}"
    cached = cache.get(cache_key)
    if cached:
        return cached
    cats = db.query(Category).filter(Category.is_active.is_(True)).all()
    brands = get_known_brands(db)
    out: list[str] = []
    corrected = nlp.suggest_correction(text, brands + [w for words in nlp.CATEGORY_SYNONYMS.values() for w in words]) if text else None
    if text:
        for c in cats:
            for kw in c.search_keywords or []:
                if kw.startswith(text) or text in kw:
                    out.append(f"Best {kw} under ₹2,000")
                    out.append(f"Best {kw} with good reviews")
            if c.name.lower().startswith(text):
                out.append(f"Best {c.name.lower()} under ₹3,000")
        for b in brands:
            if b.lower().startswith(text):
                out.append(f"{b} products")
        products = db.query(Product).filter(func.lower(Product.name).like(f"%{text}%")).limit(5).all()
        out.extend(p.name for p in products)
        if corrected and corrected != text:
            out.insert(0, corrected)
    else:
        out = [f"Best {c.name.lower()} under ₹2,000" for c in cats[:6]]
    out = list(dict.fromkeys(s for s in out if s))[:8]
    result = {"query": q, "suggestions": out, "corrected": corrected}
    cache.set(cache_key, result, ttl=120)
    return result


@router.get("/trending")
def trending(db: Session = Depends(get_db)) -> dict[str, Any]:
    from datetime import timedelta

    since = utcnow() - timedelta(days=14)
    rows = (
        db.query(SearchHistory.query_text, func.count(SearchHistory.id).label("count"))
        .filter(SearchHistory.created_at >= since, SearchHistory.query_text != "")
        .group_by(SearchHistory.query_text).order_by(func.count(SearchHistory.id).desc()).limit(10).all()
    )
    cats = (
        db.query(SearchHistory.parsed, func.count(SearchHistory.id))
        .filter(SearchHistory.created_at >= since).group_by(SearchHistory.parsed).all()
    )
    from collections import Counter

    cat_counter: Counter[str] = Counter()
    for parsed, count in cats:
        if isinstance(parsed, dict) and parsed.get("category"):
            cat_counter[parsed["category"]] += count
    return {
        "window_days": 14,
        "trending": [{"query": q, "count": c} for q, c in rows],
        "top_categories": [{"category": c, "count": n} for c, n in cat_counter.most_common(6)],
        "note": "Trending searches are calculated from real searches on this server in the last 14 days.",
    }
