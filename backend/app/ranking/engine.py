"""Transparent PickWise Score ranking engine.

Every component score is normalised to 0..1, weighted and reported with a reason
and an evidence flag. Missing data gets a neutral component value and lowers the
evidence confidence instead of being treated as positive evidence.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any

from .config import COMPONENT_LABELS, DEFAULT_PARAMS, DEFAULT_WEIGHTS

QUALITY_COMPLAINT_WORDS = (
    "break", "broke", "broken", "stopped working", "dead", "not working", "defect", "faulty", "heating", "overheat",
    "shrink", "faded", "tore", "torn", "tear", "stitching", "peel", "crack", "warranty", "durab", "cheap plastic",
    "loose", "rust", "swollen",
)

_FEATURE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "strong bass": ("bass", "punchy", "thump", "subwoofer", "low end"),
    "long battery life": ("battery", "backup", "playtime", "playtime", "hours", "mah"),
    "clear microphone": ("mic", "microphone", "call", "enc", "voice"),
    "active noise cancellation": ("anc", "noise cancel", "noise-cancel", "hybrid anc"),
    "low latency gaming": ("gaming", "latency", "low latency", "game mode", "bgmi", "pubg"),
    "waterproof": ("waterproof", "water resistant", "ipx", "ip67", "ip68", "sweat"),
    "fast charging": ("fast charg", "quick charge", "65w", "45w", "33w", "65 w", "watt", "gan"),
    "wireless": ("wireless", "bluetooth", "tws"),
    "lightweight": ("lightweight", "light weight", "grams", "gm"),
    "comfortable": ("comfort", "ergonomic", "soft", "cushion", "memory foam"),
    "portable": ("portable", "compact", "pocket", "travel", "foldable"),
}

_USE_CASE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "calling": ("clear microphone", "noise cancellation"),
    "gaming": ("low latency gaming",),
    "music": ("strong bass",),
    "travelling": ("portable", "long battery life"),
    "coding": ("long battery life", "comfortable"),
    "running": ("waterproof", "lightweight", "comfortable"),
    "summer": ("cotton", "lightweight"),
    "outdoor": ("waterproof",),
    "study": ("long battery life",),
}


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def bayesian_rating(rating: float | None, rating_count: int, category_average: float, m: float = 25) -> float | None:
    """Bayesian adjusted rating: (v/(v+m))*R + (m/(v+m))*C."""
    if rating is None or rating_count <= 0:
        return None
    v = float(rating_count)
    c = category_average if category_average else 4.2
    return (v / (v + m)) * rating + (m / (v + m)) * c


def _product_text(product: dict[str, Any]) -> str:
    parts = [
        product.get("name") or "",
        product.get("brand") or "",
        product.get("description") or "",
        " ".join(product.get("features") or []),
        " ".join(product.get("tags") or []),
        " ".join(product.get("use_cases") or []),
        " ".join(f"{k} {v}" for k, v in (product.get("attributes") or {}).items()),
        " ".join(f"{k} {v}" for k, v in (product.get("specs") or {}).items()),
    ]
    return " ".join(parts).lower()


def match_requirements(product: dict[str, Any], parsed: dict[str, Any] | None, semantic_score: float = 0.0, neutral: float = 0.5) -> tuple[float, bool, list[str], list[str]]:
    """Return (score 0..1, evidence_available, matched, missed)."""
    parsed = parsed or {}
    features = parsed.get("features") or []
    matched: list[str] = []
    missed: list[str] = []
    has_requirement = False
    score = 0.0
    weight_total = 0.0

    text = _product_text(product)
    product_features = [f.lower() for f in (product.get("features") or [])] + [t.lower() for t in (product.get("tags") or [])]

    if features:
        has_requirement = True
        hit = 0
        for feature in features:
            keywords = _FEATURE_KEYWORDS.get(feature, (feature.lower(),))
            if any(k in text for k in keywords):
                hit += 1
                matched.append(feature)
            else:
                missed.append(feature)
        feature_score = hit / len(features)
        score += feature_score * 0.6
        weight_total += 0.6

    use_case = parsed.get("use_case")
    if use_case:
        has_requirement = True
        hints = _USE_CASE_KEYWORDS.get(use_case, ())
        use_cases = [u.lower() for u in (product.get("use_cases") or [])]
        related_features = set(features)
        hint_hits = [h for h in hints if h in related_features or any(k in text for k in _FEATURE_KEYWORDS.get(h, (h,)))]
        if use_case.lower() in use_cases or hint_hits or use_case.lower() in text:
            score += 0.2
            matched.append(f"use case: {use_case}")
        else:
            missed.append(f"use case: {use_case}")
        weight_total += 0.2

    attrs = parsed.get("attributes") or {}
    for key in ("colour", "material", "fit", "gender", "size"):
        wanted = parsed.get(key)
        if not wanted:
            continue
        has_requirement = True
        weight_total += 0.25
        actual = str((product.get("attributes") or {}).get(key) or "").lower()
        wanted_low = str(wanted).lower()
        if actual and (wanted_low in actual or actual in wanted_low):
            score += 0.25
            matched.append(f"{key}: {wanted}")
        else:
            missed.append(f"{key}: {wanted}")

    brands = [b.lower() for b in (parsed.get("brands") or [])]
    if brands:
        has_requirement = True
        weight_total += 0.5
        if (product.get("brand") or "").lower() in brands:
            score += 0.5
            matched.append(f"brand: {product.get('brand')}")
        else:
            missed.append(f"brand: {' / '.join(parsed.get('brands'))}")

    keywords = parsed.get("keywords") or []
    if keywords:
        has_requirement = True
        weight_total += 0.2
        hits = sum(1 for k in keywords if k.lower() in text)
        keyword_score = hits / len(keywords)
        score += keyword_score * 0.2
        if hits:
            matched.append("keywords: " + ", ".join(k for k in keywords if k.lower() in text))

    if semantic_score > 0:
        weight_total += 0.05
        score += clamp(semantic_score) * 0.05

    if not has_requirement:
        return neutral, False, [], []
    if weight_total <= 0:
        return neutral, False, matched, missed
    # normalise: score accumulated was relative to weight_total
    final = clamp(score / weight_total)
    return round(final, 4), True, matched, missed


def score_product(
    product: dict[str, Any],
    parsed: dict[str, Any] | None,
    context: dict[str, Any],
    weights: dict[str, float] | None = None,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Score one product snapshot.

    `context` needs: category_average_rating, category_median_price, semantic_score (optional).
    """
    weights = {**DEFAULT_WEIGHTS, **(weights or {})}
    params = {**DEFAULT_PARAMS, **(params or {})}
    neutral = float(params["neutral_missing"])
    trust_weights = params.get("trust_weights") or DEFAULT_PARAMS["trust_weights"]

    price = product.get("total_cost") if product.get("total_cost") is not None else product.get("price")
    rating = product.get("rating")
    rating_count = int(product.get("rating_count") or 0)
    category_avg = float(context.get("category_average_rating") or 4.2)
    analysis = product.get("analysis") or None

    components: dict[str, dict[str, Any]] = {}

    # 1. Adjusted rating (Bayesian)
    m = float(params["min_confidence_m"])
    adjusted = bayesian_rating(rating, rating_count, category_avg, m)
    if adjusted is not None:
        s = clamp(adjusted / 5.0)
        reason = f"Bayesian adjusted rating {adjusted:.2f}/5 from {rating_count:,} ratings (category average {category_avg:.1f})"
        components["adjusted_rating"] = {"score": round(s, 4), "reason": reason, "evidence": True}
    else:
        components["adjusted_rating"] = {
            "score": neutral, "reason": "No rating data available; neutral value used", "evidence": False,
        }

    # 2. Review quantity and confidence
    if rating_count > 0:
        q = clamp(math.log1p(rating_count) / math.log1p(float(params["review_count_scale"])))
        analyzable = int((analysis or {}).get("reviews_analyzed") or 0)
        if analyzable >= 5:
            q = clamp(q * 1.0)
        components["review_quantity"] = {
            "score": round(q, 4),
            "reason": f"{rating_count:,} ratings (log-scaled); {analyzable} review texts analysed",
            "evidence": True,
        }
    else:
        components["review_quantity"] = {
            "score": neutral, "reason": "No rating count available; neutral value used", "evidence": False,
        }

    # 3. Review sentiment
    pos_ratio = None
    if analysis and analysis.get("positive_ratio") is not None and int(analysis.get("reviews_analyzed") or 0) > 0:
        pos_ratio = float(analysis["positive_ratio"])
        n = int(analysis["reviews_analyzed"])
        shrink = min(1.0, n / 10.0)  # small samples shrink toward neutral
        s = neutral + (pos_ratio - neutral) * shrink
        components["review_sentiment"] = {
            "score": round(clamp(s), 4),
            "reason": f"{pos_ratio * 100:.0f}% positive sentiment from {n} analysed reviews",
            "evidence": True,
        }
    else:
        components["review_sentiment"] = {
            "score": neutral, "reason": "No analysable review text; neutral value used", "evidence": False,
        }

    # 4. Value for money
    median_price = context.get("category_median_price")
    if adjusted is not None and price and median_price:
        rel_quality = adjusted / category_avg if category_avg else 1.0
        rel_price = float(price) / float(median_price)
        ratio = rel_quality / max(rel_price, 0.25)
        s = clamp(ratio / float(params["price_ratio_cap"]))
        components["value_for_money"] = {
            "score": round(s, 4),
            "reason": f"Rs {float(price):,.0f} vs category median Rs {float(median_price):,.0f} with adjusted rating {adjusted:.2f}/5",
            "evidence": True,
        }
    else:
        components["value_for_money"] = {
            "score": neutral, "reason": "Price or rating data missing; neutral value used", "evidence": False,
        }

    # 5. User requirement match
    req_score, req_evidence, matched, missed = match_requirements(
        product, parsed, semantic_score=float(context.get("semantic_score") or 0.0), neutral=neutral
    )
    req_reason = "No specific requirements in the query; neutral value used"
    if req_evidence:
        bits = []
        if matched:
            bits.append("matches " + ", ".join(matched[:4]))
        if missed:
            bits.append("does not match " + ", ".join(missed[:4]))
        req_reason = "; ".join(bits) if bits else "Partial match with requirements"
    components["requirement_match"] = {
        "score": round(req_score, 4), "reason": req_reason, "evidence": req_evidence,
        "matched": matched, "missed": missed,
    }

    # 6. Reliability (review trust + quality complaints)
    if analysis and int(analysis.get("reviews_analyzed") or 0) >= 3:
        trust = analysis.get("trust_level") or "insufficient_data"
        tw = float(trust_weights.get(trust, 0.0))
        cons = analysis.get("cons") or []
        complaints = analysis.get("complaints") or []
        total_neg = max(1, len(cons))
        quality_hits = sum(1 for c in complaints if any(w in str(c.get("text", c)).lower() for w in QUALITY_COMPLAINT_WORDS))
        quality_ratio = clamp(quality_hits / total_neg)
        s = clamp(0.55 + 0.35 * tw - float(params["complaint_penalty"]) * quality_ratio)
        components["reliability"] = {
            "score": round(s, 4),
            "reason": f"Review trust: {trust.replace('_', ' ')}; {quality_hits} repeated quality complaint(s) reported",
            "evidence": True,
        }
    else:
        components["reliability"] = {
            "score": neutral, "reason": "Not enough review evidence; neutral value used", "evidence": False,
        }

    # 7. Expert assessment (only when documented expert evidence exists)
    expert = product.get("expert_score")
    if expert is not None:
        components["expert_assessment"] = {
            "score": round(clamp(float(expert)), 4),
            "reason": f"Expert assessment from {product.get('expert_source') or 'indexed expert reviews'}",
            "evidence": True,
        }
    else:
        components["expert_assessment"] = {
            "score": neutral, "reason": "No expert review evidence indexed; neutral value used", "evidence": False,
        }

    total_weight = sum(weights.get(k, 0.0) for k in components) or 1.0
    weighted = 0.0
    evidence_conf = 0.0
    for key, comp in components.items():
        w = weights.get(key, 0.0)
        contribution = w * comp["score"]
        weighted += contribution
        evidence_conf += w * (1.0 if comp["evidence"] else 0.0)
        comp["weight"] = round(w, 4)
        comp["weight_pct"] = round(w / total_weight * 100, 1)
        comp["contribution"] = round(contribution / total_weight * 100, 2)
        comp["label"] = COMPONENT_LABELS[key]

    total_score = round(weighted / total_weight * 100, 1)
    result = {
        "total_score": total_score,
        "components": components,
        "evidence_confidence": round(evidence_conf / total_weight, 2),
        "adjusted_rating": round(adjusted, 2) if adjusted is not None else None,
        "matched_requirements": matched,
        "missed_requirements": missed,
        "explanation": {
            "summary": _explanation_summary(total_score, components, result_confidence(evidence_conf / total_weight)),
            "matched_requirements": matched,
            "missed_requirements": missed,
            "missing_evidence": [k for k, c in components.items() if not c["evidence"]],
            "weights": {k: round(v, 4) for k, v in weights.items()},
            "params": params,
            "category_criteria": context.get("category_criteria") or [],
        },
    }
    return result


def result_confidence(evidence_conf: float) -> str:
    if evidence_conf >= 0.8:
        return "high"
    if evidence_conf >= 0.55:
        return "moderate"
    if evidence_conf > 0:
        return "limited"
    return "insufficient"


def _explanation_summary(total: float, components: dict[str, dict[str, Any]], confidence: str) -> str:
    best = sorted(components.items(), key=lambda kv: kv[1]["score"] * kv[1]["weight"], reverse=True)[:2]
    weak = sorted(components.items(), key=lambda kv: kv[1]["score"], reverse=True)[-1:]
    best_txt = " and ".join(f"{c['label'].lower()} ({c['score'] * 100:.0f}/100)" for _, c in best)
    weak_txt = f" Weakest area: {weak[0][1]['label'].lower()} ({weak[0][1]['score'] * 100:.0f}/100)." if weak else ""
    if not any(c["evidence"] for c in components.values()):
        return "No usable evidence was available for this product."
    return f"PickWise Score {total:.1f}/100 (evidence confidence: {confidence}). Strongest areas: {best_txt}.{weak_txt}"


def build_suggestion(product: dict[str, Any], scored: dict[str, Any], parsed: dict[str, Any] | None) -> tuple[str, list[str], list[str]]:
    """Return (recommendation reason, top advantages, top disadvantage)."""
    analysis = product.get("analysis") or {}
    advantages: list[str] = [p.get("text") if isinstance(p, dict) else str(p) for p in (analysis.get("pros") or [])][:2]
    cons = [c.get("text") if isinstance(c, dict) else str(c) for c in (analysis.get("cons") or [])]
    disadvantage = cons[0] if cons else None

    components = scored["components"]
    if not advantages:
        # derive from deterministic score evidence, no fabrication
        if components["adjusted_rating"]["evidence"]:
            advantages.append(f"Customer rating {product.get('rating')}/5 from {product.get('rating_count', 0):,} ratings")
        if components["value_for_money"]["evidence"] and components["value_for_money"]["score"] >= 0.55:
            advantages.append(f"Good value at Rs {float(product.get('price') or 0):,.0f}")
        if product.get("features"):
            advantages.append(str(product["features"][0]))
    reasons: list[str] = []
    total = scored["total_score"]
    if total >= 75:
        reasons.append(f"Top-ranked match with a PickWise Score of {total:.0f}/100")
    elif total >= 60:
        reasons.append(f"Solid match with a PickWise Score of {total:.0f}/100")
    else:
        reasons.append(f"Available option with a PickWise Score of {total:.0f}/100")
    matched = scored.get("matched_requirements") or []
    if matched:
        reasons.append("fits " + ", ".join(matched[:3]))
    if components["value_for_money"]["evidence"] and components["value_for_money"]["score"] >= 0.6:
        reasons.append("priced well against similar products")
    if parsed and parsed.get("maximum_price") and product.get("price") is not None:
        reasons.append(f"within your Rs {float(parsed['maximum_price']):,.0f} budget")
    if components["reliability"]["evidence"] and components["reliability"]["score"] >= 0.7:
        reasons.append("reviews show few quality complaints")
    reason_text = "; ".join(reasons[:3])
    reason_text = reason_text[0].upper() + reason_text[1:] if reason_text else reason_text
    return reason_text, advantages[:2], disadvantage


def assign_badges(results: list[dict[str, Any]], parsed: dict[str, Any] | None, params: dict[str, Any] | None = None) -> None:
    """Attach evidence-based badges in place. Only badges justified by data are added."""
    params = {**DEFAULT_PARAMS, **(params or {})}
    if not results:
        return
    for r in results:
        r.setdefault("badges", [])
    min_results = int(params.get("badge_min_results") or 3)
    gap = float(params.get("badge_score_gap") or 15.0)
    ranked = sorted(results, key=lambda r: r["score"]["total_score"], reverse=True)
    top = ranked[0]

    def add(r: dict[str, Any], badge: str) -> None:
        if badge not in r["badges"]:
            r["badges"].append(badge)

    add(top, "Best Overall")
    if len(ranked) < min_results:
        return
    threshold = top["score"]["total_score"] - gap
    credible = [r for r in ranked if r["score"]["total_score"] >= threshold and r.get("in_stock", True)]
    if len(credible) < 2:
        credible = [r for r in ranked if r.get("in_stock", True)] or ranked

    # Best Budget: cheapest credible option
    priced = [r for r in credible if r.get("price") is not None]
    if priced:
        add(min(priced, key=lambda r: float(r["price"])), "Best Budget")

    # Best Premium: highest score among the most expensive quarter
    priced_all = sorted([r for r in ranked if r.get("price") is not None], key=lambda r: float(r["price"]))
    if len(priced_all) >= min_results:
        premium_pool = priced_all[-max(1, len(priced_all) // 4):]
        add(max(premium_pool, key=lambda r: r["score"]["total_score"]), "Best Premium")

    # Best Value: highest value-for-money component among credible options
    vfm_pool = [r for r in credible if r["score"]["components"]["value_for_money"]["evidence"]]
    if vfm_pool:
        best_vfm = max(vfm_pool, key=lambda r: r["score"]["components"]["value_for_money"]["score"])
        if best_vfm["score"]["components"]["value_for_money"]["score"] >= 0.5:
            add(best_vfm, "Best Value")

    # Feature badges need aspect evidence from analysed reviews
    aspect_badges = {
        "best for gaming": ("latency", "gaming"),
        "best for calling": ("microphone", "mic"),
        "best battery life": ("battery",),
        "most comfortable": ("comfort",),
    }
    for badge, aspect_keys in aspect_badges.items():
        candidates = []
        for r in credible:
            aspects = (r.get("analysis") or {}).get("aspects") or {}
            for key in aspect_keys:
                a = aspects.get(key)
                if a and a.get("mentions", 0) >= 2 and (parsed or {}).get("use_case") in (None, badge.split()[-1]):
                    candidates.append((a.get("score", 0), r))
                    break
        if candidates:
            best_score, best_r = max(candidates, key=lambda x: x[0])
            if best_score >= 6.0:
                add(best_r, badge.capitalize())


def rank_products(
    products: list[dict[str, Any]],
    parsed: dict[str, Any] | None,
    context: dict[str, Any],
    weights: dict[str, float] | None = None,
    params: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Score, sort and decorate products. Returns enriched result dicts."""
    results: list[dict[str, Any]] = []
    for product in products:
        scored = score_product(product, parsed, context, weights, params)
        product["score"] = scored
        reason, advantages, disadvantage = build_suggestion(product, scored, parsed)
        product["recommendation_reason"] = reason
        product["advantages"] = advantages
        product["disadvantage"] = disadvantage
        product["score"]["explanation"]["recommendation_reason"] = reason
        results.append(product)
    assign_badges(results, parsed, params)
    results.sort(key=lambda r: (r["score"]["total_score"], -(r.get("rating_count") or 0)), reverse=True)
    return results


def hash_score_input(product: dict[str, Any], parsed: dict[str, Any] | None, weights: dict[str, float]) -> str:
    payload = {
        "id": product.get("id"),
        "price": product.get("price"),
        "rating": product.get("rating"),
        "rating_count": product.get("rating_count"),
        "features": product.get("features"),
        "analysis": (product.get("analysis") or {}).get("analysis_timestamp"),
        "parsed": {k: v for k, v in (parsed or {}).items() if k in ("features", "maximum_price", "category", "brands", "use_case", "colour", "material", "fit", "gender", "size", "keywords")},
        "weights": weights,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
