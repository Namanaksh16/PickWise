"""Search pipeline: understand -> search providers -> compare -> analyse -> rank -> prepare."""
from __future__ import annotations

import copy
import json
import math
import threading
import time
from collections import Counter
from typing import Any, Callable

from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.logging import get_logger
from app.database.session import SessionLocal
from app.models import BackgroundJob, Category, Product, ProviderRequest, RetailerOffer, SearchHistory
from app.models.user import utcnow
from app.providers.registry import get_registry
from app.ranking.config import DEFAULT_PARAMS
from app.services import nlp
from app.services.catalog import (
    build_snapshot,
    ensure_analysis,
    get_active_ranking_version,
    get_category_map,
    get_known_brands,
    product_to_card,
    rank_snapshots,
)
from app.services.ingest import ingest_listing
from app.services.nlp import ParsedQuery, parse_query

logger = get_logger("pickwise.search")
settings = get_settings()

JOB_STAGES: list[tuple[str, str]] = [
    ("understanding", "Understanding your requirements"),
    ("searching", "Searching available retailers"),
    ("comparing", "Comparing prices"),
    ("analyzing", "Analyzing available reviews"),
    ("ranking", "Ranking matching products"),
    ("preparing", "Preparing recommendations"),
]

SORT_OPTIONS = {
    "best": "Best overall",
    "value": "Best value for money",
    "price_asc": "Price: low to high",
    "price_desc": "Price: high to low",
    "rating": "Highest adjusted rating",
    "most_reviewed": "Most reviewed",
    "discount": "Highest discount",
    "match": "Best matching products",
}


def _empty_progress() -> dict[str, Any]:
    return {
        "stages": [{"key": k, "label": label, "status": "pending", "at": None} for k, label in JOB_STAGES],
        "current": None,
    }


class JobTracker:
    """Updates a BackgroundJob progress record for real pipeline stages."""

    def __init__(self, db: Session | None, job: BackgroundJob | None) -> None:
        self.db = db
        self.job = job

    def stage(self, key: str, status: str = "done") -> None:
        if not self.job or not self.db:
            return
        progress = copy.deepcopy(self.job.progress or _empty_progress())
        for st in progress.get("stages", []):
            if st["key"] == key:
                st["status"] = status
                st["at"] = utcnow().isoformat()
                if status == "running":
                    st["at"] = utcnow().isoformat()
        progress["current"] = key if status == "running" else progress.get("current")
        if status == "done" and progress.get("current") == key:
            progress["current"] = None
        self.job.progress = progress
        self.db.add(self.job)
        try:
            self.db.commit()
        except Exception:  # noqa: BLE001
            self.db.rollback()


def _provider_request_row(result, operation: str) -> ProviderRequest:
    return ProviderRequest(
        provider=result.provider, operation=operation, status=result.status, http_status=result.http_status,
        latency_ms=result.latency_ms, cache_hit=False, error=(result.error or "")[:500] or None,
    )


def _source_summary(provider_results: list[Any], results_count: dict[str, int]) -> list[dict[str, Any]]:
    registry = get_registry()
    by_name = {r.provider: r for r in provider_results}
    out: list[dict[str, Any]] = []
    for provider in registry.all():
        status = provider.status()
        res = by_name.get(provider.name)
        if res is not None:
            status = status.__class__(
                name=status.name, label=status.label, configured=status.configured,
                status="ok" if res.status == "ok" else res.status, kind=status.kind,
                is_synthetic=status.is_synthetic,
                message=(f"Returned {results_count.get(provider.name, 0)} listing(s)" if res.status == "ok" else (res.error or "Unavailable")),
                requires=status.requires, last_latency_ms=res.latency_ms, last_error=res.error,
            )
        d = status.to_dict()
        d["results_count"] = results_count.get(provider.name, 0)
        d["searched"] = res is not None and res.status == "ok"
        out.append(d)
    return out


def _relax_note(parsed: ParsedQuery, relaxed: list[str]) -> str | None:
    if not relaxed:
        return None
    return "No exact match for: " + ", ".join(relaxed) + ". These preferences were relaxed and are still used in ranking."


def run_search_pipeline(
    db: Session,
    query: str,
    parsed: ParsedQuery | dict[str, Any] | None = None,
    *,
    user_id: int | None = None,
    session_id: str | None = None,
    filters: dict[str, Any] | None = None,
    sort: str = "best",
    page: int = 1,
    page_size: int = 12,
    tracker: JobTracker | None = None,
    record_history: bool = True,
) -> dict[str, Any]:
    started = time.perf_counter()
    tracker = tracker or JobTracker(None, None)
    filters = filters or {}
    mode = settings.DATA_MODE

    # 1. Understand ---------------------------------------------------------
    if isinstance(parsed, ParsedQuery):
        parsed_obj = parsed
    elif isinstance(parsed, dict) and parsed.get("category") is not None or (isinstance(parsed, dict) and parsed.get("raw")):
        fields = {k: parsed.get(k) for k in ParsedQuery.__dataclass_fields__ if k in parsed} if isinstance(parsed, dict) else {}
        parsed_obj = ParsedQuery(**fields) if fields else parse_query(query, get_known_brands(db), get_category_map(db))
    else:
        parsed_obj = parse_query(query, get_known_brands(db), get_category_map(db))
    parsed_dict = parsed_obj.to_dict()
    tracker.stage("understanding")

    # 2. Search providers concurrently -------------------------------------
    tracker.stage("searching", "running")
    provider_results = get_registry().run_search(query, parsed_dict, limit=40)
    for res in provider_results:
        db.add(_provider_request_row(res, "search_products"))
    db.flush()
    tracker.stage("searching")

    # 3. Ingest live listings and compare prices ---------------------------
    tracker.stage("comparing", "running")
    live_counts: dict[str, int] = {}
    for res in provider_results:
        if res.status != "ok" or res.is_synthetic:
            continue  # demo catalogue is already stored in the database
        ingested_count = 0
        for listing in res.listings:
            try:
                ingest_listing(db, listing)
                ingested_count += 1
            except Exception as exc:  # noqa: BLE001 - one bad listing must not break search
                logger.warning("listing ingest failed: %s", exc)
        live_counts[res.provider] = ingested_count
    db.flush()

    q = (
        db.query(Product)
        .options(
            selectinload(Product.brand),
            selectinload(Product.category),
            selectinload(Product.specifications),
            selectinload(Product.reviews),
            selectinload(Product.offers).selectinload(RetailerOffer.retailer),
        )
        .filter(Product.is_active.is_(True))
    )
    if mode == "demo":
        q = q.filter(Product.is_synthetic.is_(True))
    elif mode == "live":
        q = q.filter(Product.is_synthetic.is_(False))
    category_row: Category | None = None
    if parsed_dict.get("category"):
        category_row = db.query(Category).filter(Category.slug == parsed_dict["category"]).first()
        if category_row:
            q = q.filter(Product.category_id == category_row.id)
    products = q.all()

    snapshots: list[dict[str, Any]] = []
    snapshot_by_id: dict[int, dict[str, Any]] = {}
    for p in products:
        snap = build_snapshot(p, None)
        snapshots.append(snap)
        snapshot_by_id[p.id] = snap

    # Strict budget filtering (price + shipping)
    parsed_max = parsed_dict.get("maximum_price")
    parsed_min = parsed_dict.get("minimum_price")
    filter_max = _to_float(filters.get("max_price"))
    filter_min = _to_float(filters.get("min_price"))
    max_budget = min([v for v in (parsed_max, filter_max) if v is not None], default=None)
    min_budget = max([v for v in (parsed_min, filter_min) if v is not None], default=None)
    if max_budget is not None:
        snapshots = [s for s in snapshots if s["total_cost"] is not None and s["total_cost"] <= max_budget]
    if min_budget is not None:
        snapshots = [s for s in snapshots if s["total_cost"] is not None and s["total_cost"] >= min_budget]
    tracker.stage("comparing")

    # 4. Analyse reviews ----------------------------------------------------
    tracker.stage("analyzing", "running")
    for snap in snapshots:
        product = db.get(Product, snap["id"])
        snap["analysis"] = ensure_analysis(db, product)  # type: ignore[arg-type]
    db.flush()
    tracker.stage("analyzing")

    # Hard attribute filters from the natural language query with graceful relaxation
    relaxed: list[str] = []
    pre_filtered = snapshots
    wanted = {
        "brand": [b.lower() for b in (parsed_dict.get("brands") or [])],
        "colour": parsed_dict.get("colour"),
        "material": parsed_dict.get("material"),
        "fit": parsed_dict.get("fit"),
        "gender": parsed_dict.get("gender"),
        "size": parsed_dict.get("size"),
    }
    active_wanted: dict[str, Any] = {}
    if wanted["brand"]:
        subset = [s for s in snapshots if (s.get("brand") or "").lower() in wanted["brand"]]
        if subset:
            pre_filtered = subset
            active_wanted["brand"] = wanted["brand"]
        else:
            relaxed.append("brand: " + ", ".join(parsed_dict.get("brands") or []))
    for key in ("colour", "material", "fit", "gender", "size"):
        val = wanted[key]
        if not val:
            continue
        subset = [s for s in pre_filtered if val.lower() in str((s.get("attributes") or {}).get(key) or "").lower()]
        if subset:
            pre_filtered = subset
            active_wanted[key] = val
        else:
            relaxed.append(f"{key}: {val}")

    # 5. Rank ---------------------------------------------------------------
    tracker.stage("ranking", "running")
    ranked, ranking_version = rank_snapshots(
        db,
        pre_filtered,
        parsed_dict,
        category_average=category_row.average_rating if category_row else None,
        category_criteria=category_row.scoring_criteria if category_row else None,
    )
    # synthetic provider result count for transparent source reporting
    results_count: dict[str, int] = dict(live_counts)
    results_count["demo_catalog"] = sum(1 for r in ranked if r.get("is_synthetic"))
    tracker.stage("ranking")

    # 6. Prepare: sidebar filters, facets, sort, paginate, summary ---------
    tracker.stage("preparing", "running")
    all_ranked = ranked
    facets = _build_facets(all_ranked, db)
    filtered = _apply_filters(all_ranked, filters)
    sorted_results = _sort_results(filtered, sort)
    total = len(sorted_results)
    page = max(1, int(page))
    page_size = max(1, min(48, int(page_size)))
    pages = max(1, math.ceil(total / page_size)) if total else 0
    start = (page - 1) * page_size
    page_items = sorted_results[start:start + page_size]

    cards = []
    product_map = {p.id: p for p in products}
    for item in page_items:
        product = product_map.get(item["id"]) or db.get(Product, item["id"])
        cards.append(product_to_card(item, product))

    sources = _source_summary(provider_results, results_count)
    summary = build_search_summary(parsed_obj, sorted_results, max_budget, mode, sources, relaxed)

    if record_history:
        db.add(SearchHistory(
            user_id=user_id, session_id=session_id, query_text=(query or parsed_obj.raw or "")[:500],
            parsed=parsed_dict, results_count=total, data_mode=mode,
        ))
    db.commit()
    tracker.stage("preparing")

    return {
        "query": query,
        "parsed": parsed_dict,
        "category": category_row.slug if category_row else parsed_dict.get("category"),
        "results": cards,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
        "sort": sort if sort in SORT_OPTIONS else "best",
        "sort_options": [{"value": k, "label": v} for k, v in SORT_OPTIONS.items()],
        "filters": filters,
        "applied_query_filters": active_wanted,
        "relaxed_filters": relaxed,
        "relaxed_note": _relax_note(parsed_obj, relaxed),
        "facets": facets,
        "summary": summary,
        "sources": sources,
        "data_mode": mode,
        "synthetic_notice": (
            "Demo Mode: all products, prices and reviews are clearly labelled synthetic data for testing."
            if mode == "demo" else
            ("Live Mode: only configured, authorised live providers are used." if mode == "live"
             else "Hybrid Mode: live data and demo data are shown together and labelled separately.")
        ),
        "ranking_version": ranking_version.version,
        "ranking_weights": ranking_version.weights,
        "budget": {"maximum": max_budget, "minimum": min_budget},
        "search_summary_meta": {
            "products_before_sidebar_filters": len(all_ranked),
            "sidebar_filters_active": bool(filters),
        },
        "took_ms": round((time.perf_counter() - started) * 1000, 1),
    }


def _to_float(value: Any) -> float | None:
    if value in (None, "", "undefined", "null"):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _apply_filters(results: list[dict[str, Any]], filters: dict[str, Any]) -> list[dict[str, Any]]:
    out = list(results)
    brands = _to_list(filters.get("brands"))
    if brands:
        out = [r for r in out if (r.get("brand") or "").lower() in brands]
    stores = _to_list(filters.get("stores"))
    if stores:
        out = [r for r in out if any(s in stores for s in _product_stores(r))]
    min_rating = _to_float(filters.get("min_rating"))
    if min_rating is not None:
        out = [r for r in out if (r.get("rating") or 0) >= min_rating]
    min_score = _to_float(filters.get("min_score"))
    if min_score is not None:
        out = [r for r in out if r["score"]["total_score"] >= min_score]
    min_discount = _to_float(filters.get("min_discount"))
    if min_discount is not None:
        def discount(r):
            price, mrp = r.get("price"), r.get("mrp")
            return ((mrp - price) / mrp * 100) if mrp and price and mrp > price else 0
        out = [r for r in out if discount(r) >= min_discount]
    if filters.get("in_stock") in (True, "true", "1", 1):
        out = [r for r in out if r.get("in_stock")]
    for key in ("colour", "size", "material", "fit"):
        val = filters.get(key)
        if val:
            out = [r for r in out if str(val).lower() in str((r.get("attributes") or {}).get(key) or "").lower()]
    feature_filter = _to_list(filters.get("features"))
    if feature_filter:
        def has_features(r):
            text = " ".join([r.get("name") or "", " ".join(r.get("features") or []), " ".join(r.get("tags") or [])]).lower()
            for feature in feature_filter:
                keywords = {
                    "wireless": ("wireless", "bluetooth", "tws"),
                    "active noise cancellation": ("anc", "noise cancel"),
                    "waterproof": ("waterproof", "ipx", "ip5", "ip6", "water resistant"),
                    "fast charging": ("fast charg", "65w", "45w", "33w", "watt", "gan", "22.5w", "20w", "18w", "25w", "67w", "70w"),
                    "strong bass": ("bass",),
                    "long battery life": ("battery", "playtime", "playback", "mah"),
                    "clear microphone": ("mic", "microphone", "calling", "enc"),
                    "low latency gaming": ("gaming", "latency"),
                }.get(feature, (feature.lower(),))
                if not any(k in text for k in keywords):
                    return False
            return True
        out = [r for r in out if has_features(r)]
    return out


def _to_list(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        return [v.strip().lower() for v in value.split(",") if v.strip()]
    if isinstance(value, (list, tuple, set)):
        return [str(v).strip().lower() for v in value if str(v).strip()]
    return []


def _product_stores(r: dict[str, Any]) -> list[str]:
    return [o.get("retailer", "").lower() for o in (r.get("offers") or [])]


def _sort_results(results: list[dict[str, Any]], sort: str) -> list[dict[str, Any]]:
    def price(r):
        return r.get("total_cost") if r.get("total_cost") is not None else float("inf")

    def discount(r):
        p, m = r.get("price"), r.get("mrp")
        return ((m - p) / m * 100) if m and p and m > p else 0

    if sort == "value":
        return sorted(results, key=lambda r: r["score"]["components"]["value_for_money"]["score"], reverse=True)
    if sort == "price_asc":
        return sorted(results, key=price)
    if sort == "price_desc":
        return sorted(results, key=price, reverse=True)
    if sort == "rating":
        return sorted(results, key=lambda r: r["score"].get("adjusted_rating") or 0, reverse=True)
    if sort == "most_reviewed":
        return sorted(results, key=lambda r: r.get("rating_count") or 0, reverse=True)
    if sort == "discount":
        return sorted(results, key=discount, reverse=True)
    if sort == "match":
        return sorted(results, key=lambda r: (r["score"]["components"]["requirement_match"]["score"], r["score"]["total_score"]), reverse=True)
    return sorted(results, key=lambda r: (r["score"]["total_score"], -(r.get("rating_count") or 0)), reverse=True)


def _build_facets(results: list[dict[str, Any]], db: Session) -> dict[str, Any]:
    brands: Counter[str] = Counter()
    stores: Counter[str] = Counter()
    colours: Counter[str] = Counter()
    sizes: Counter[str] = Counter()
    materials: Counter[str] = Counter()
    features: Counter[str] = Counter()
    prices: list[float] = []
    discounts: list[int] = []
    in_stock = 0
    for r in results:
        if r.get("brand"):
            brands[r["brand"]] += 1
        for o in r.get("offers") or []:
            if o.get("in_stock"):
                stores[o["retailer"]] += 1
        attrs = r.get("attributes") or {}
        if attrs.get("colour"):
            colours[str(attrs["colour"]).title()] += 1
        if attrs.get("size"):
            sizes[str(attrs["size"]).upper()] += 1
        if attrs.get("material"):
            materials[str(attrs["material"]).title()] += 1
        text = " ".join([r.get("name") or "", " ".join(r.get("features") or []), " ".join(r.get("tags") or [])]).lower()
        for feature, keywords in {
            "wireless": ("wireless", "bluetooth", "tws"),
            "active noise cancellation": ("anc", "noise cancel"),
            "waterproof": ("waterproof", "ipx", "ip5", "ip6", "water resistant"),
            "fast charging": ("fast charg", "65w", "45w", "33w", "watt", "gan", "25w", "67w", "70w", "22.5w", "20w", "18w"),
            "strong bass": ("bass",),
            "long battery life": ("battery", "playtime", "playback", "mah"),
            "clear microphone": ("mic", "microphone", "calling", "enc"),
            "low latency gaming": ("gaming", "latency"),
        }.items():
            if any(k in text for k in keywords):
                features[feature] += 1
        if r.get("total_cost") is not None:
            prices.append(float(r["total_cost"]))
        price, mrp = r.get("price"), r.get("mrp")
        if price and mrp and mrp > price:
            discounts.append(round((mrp - price) / mrp * 100))
        if r.get("in_stock"):
            in_stock += 1
    return {
        "brands": [{"name": k, "count": v} for k, v in brands.most_common()],
        "stores": [{"name": k, "count": v} for k, v in stores.most_common()],
        "colours": [{"name": k, "count": v} for k, v in colours.most_common()],
        "sizes": [{"name": k, "count": v} for k, v in sizes.most_common()],
        "materials": [{"name": k, "count": v} for k, v in materials.most_common()],
        "features": [{"name": k, "count": v} for k, v in features.most_common()],
        "price": {"min": min(prices) if prices else 0, "max": max(prices) if prices else 0},
        "rating": {"min": min((r.get("rating") or 0) for r in results) if results else 0, "max": 5},
        "score": {"max": 100},
        "discount": {"max": max(discounts) if discounts else 0},
        "in_stock": in_stock,
        "total": len(results),
    }


def build_search_summary(
    parsed: ParsedQuery,
    results: list[dict[str, Any]],
    max_budget: float | None,
    mode: str,
    sources: list[dict[str, Any]],
    relaxed: list[str],
) -> str:
    parts: list[str] = []
    category = parsed.category.replace("_", " ") if parsed.category else None
    req_bits: list[str] = []
    if category:
        req_bits.append(category)
    if parsed.brands:
        req_bits.append("from " + ", ".join(parsed.brands))
    if parsed.features:
        req_bits.append("with " + ", ".join(parsed.features))
    if parsed.use_case:
        req_bits.append(f"for {parsed.use_case}")
    if parsed.colour:
        req_bits.append(f"in {parsed.colour}")
    if parsed.gender:
        req_bits.append(f"for {parsed.gender}")
    if parsed.fit:
        req_bits.append(f"with {parsed.fit} fit")
    if max_budget:
        req_bits.append(f"under Rs {max_budget:,.0f}")
    req_text = " ".join(req_bits) if req_bits else "your query"
    if not results:
        if mode == "live" and not any(s.get("searched") for s in sources):
            return ("No live data providers are configured, so no live products can be searched. "
                    "Configure PRODUCT_FEED_URL or switch DATA_MODE to demo for sample data. No synthetic results were shown.")
        return f"No products matched {req_text}. Try widening the budget or removing a filter."
    top = max(results, key=lambda r: r["score"]["total_score"])
    parts.append(f"Found {len(results)} matching product(s) for {req_text}.")
    parts.append(
        f"Top pick: {top['name']} with a PickWise Score of {top['score']['total_score']:.0f}/100 "
        f"(evidence confidence: {top['score']['evidence_confidence'] * 100:.0f}%)."
    )
    if top.get("advantages"):
        parts.append("Key advantage: " + top["advantages"][0] + ".")
    ok_sources = [s for s in sources if s["status"] == "ok"]
    if ok_sources:
        parts.append("Sources searched: " + ", ".join(s["label"] for s in ok_sources) + ".")
    not_ok = [s for s in sources if s["status"] not in ("ok",) and s["configured"] is False]
    if not_ok:
        parts.append("Not configured: " + ", ".join(s["label"] for s in not_ok) + ".")
    if relaxed:
        parts.append("Relaxed filters: " + ", ".join(relaxed) + ".")
    if mode == "demo":
        parts.append("All results are synthetic demo data.")
    return " ".join(parts)


# ---------------------------------------------------------------------------
# Progressive search jobs
# ---------------------------------------------------------------------------

def create_search_job(db: Session, job_type: str, payload: dict[str, Any]) -> BackgroundJob:
    job = BackgroundJob(job_type=job_type, status="queued", progress=_empty_progress(), result={}, created_at=utcnow())
    job.result = {"payload": payload}
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def run_search_job(job_id: int, query: str, parsed: dict[str, Any], user_id: int | None, session_id: str | None, filters: dict[str, Any], sort: str, page: int, page_size: int) -> None:
    db = SessionLocal()
    try:
        job = db.get(BackgroundJob, job_id)
        if not job:
            return
        job.status = "running"
        job.started_at = utcnow()
        db.commit()
        tracker = JobTracker(db, job)
        result = run_search_pipeline(
            db, query, parsed, user_id=user_id, session_id=session_id, filters=filters, sort=sort,
            page=page, page_size=page_size, tracker=tracker, record_history=True,
        )
        job = db.get(BackgroundJob, job_id)
        job.status = "done"
        job.result = {"result": result}
        job.finished_at = utcnow()
        db.add(job)
        db.commit()
    except Exception as exc:  # noqa: BLE001 - job must report failure
        logger.exception("search job failed")
        db.rollback()
        try:
            job = db.get(BackgroundJob, job_id)
            if job:
                job.status = "failed"
                job.error = str(exc)[:1000]
                job.finished_at = utcnow()
                db.commit()
        except Exception:  # noqa: BLE001
            db.rollback()
    finally:
        db.close()


def start_search_job(db: Session, query: str, parsed_obj: ParsedQuery, user_id: int | None, session_id: str | None, filters: dict[str, Any], sort: str, page: int, page_size: int) -> BackgroundJob:
    registered = get_registry()
    active = registered.active_for_mode()
    job = BackgroundJob(
        job_type="search", status="queued", progress=_empty_progress(),
        result={"payload": {"query": query, "filters": filters, "sort": sort, "page": page}, "sources_planned": [p.name for p in active]},
        created_at=utcnow(),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    thread = threading.Thread(
        target=run_search_job,
        args=(job.id, query, parsed_obj.to_dict(), user_id, session_id, filters or {}, sort, page, page_size),
        daemon=True,
        name=f"search-job-{job.id}",
    )
    thread.start()
    return job


def job_to_dict(job: BackgroundJob) -> dict[str, Any]:
    result = None
    if job.status == "done" and isinstance(job.result, dict):
        result = job.result.get("result")
    return {
        "job_id": job.id,
        "status": job.status,
        "progress": job.progress,
        "error": job.error,
        "result": result,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
    }
