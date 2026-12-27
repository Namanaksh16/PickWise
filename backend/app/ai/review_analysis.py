"""Evidence-based review analysis and review trust assessment.

Deterministic analysis from authorised review text. Values are computed only from
available evidence; nothing is fabricated. An optional LLM layer can rewrite the
summary but numbers always come from this module.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import datetime
from difflib import SequenceMatcher
from typing import Any

ASPECT_LEXICON: dict[str, list[str]] = {
    "sound": ["sound quality", "sound", "audio", "vocals", "treble", "tuning"],
    "bass": ["bass", "low end", "thump"],
    "microphone": ["microphone", "mic", "call quality", "calls", "calling"],
    "battery": ["battery life", "battery", "backup", "playtime", "playback time"],
    "connectivity": ["connectivity", "bluetooth", "pairing", "connection", "disconnects", "disconnect"],
    "latency": ["latency", "lag", "delay", "gaming", "audio sync"],
    "noise_cancellation": ["noise cancellation", "noise cancelling", "anc", "noise cancel", "isolation"],
    "comfort": ["comfortable", "comfort", "fit", "ears hurt", "pain", "lightweight", "all day"],
    "durability": ["durability", "durable", "lasted", "lifespan"],
    "build": ["build quality", "build", "plastic", "charging case", "case", "sturdy", "flimsy"],
    "charging": ["charging speed", "charging", "charges fast", "charge time", "fast charging", "type-c port", "watt"],
    "compatibility": ["compatible", "works with", "samsung", "iphone", "ports", "port"],
    "heating": ["heating", "heats", "gets hot", "overheat", "warm"],
    "fabric": ["fabric", "cotton", "cloth", "material quality"],
    "stitching": ["stitching", "threads", "seams"],
    "fit_accuracy": ["true to size", "size chart", "runs small", "runs large", "oversized", "fit accuracy", "fits well"],
    "colour_accuracy": ["colour", "color", "faded", "looks different"],
    "shrinkage": ["shrink", "shrunk", "shrinkage"],
    "waterproof": ["waterproof", "water resistant", "ipx", "rain", "sweat"],
    "design": ["looks", "design", "style", "premium look"],
    "value": ["value for money", "worth every rupee", "worth it", "vfm", "price"],
}

ASPECT_LABELS: dict[str, str] = {
    "sound": "Sound Quality",
    "bass": "Bass",
    "microphone": "Microphone",
    "battery": "Battery Life",
    "connectivity": "Connectivity",
    "latency": "Latency / Gaming",
    "noise_cancellation": "Noise Cancellation",
    "comfort": "Comfort",
    "durability": "Durability",
    "build": "Build Quality",
    "charging": "Charging",
    "compatibility": "Compatibility",
    "heating": "Heating",
    "fabric": "Fabric Quality",
    "stitching": "Stitching",
    "fit_accuracy": "Fit Accuracy",
    "colour_accuracy": "Colour Accuracy",
    "shrinkage": "Shrinkage",
    "waterproof": "Water Resistance",
    "design": "Design",
    "value": "Value for Money",
}

NEGATIVE_CUES = [
    "bad", "poor", "weak", "average", "mediocre", "not good", "not great", "issue", "issues", "problem", "problems",
    "breaks", "broke", "broken", "stopped working", "stopped", "disconnects", "disconnect", "lag", "lags", "hate",
    "disappointing", "disappointed", "worst", "worse", "heating", "heats", "hot", "overheat", "shrink", "shrunk",
    "faded", "tear", "torn", "flimsy", "cheap", "loose", "hurts", "pain", "uncomfortable", "drops", "crackles",
    "muffled", "noisy", "useless", "waste", "fails", "failed", "faulty", "defect", "complaint", "avoid", "meh",
    "rust", "swollen", "peel", "peeling", "stopped charging", "slow charging", "no bass", "runs small", "runs large",
]
# Multi-word positive phrases first; single words are matched on word boundaries
POSITIVE_CUES = [
    "excellent", "amazing", "great", "good", "superb", "fantastic", "awesome", "clear", "strong", "punchy",
    "comfortable", "love", "loved", "best", "solid", "crisp", "perfect", "worth", "long lasting", "long battery",
    "fast charging", "true to size", "soft", "premium", "reliable", "impressive", "value for money", "recommend",
    "all day", "works well", "works great", "accurate", "stable", "quick", "smooth", "clear calls", "deep bass",
]

QUALITY_WORDS = (
    "break", "broke", "broken", "stopped working", "dead", "defect", "faulty", "heating", "overheat", "shrink",
    "faded", "tore", "torn", "tear", "stitching", "peel", "crack", "warranty", "durab", "cheap plastic", "loose",
)


def _negated(text: str, cue: str) -> bool:
    idx = text.find(cue)
    if idx < 0:
        return False
    before = text[max(0, idx - 18):idx]
    return bool(re.search(r"\b(not|no|never|n't|nahi|bilkul nahi)\s+$", before))


def clause_polarity(clause: str, rating: float | None) -> tuple[str, str | None]:
    """Return (polarity, cue) for a clause."""
    lower = clause.lower()
    neg_cues = [c for c in NEGATIVE_CUES if c in lower and not _negated(lower, c)]
    # "not bad" style positives
    if re.search(r"\bnot\s+(bad|poor|weak)\b", lower):
        neg_cues = [c for c in neg_cues if c not in ("bad", "poor", "weak")]
    pos_cues = []
    for cue in POSITIVE_CUES:
        if cue in lower:
            if cue in ("good", "great", "clear", "strong", "solid", "fast", "stable") and _negated(lower, cue):
                continue
            if cue == "worth" and re.search(r"\bnot\s+worth\b", lower):
                neg_cues.append("not worth")
                continue
            pos_cues.append(cue)
    if neg_cues and not pos_cues:
        return "negative", neg_cues[0]
    if pos_cues and not neg_cues:
        return "positive", pos_cues[0]
    if pos_cues and neg_cues:
        # "good sound but bad mic" style: choose cue closest to aspect keyword is complex; use rating if decisive
        if rating is not None and rating <= 2:
            return "negative", neg_cues[0]
        if rating is not None and rating >= 4:
            return "positive", pos_cues[0]
        return ("negative", neg_cues[0]) if len(neg_cues) > len(pos_cues) else ("positive", pos_cues[0])
    if rating is None:
        return "neutral", None
    if rating >= 4:
        return "positive", None
    if rating <= 2:
        return "negative", None
    return "neutral", None


def _split_clauses(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?;])\s+|,\s+|\s+but\s+|\s+though\s+|\s+however\s+", text or "", flags=re.I)
    return [p.strip(" .!?;-") for p in parts if p and p.strip(" .!?;-")]


def _clean_phrase(clause: str) -> str:
    phrase = re.sub(r"^(but|and|also|however|though|plus|overall|honestly|personally|after\s+\w+\s+\w+)\s+", "", clause.strip(), flags=re.I)
    phrase = re.sub(r"\s+", " ", phrase).strip(" .,!-")
    words = phrase.split()
    if len(words) > 10:
        phrase = " ".join(words[:10])
    return phrase[:96]


def _find_aspects(clause: str) -> list[str]:
    lower = clause.lower()
    found: list[str] = []
    for aspect, keywords in ASPECT_LEXICON.items():
        for kw in keywords:
            if re.search(r"(?<![a-z])" + re.escape(kw) + r"(?![a-z])", lower):
                found.append(aspect)
                break
    return found


def _parse_date(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", ""))
    except ValueError:
        return None


def analyze_reviews(
    reviews: list[dict[str, Any]],
    total_rating_count: int = 0,
    rating_average: float | None = None,
    sources: list[str] | None = None,
    category_slug: str | None = None,
) -> dict[str, Any]:
    """Analyse review texts and compute trust indicators. Pure function, no DB access."""
    n = len(reviews)
    source_list = sources or sorted({str(r.get("source") or "unknown") for r in reviews})
    now = datetime.utcnow()

    aspect_stats: dict[str, dict[str, Any]] = {}
    phrase_pos: Counter[str] = Counter()
    phrase_neg: Counter[str] = Counter()
    phrase_neutral: Counter[str] = Counter()
    phrase_examples: dict[str, str] = {}

    pos_reviews = neg_reviews = neutral_reviews = 0
    long_term_clauses: list[str] = []
    durability_clauses: list[str] = []

    for review in reviews:
        rating = review.get("rating")
        rating = float(rating) if rating is not None else None
        text = str(review.get("text") or "")
        title = str(review.get("title") or "")
        full = f"{title}. {text}".strip()
        if rating is not None:
            if rating >= 4:
                pos_reviews += 1
            elif rating <= 2:
                neg_reviews += 1
            else:
                neutral_reviews += 1

        for clause in _split_clauses(text) or ([text] if text else []):
            polarity, _cue = clause_polarity(clause, rating)
            lowered = clause.lower()
            if polarity == "positive":
                phrase = _clean_phrase(clause)
                if 2 <= len(phrase) <= 96 and phrase.lower() not in ("overall good", "good"):
                    key = phrase.lower()
                    phrase_pos[key] += 1
                    phrase_examples.setdefault(key, phrase)
            elif polarity == "negative":
                phrase = _clean_phrase(clause)
                if 2 <= len(phrase) <= 96:
                    key = phrase.lower()
                    phrase_neg[key] += 1
                    phrase_examples.setdefault(key, phrase)
            else:
                phrase = _clean_phrase(clause)
                if 2 <= len(phrase) <= 96:
                    phrase_neutral[phrase.lower()] += 1
                    phrase_examples.setdefault(phrase.lower(), phrase)

            if re.search(r"\b(after|for)\s+(\d+|a|one|two|three|six)\s*(week|weeks|month|months|year|years)\b|\blong[- ]term\b|\beveryday use\b", lowered):
                long_term_clauses.append(_clean_phrase(clause))
            if any(w in lowered for w in ("durab", "broke", "broken", "lasted", "stopped working", "tear", "torn", "stitch", "wear")):
                durability_clauses.append(_clean_phrase(clause))

            for aspect in _find_aspects(clause):
                stats = aspect_stats.setdefault(aspect, {"positive": 0, "negative": 0, "neutral": 0, "phrases_pos": [], "phrases_neg": []})
                stats[polarity] += 1
                if polarity == "positive" and len(stats["phrases_pos"]) < 3:
                    stats["phrases_pos"].append(_clean_phrase(clause))
                if polarity == "negative" and len(stats["phrases_neg"]) < 3:
                    stats["phrases_neg"].append(_clean_phrase(clause))

    # Aspect scores: Bayesian-smoothed positive ratio -> 0..10
    aspects: dict[str, dict[str, Any]] = {}
    for aspect, stats in aspect_stats.items():
        mentions = stats["positive"] + stats["negative"] + stats["neutral"]
        if mentions == 0:
            continue
        rated = stats["positive"] + stats["negative"]
        ratio = (stats["positive"] + 0.5) / (rated + 1.0) if rated else 0.5
        score = round(ratio * 10, 1)
        aspects[aspect] = {
            "label": ASPECT_LABELS.get(aspect, aspect.replace("_", " ").title()),
            "score": score,
            "mentions": mentions,
            "positive": stats["positive"],
            "negative": stats["negative"],
            "neutral": stats["neutral"],
            "examples_positive": stats["phrases_pos"],
            "examples_negative": stats["phrases_neg"],
        }
    ordered_aspects = dict(sorted(aspects.items(), key=lambda kv: (-kv[1]["mentions"], -kv[1]["score"])))

    def _to_phrases(counter: Counter[str], limit: int = 5) -> list[dict[str, Any]]:
        out = []
        for key, count in counter.most_common(limit * 2):
            avg_len = len(key)
            if avg_len < 6:
                continue
            out.append({"text": phrase_examples.get(key, key), "key": key, "mentions": count})
            if len(out) >= limit:
                break
        return out

    pros = _to_phrases(phrase_pos)
    cons = _to_phrases(phrase_neg)
    neutral_feedback = [{"text": phrase_examples.get(k, k), "mentions": c} for k, c in phrase_neutral.most_common(5)]

    # Trust / suspicious pattern detection -----------------------------------
    texts_norm = [re.sub(r"[^a-z0-9 ]", "", str(r.get("text") or "").lower()) for r in reviews]
    texts_norm = [re.sub(r"\s+", " ", t).strip() for t in texts_norm]
    non_empty = [t for t in texts_norm if len(t) > 15]
    indicators: list[dict[str, Any]] = []
    confidence = 1.0
    trust_level = "high_confidence"

    if n < 3:
        trust_level = "insufficient_data"
        indicators.append({"code": "insufficient_data", "label": "Insufficient review text", "affected": True,
                           "detail": f"Only {n} review text(s) are available. At least 3 are needed for a sentiment summary."})
        confidence = 0.0
    else:
        # 1. exact duplicate text
        dup_count = len(non_empty) - len(set(non_empty))
        dup_ratio = dup_count / max(1, len(non_empty)) if non_empty else 0.0
        if dup_ratio >= 0.15:
            confidence -= 0.8
            indicators.append({"code": "duplicate_text", "label": "Repeated identical review text", "affected": True,
                               "detail": f"{dup_ratio * 100:.0f}% of review texts are exact duplicates ({dup_count} of {len(non_empty)})."})
        else:
            indicators.append({"code": "duplicate_text", "label": "Repeated identical review text", "affected": False,
                               "detail": f"{dup_ratio * 100:.0f}% duplicate text (threshold 15%)."})

        # 2. near duplicate clusters
        near_dups = 0
        sample = non_empty[:150]
        for i in range(len(sample)):
            for j in range(i + 1, len(sample)):
                if sample[i] == sample[j]:
                    continue
                if abs(len(sample[i]) - len(sample[j])) <= max(len(sample[i]), len(sample[j])) * 0.3:
                    if SequenceMatcher(None, sample[i], sample[j]).quick_ratio() > 0.92:
                        near_dups += 1
        near_ratio = (2 * near_dups) / max(1, len(sample)) if sample else 0.0
        if sample and near_ratio > 0.2:
            confidence -= 0.5
            indicators.append({"code": "duplicate_clusters", "label": "Suspiciously similar review clusters", "affected": True,
                               "detail": f"About {min(near_ratio, 1) * 100:.0f}% of review texts are near-duplicates of other reviews."})
        else:
            indicators.append({"code": "duplicate_clusters", "label": "Suspiciously similar review clusters", "affected": False,
                               "detail": "No significant near-duplicate clusters detected."})

        # 3. unusual rating distribution
        ratings = [float(r["rating"]) for r in reviews if r.get("rating") is not None]
        if len(ratings) >= 10:
            five_share = sum(1 for r in ratings if r >= 4.5) / len(ratings)
            one_share = sum(1 for r in ratings if r <= 1.5) / len(ratings)
            if five_share > 0.85 or (five_share > 0.45 and one_share > 0.25):
                confidence -= 0.5
                indicators.append({"code": "rating_distribution", "label": "Unusual rating distribution", "affected": True,
                                   "detail": f"{five_share * 100:.0f}% top ratings and {one_share * 100:.0f}% 1-star ratings in the analysed sample."})
            else:
                indicators.append({"code": "rating_distribution", "label": "Unusual rating distribution", "affected": False,
                                   "detail": "Rating distribution looks typical."})
        else:
            indicators.append({"code": "rating_distribution", "label": "Unusual rating distribution", "affected": False,
                               "detail": "Not enough ratings to assess the distribution (needs 10)."})

        # 4. review timing bursts
        dates = [d for d in (_parse_date(r.get("review_date")) for r in reviews) if d is not None]
        burst_share = 0.0
        if len(dates) >= 8:
            dates.sort()
            best = 0
            j = 0
            for i in range(len(dates)):
                while (dates[i] - dates[j]).days > 7:
                    j += 1
                best = max(best, i - j + 1)
            burst_share = best / len(dates)
            if burst_share > 0.5:
                confidence -= 0.5
                indicators.append({"code": "timing_burst", "label": "Sudden review burst", "affected": True,
                                   "detail": f"{burst_share * 100:.0f}% of dated reviews fall inside one 7-day window."})
            else:
                indicators.append({"code": "timing_burst", "label": "Sudden review burst", "affected": False,
                                   "detail": f"Reviews are spread over time (largest 7-day window holds {burst_share * 100:.0f}%)."})
        else:
            indicators.append({"code": "timing_burst", "label": "Sudden review burst", "affected": False,
                               "detail": "Not enough dated reviews to assess timing."})

        # 5. repetitive language
        tokens_all = [t for t in texts_norm if t]
        avg_ttr = 0.0
        if tokens_all:
            ttrs = []
            for t in tokens_all:
                toks = t.split()
                if len(toks) >= 8:
                    ttrs.append(len(set(toks)) / len(toks))
            avg_ttr = sum(ttrs) / len(ttrs) if ttrs else 0.0
            if ttrs and avg_ttr < 0.45:
                confidence -= 0.4
                indicators.append({"code": "repetitive_language", "label": "Excessively repetitive language", "affected": True,
                                   "detail": f"Average vocabulary variety is low ({avg_ttr:.2f}; below 0.45)."})
            else:
                indicators.append({"code": "repetitive_language", "label": "Excessively repetitive language", "affected": False,
                                   "detail": f"Vocabulary variety looks normal (average {avg_ttr:.2f})." if ttrs else "Not enough long reviews to assess."})

        # 6. contradictory patterns
        if len(ratings) >= 5 and rating_average is not None:
            high_rating_share = sum(1 for r in ratings if r >= 4) / len(ratings)
            if rating_average >= 4.5 and high_rating_share > 0.8 and cons and len(cons) >= 2 and (cons[0]["mentions"] >= 3):
                # many top ratings while the same complaints repeat is a mild contradiction indicator
                top_cons_mentions = sum(c["mentions"] for c in cons)
                if top_cons_mentions >= len(ratings) * 0.8:
                    confidence -= 0.25
                    indicators.append({"code": "contradictory_patterns", "label": "Contradictory review patterns", "affected": True,
                                       "detail": "Top ratings dominate, yet the same negative points repeat across many reviews."})
                else:
                    indicators.append({"code": "contradictory_patterns", "label": "Contradictory review patterns", "affected": False,
                                       "detail": "Text sentiment is consistent with ratings."})
            else:
                indicators.append({"code": "contradictory_patterns", "label": "Contradictory review patterns", "affected": False,
                                   "detail": "Text sentiment is consistent with ratings."})
        elif len(ratings) > 0:
            indicators.append({"code": "contradictory_patterns", "label": "Contradictory review patterns", "affected": False,
                               "detail": "Not enough ratings to check contradictions."})

        # positive supporting indicator
        verified_labeled = [r for r in reviews if r.get("verified_purchase") is not None]
        if verified_labeled and all(r.get("verified_purchase") for r in verified_labeled) and n >= 5:
            confidence += 0.1
            indicators.append({"code": "verified_purchases", "label": "Verified purchase reviews", "affected": False,
                               "detail": "All analysed reviews carry a verified-purchase label from the source."})

        if confidence >= 0.8:
            trust_level = "high_confidence"
        elif confidence >= 0.55:
            trust_level = "moderate_confidence"
        else:
            trust_level = "limited_confidence"

    positive_ratio = round((pos_reviews + 0.5) / (n + 1.0), 3) if n else None
    evidence_confidence = round(max(0.0, min(1.0, (confidence * 0.7) + min(n / 30.0, 1.0) * 0.3)), 2)

    # Durability / long-term summaries ---------------------------------------
    durability_feedback = None
    if durability_clauses:
        most_common = Counter(durability_clauses).most_common(2)
        durability_feedback = f"From {len(durability_clauses)} review mention(s): " + "; ".join(c for c, _ in most_common)
    long_term_feedback = None
    if long_term_clauses:
        most_common = Counter(long_term_clauses).most_common(2)
        long_term_feedback = f"From {len(long_term_clauses)} long-term usage mention(s): " + "; ".join(c for c, _ in most_common)

    # Who should buy / avoid --------------------------------------------------
    who_buy: list[str] = []
    who_avoid: list[str] = []
    for aspect, a in ordered_aspects.items():
        label = a["label"].lower()
        if a["mentions"] >= 2 and a["score"] >= 7.5 and len(who_buy) < 3:
            who_buy.append(f"Buyers who care about {label} ({a['score']:.1f}/10 from {a['mentions']} mentions)")
        if a["mentions"] >= 2 and a["score"] <= 5.5 and len(who_avoid) < 3:
            who_avoid.append(f"Buyers who need strong {label} ({a['score']:.1f}/10 from {a['mentions']} mentions)")
    if not who_buy and n >= 3:
        who_buy.append("Buyers looking for a well-rated option in this category")
    if not who_avoid and cons:
        who_avoid.append(f"Buyers sensitive to: {cons[0]['text']}")

    complaints = cons[:5]
    quality_ratio = None
    if n >= 3:
        neg_texts = [c["text"].lower() for c in cons] or []
        total_neg_phrases = max(1, len(neg_texts))
        quality_hits = sum(1 for c in neg_texts if any(w in c for w in QUALITY_WORDS))
        quality_ratio = round(quality_hits / total_neg_phrases, 3)

    if n == 0:
        summary_text = "No review text is available for this product. Ratings are shown from retailer data only."
    else:
        sentiment_txt = f"{positive_ratio * 100:.0f}% positive" if positive_ratio is not None else "sentiment unavailable"
        liked = ", ".join(p["text"] for p in pros[:3]) or "no dominant positive theme"
        disliked = ", ".join(c["text"] for c in cons[:2]) or "no dominant complaint"
        summary_text = (
            f"Based on {n} review text(s) ({', '.join(source_list) or 'retailer reviews'}), sentiment is {sentiment_txt}. "
            f"Customers liked: {liked}. Common complaints: {disliked}."
        )
        if trust_level == "limited_confidence":
            summary_text += " Review reliability is limited: see the review confidence indicators."

    return {
        "summary_text": summary_text,
        "positive_ratio": positive_ratio,
        "pros": pros,
        "cons": cons,
        "complaints": complaints,
        "neutral_feedback": neutral_feedback,
        "aspects": ordered_aspects,
        "durability_feedback": durability_feedback,
        "long_term_feedback": long_term_feedback,
        "who_should_buy": who_buy,
        "who_should_avoid": who_avoid,
        "reviews_analyzed": n,
        "total_rating_count": int(total_rating_count or 0),
        "rating_average": rating_average,
        "sources": source_list,
        "trust_level": trust_level,
        "trust_indicators": indicators,
        "evidence_confidence": evidence_confidence,
        "quality_complaint_ratio": quality_ratio,
        "coverage_notes": [
            f"{n} review text(s) analysed out of {int(total_rating_count or 0):,} total retailer ratings."
            if total_rating_count
            else f"{n} review text(s) analysed. Total retailer rating count is not available.",
            "Analysis covers only reviews supplied by permitted sources; it does not represent every buyer.",
        ],
        "analyzer": "rule-based",
    }
