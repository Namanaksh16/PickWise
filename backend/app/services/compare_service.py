"""Product comparison: build grounded comparison data and recommendations."""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session, selectinload

from app.models import Product, RetailerOffer
from app.services.catalog import (
    build_snapshot,
    cheapest_offer,
    ensure_analysis,
    get_active_ranking_version,
    offer_to_dict,
    product_all_in_price,
    rank_snapshots,
    specs_dict,
)

MAX_COMPARE = 5


def load_products(db: Session, ids: list[int]) -> list[Product]:
    if not ids:
        return []
    products = (
        db.query(Product)
        .options(
            selectinload(Product.brand), selectinload(Product.category), selectinload(Product.specifications),
            selectinload(Product.reviews), selectinload(Product.offers).selectinload(RetailerOffer.retailer),
        )
        .filter(Product.id.in_(ids)).all()
    )
    by_id = {p.id: p for p in products}
    return [by_id[i] for i in ids if i in by_id]


def compare_products(db: Session, ids: list[int], parsed: dict[str, Any] | None = None) -> dict[str, Any]:
    unique_ids = list(dict.fromkeys(ids))[:MAX_COMPARE]
    products = load_products(db, unique_ids)
    if not products:
        return {"products": [], "rows": [], "recommendation": None, "summary": "No valid products selected.", "differences_only_rows": []}
    categories = {p.category_id for p in products}
    category = products[0].category
    snapshots = []
    analyses: dict[int, dict[str, Any]] = {}
    for p in products:
        analysis = ensure_analysis(db, p)
        analyses[p.id] = analysis
        snapshots.append(build_snapshot(p, analysis))
    ranked, version = rank_snapshots(
        db, snapshots, parsed, category_average=category.average_rating if category and len(categories) == 1 else None,
        category_criteria=category.scoring_criteria if category and len(categories) == 1 else None, persist=False,
    )
    ranked_by_id = {r["id"]: r for r in ranked}
    # preserve user order
    ordered = [ranked_by_id[p.id] for p in products if p.id in ranked_by_id]

    items = []
    for item in ordered:
        p = next(pr for pr in products if pr.id == item["id"])
        offer = cheapest_offer(p)
        offers = sorted([offer_to_dict(o) for o in p.offers], key=lambda o: (not o["in_stock"], o["total_cost"]))
        analysis = analyses[p.id]
        aspects = analysis.get("aspects") or {}
        items.append({
            "id": p.id, "slug": p.slug, "name": p.name, "brand": p.brand.name if p.brand else None,
            "category": p.category.name if p.category else None, "category_slug": p.category.slug if p.category else None,
            "image_url": p.image_url, "is_synthetic": p.is_synthetic,
            "price": item["price"], "total_cost": item["total_cost"], "mrp": item["mrp"],
            "discount_pct": round((item["mrp"] - item["price"]) / item["mrp"] * 100) if item.get("mrp") and item.get("price") and item["mrp"] > item["price"] else None,
            "pickwise_score": item["score"]["total_score"],
            "evidence_confidence": item["score"]["evidence_confidence"],
            "components": {k: v["score"] for k, v in item["score"]["components"].items()},
            "component_details": item["score"]["components"],
            "adjusted_rating": item["score"]["adjusted_rating"],
            "rating": item["rating"], "rating_count": item["rating_count"],
            "advantages": item.get("advantages", []), "disadvantage": item.get("disadvantage"),
            "pros": analysis.get("pros", [])[:3], "cons": analysis.get("cons", [])[:3],
            "positive_ratio": analysis.get("positive_ratio"), "trust_level": analysis.get("trust_level"),
            "review_confidence": analysis.get("trust_level", "insufficient_data"),
            "reviews_analyzed": analysis.get("reviews_analyzed", 0),
            "aspects": {k: {"label": v["label"], "score": v["score"], "mentions": v["mentions"]} for k, v in aspects.items()},
            "specs": specs_dict(p), "features": p.features, "attributes": p.attributes,
            "warranty": (offer.warranty if offer else None) or _common_offer_value(offers, "warranty"),
            "return_policy": (offer.return_policy if offer else None) or _common_offer_value(offers, "return_policy"),
            "stores": [{"name": o["retailer"], "price": o["price"], "total_cost": o["total_cost"], "in_stock": o["in_stock"], "url": o["url"], "shipping_cost": o["shipping_cost"], "delivery_estimate": o["delivery_estimate"], "last_checked_at": o["last_checked_at"]} for o in offers],
            "badges": item.get("badges", []),
            "value_for_money": item["score"]["components"]["value_for_money"]["score"],
            "reliability": item["score"]["components"]["reliability"]["score"],
            "in_stock": item.get("in_stock", True),
        })

    # Build comparison rows; mark best value in each comparable row
    rows: list[dict[str, Any]] = []

    def add_row(key: str, label: str, values: list[Any], best_index: int | None = None, lower_is_better: bool = False) -> None:
        rows.append({"key": key, "label": label, "values": values, "best_index": best_index, "lower_is_better": lower_is_better})

    def numeric_row(key: str, label: str, getter, lower_is_better: bool = False) -> None:
        vals = [getter(i) for i in items]
        numeric = [(v, idx) for idx, v in enumerate(vals) if isinstance(v, (int, float)) and v is not None]
        best_idx = None
        if len(numeric) >= 2 and len({v for v, _ in numeric}) > 1:
            best_idx = (min if lower_is_better else max)(numeric, key=lambda x: x[0])[1]
        add_row(key, label, vals, best_idx, lower_is_better)

    def best_of(values: list[float | None], lower_is_better: bool = False) -> int | None:
        numeric = [(v, idx) for idx, v in enumerate(values) if v is not None]
        if len(numeric) < 2 or len({v for v, _ in numeric}) < 2:
            return None
        return (min if lower_is_better else max)(numeric, key=lambda x: x[0])[1]

    prices = [i["total_cost"] for i in items]
    ratings = [i["rating"] for i in items]
    scores = [i["pickwise_score"] for i in items]
    evidence = [i["evidence_confidence"] for i in items]
    values = [i["value_for_money"] for i in items]
    reliability = [i["reliability"] for i in items]
    sentiment = [i["positive_ratio"] for i in items]
    add_row("price", "Total price (incl. shipping)", prices, best_of(prices, lower_is_better=True), True)
    add_row("rating", "Customer rating", ratings, best_of(ratings))
    add_row("pickwise_score", "PickWise Score", scores, best_of(scores))
    add_row("evidence", "Evidence confidence", [f"{v * 100:.0f}%" for v in evidence], best_of(evidence))
    add_row("value", "Value for money", [f"{v * 100:.0f}/100" for v in values], best_of(values))
    add_row("reliability", "Reliability", [f"{v * 100:.0f}/100" for v in reliability], best_of(reliability))
    add_row("sentiment", "Positive review sentiment", [f"{v * 100:.0f}%" if v is not None else "No data" for v in sentiment], best_of(sentiment))
    add_row("review_confidence", "Review confidence", [i["review_confidence"].replace("_", " ").title() for i in items])
    add_row("advantages", "Key advantages", [i["advantages"] for i in items])
    add_row("disadvantage", "Main disadvantage", [i["disadvantage"] or "Not reported" for i in items])
    add_row("warranty", "Warranty", [i["warranty"] or "Not stated" for i in items])
    add_row("return_policy", "Return policy", [i["return_policy"] or "Not stated" for i in items])
    add_row("stores", "Available stores", [i["stores"] for i in items])

    aspect_keys: list[str] = []
    for i in items:
        for k in i["aspects"]:
            if k not in aspect_keys:
                aspect_keys.append(k)
    for k in aspect_keys:
        label = next((i["aspects"][k]["label"] for i in items if k in i["aspects"]), k.replace("_", " ").title())
        vals = []
        numeric = []
        for idx, i in enumerate(items):
            a = i["aspects"].get(k)
            if a and a.get("mentions", 0) > 0:
                vals.append(f"{a['score']:.1f}/10 ({a['mentions']} mentions)")
                numeric.append((a["score"], idx))
            else:
                vals.append("No evidence")
        best_idx = max(numeric, key=lambda x: x[0])[1] if len(numeric) >= 2 and len({v for v, _ in numeric}) > 1 else None
        add_row(f"aspect_{k}", label, vals, best_idx)

    spec_keys: list[str] = []
    for i in items:
        for k in i["specs"]:
            if k not in spec_keys:
                spec_keys.append(k)
    for k in spec_keys:
        add_row(f"spec_{k}", k, [i["specs"].get(k, "—") for i in items])

    # Keep numeric columns compare-friendly: use numeric values for rating/price/score? already numeric.
    differences = [r for r in rows if len({repr(v) for v in r["values"]}) > 1]

    recommendation = build_comparison_recommendation(items, parsed)
    summary = build_comparison_summary(items, recommendation, parsed)
    return {
        "products": items,
        "rows": rows,
        "differences_only_rows": differences,
        "recommendation": recommendation,
        "summary": summary,
        "ranking_version": version.version,
        "data_mode": "mixed" if len({i["is_synthetic"] for i in items}) > 1 else ("demo" if items[0]["is_synthetic"] else "live"),
    }


def _common_offer_value(offers: list[dict[str, Any]], key: str) -> str | None:
    for o in offers:
        if o.get(key):
            return o[key]
    return None


def build_comparison_recommendation(items: list[dict[str, Any]], parsed: dict[str, Any] | None) -> dict[str, Any]:
    if not items:
        return {}
    best_overall = max(items, key=lambda i: i["pickwise_score"])
    priced = [i for i in items if i["price"] is not None]
    best_budget = min(priced, key=lambda i: i["price"]) if priced else None
    priciest = max(priced, key=lambda i: i["price"]) if priced else None
    best_premium = None
    if priciest:
        premium_pool = [i for i in priced if i["price"] >= (max(i["price"] for i in priced) + min(i["price"] for i in priced)) / 2] or [priciest]
        best_premium = max(premium_pool, key=lambda i: i["pickwise_score"])

    matched = None
    if parsed:
        req = (parsed.get("features") or []) + ([parsed.get("use_case")] if parsed.get("use_case") else [])
        if req:
            matched = max(items, key=lambda i: i["component_details"]["requirement_match"]["score"])
    if not matched:
        matched = best_overall

    def reason(item: dict[str, Any], kind: str) -> str:
        if kind == "overall":
            return f"Highest PickWise Score ({item['pickwise_score']:.0f}/100) with {item['evidence_confidence'] * 100:.0f}% evidence confidence."
        if kind == "budget":
            return f"Lowest total price (Rs {item['total_cost']:,.0f}) among the compared products."
        if kind == "premium":
            return f"Best score ({item['pickwise_score']:.0f}/100) in the upper price range (Rs {item['total_cost']:,.0f})."
        return f"Best match for your stated requirements (requirement match {item['component_details']['requirement_match']['score'] * 100:.0f}/100)."

    return {
        "best_overall": {"product_id": best_overall["id"], "name": best_overall["name"], "reason": reason(best_overall, "overall")},
        "best_budget": {"product_id": best_budget["id"], "name": best_budget["name"], "reason": reason(best_budget, "budget")} if best_budget else None,
        "best_premium": {"product_id": best_premium["id"], "name": best_premium["name"], "reason": reason(best_premium, "premium")} if best_premium else None,
        "best_for_requirements": {"product_id": matched["id"], "name": matched["name"], "reason": reason(matched, "requirements")},
    }


def build_comparison_summary(items: list[dict[str, Any]], rec: dict[str, Any], parsed: dict[str, Any] | None) -> str:
    if not items or not rec:
        return "Add at least two products to compare."
    bo = rec["best_overall"]
    parts = [
        f"Compared {len(items)} products. Best overall: {bo['name']} - {bo['reason']}"
    ]
    if rec.get("best_budget") and rec["best_budget"]["product_id"] != bo["product_id"]:
        parts.append(f"Budget choice: {rec['best_budget']['name']} ({rec['best_budget']['reason']})")
    if rec.get("best_premium") and rec["best_premium"]["product_id"] not in (bo["product_id"], (rec.get("best_budget") or {}).get("product_id")):
        parts.append(f"Premium choice: {rec['best_premium']['name']} ({rec['best_premium']['reason']})")
    matched = rec.get("best_for_requirements")
    if matched and matched["product_id"] != bo["product_id"]:
        parts.append(f"Best fit for your requirements: {matched['name']} ({matched['reason']})")
    if any(i["is_synthetic"] for i in items):
        parts.append("Some or all compared products are synthetic demo data.")
    return " ".join(parts)
