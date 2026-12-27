"""Product normalisation, matching and de-duplication.

Retailers list the same product under different titles. Listings are grouped into
canonical products by brand, model, GTIN and title similarity, while keeping
different variants (colour, size, storage, wattage, pack size, refurbished state)
strictly separate.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from typing import Any

AUTO_MERGE_THRESHOLD = 0.92
REVIEW_THRESHOLD = 0.78

# Attributes whose difference means "different product, do not merge"
HARD_VARIANT_KEYS = {
    "storage", "ram", "wattage", "size", "colour", "color", "pack", "quantity", "condition", "capacity", "model_variant",
}

REFURB_PATTERN = re.compile(r"\b(refurbished|renewed|refurb|open\s*box|unboxed|used|pre-?owned)\b", re.I)
PACK_PATTERN = re.compile(r"\b(?:pack\s*of\s*(\d+)|(\d+)\s*[- ]?pack|combo\s*of\s*(\d+))\b", re.I)
STORAGE_PATTERN = re.compile(r"\b(\d{2,4})\s*(gb|tb)\b", re.I)
WATT_PATTERN = re.compile(r"\b(\d{1,3})\s*w\b", re.I)
RAM_PATTERN = re.compile(r"\b(\d{1,3})\s*gb\s*ram\b", re.I)


@dataclass
class MatchDecision:
    decision: str  # "merge" | "review" | "new"
    confidence: float
    score: float
    reason: str


def normalize_title(title: str) -> str:
    t = (title or "").lower()
    t = re.sub(r"\([^)]*\)", " ", t)
    t = re.sub(r"[^a-z0-9\s]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def title_tokens(title: str) -> set[str]:
    stop = {"the", "and", "for", "with", "new", "latest", "original", "official", "genuine", "buy", "online", "india", "in", "of", "to", "a", "an"}
    return {tok for tok in normalize_title(title).split() if tok not in stop and len(tok) > 1}


def title_similarity(a: str, b: str) -> float:
    ta, tb = title_tokens(a), title_tokens(b)
    if not ta or not tb:
        return 0.0
    jaccard = len(ta & tb) / len(ta | tb)
    seq = difflib.SequenceMatcher(None, normalize_title(a), normalize_title(b)).ratio()
    return round(0.55 * jaccard + 0.45 * seq, 4)


def extract_variant_attributes(title: str, attributes: dict[str, Any] | None = None) -> dict[str, str]:
    """Extract variant-defining attributes from free text + structured attributes."""
    attrs = {str(k).lower(): str(v).lower() for k, v in (attributes or {}).items() if v not in (None, "")}
    t = (title or "").lower()

    storage = STORAGE_PATTERN.search(t)
    if storage and "storage" not in attrs and "capacity" not in attrs:
        unit = storage.group(2).lower()
        attrs["storage"] = f"{storage.group(1)}{unit}"
    watt = WATT_PATTERN.search(t)
    if watt and "wattage" not in attrs:
        attrs["wattage"] = f"{watt.group(1)}w"
    pack = PACK_PATTERN.search(t)
    if pack and "pack" not in attrs and "quantity" not in attrs:
        qty = pack.group(1) or pack.group(2) or pack.group(3)
        attrs["pack"] = str(qty)
    attrs.setdefault("pack", "1")  # a missing pack size means a single unit
    if REFURB_PATTERN.search(t):
        attrs["condition"] = "refurbished"
    else:
        attrs.setdefault("condition", "new")
    if "colour" in attrs and "color" not in attrs:
        attrs["color"] = attrs["colour"]
    if "color" in attrs and "colour" not in attrs:
        attrs["colour"] = attrs["color"]
    return attrs


def variant_key(attributes: dict[str, str]) -> str:
    parts = [f"{k}={attributes[k]}" for k in sorted(HARD_VARIANT_KEYS) if attributes.get(k)]
    return "|".join(parts) if parts else "base"


def variant_conflicts(a: dict[str, str], b: dict[str, str]) -> list[str]:
    conflicts: list[str] = []
    for key in HARD_VARIANT_KEYS:
        va, vb = a.get(key), b.get(key)
        if va and vb and va != vb:
            conflicts.append(f"{key}: {va} != {vb}")
    return conflicts


def evaluate_match(
    brand_a: str | None,
    title_a: str,
    attrs_a: dict[str, Any],
    gtin_a: str | None,
    model_a: str | None,
    brand_b: str | None,
    title_b: str,
    attrs_b: dict[str, Any],
    gtin_b: str | None,
    model_b: str | None,
) -> MatchDecision:
    """Decide if listing B belongs to canonical product A."""
    va = extract_variant_attributes(title_a, attrs_a)
    vb = extract_variant_attributes(title_b, attrs_b)

    # Exact GTIN is the strongest signal, but only when variants agree.
    if gtin_a and gtin_b and gtin_a == gtin_b:
        conflicts = variant_conflicts(va, vb)
        if conflicts:
            return MatchDecision("new", 0.99, 0.0, "Same GTIN but conflicting variant: " + "; ".join(conflicts))
        return MatchDecision("merge", 0.99, 1.0, "Identical GTIN/EAN barcode")

    conflicts = variant_conflicts(va, vb)
    if conflicts:
        return MatchDecision("new", 0.95, 0.0, "Variant conflict: " + "; ".join(conflicts))

    ba = (brand_a or "").strip().lower()
    bb = (brand_b or "").strip().lower()
    brand_match = bool(ba and bb and ba == bb)
    if ba and bb and ba != bb:
        return MatchDecision("new", 0.9, 0.0, f"Different brands: {brand_a} vs {brand_b}")

    score = title_similarity(title_a, title_b)
    if model_a and model_b:
        ma, mb = normalize_title(model_a), normalize_title(model_b)
        if ma == mb:
            score = max(score, 0.93)
            reason_model = True
        else:
            # different explicit model numbers should not auto-merge
            if ma not in normalize_title(title_b) and mb not in normalize_title(title_a):
                return MatchDecision("new", 0.9, score, f"Different model numbers: {model_a} vs {model_b}")
            reason_model = False
    else:
        reason_model = False

    if brand_match:
        score = min(1.0, score + 0.05)
    else:
        score *= 0.9  # missing brand info adds uncertainty

    if score >= AUTO_MERGE_THRESHOLD and (brand_match or score >= 0.96):
        reason = "Same model number" if reason_model else "High title similarity"
        return MatchDecision("merge", round(min(0.99, score), 2), round(score, 4), reason)
    if score >= REVIEW_THRESHOLD:
        return MatchDecision("review", round(score, 2), round(score, 4), "Similar listings need manual review")
    return MatchDecision("new", round(1 - score, 2), round(score, 4), "Titles differ significantly")


def make_slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return slug[:200] or "product"
