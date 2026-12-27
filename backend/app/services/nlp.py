"""Natural language query understanding for English, Hindi and Hinglish queries.

Rule-based and deterministic so the core product works without an AI provider.
An optional LLM layer (app.ai.llm) can enrich the parsed result when configured.
"""
from __future__ import annotations

import difflib
import math
import re
from dataclasses import dataclass, field, asdict
from typing import Any

# ---------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------

CATEGORY_SYNONYMS: dict[str, list[str]] = {
    "earbuds": ["earbuds", "earbud", "tws", "earphone", "earphones", "true wireless", "wireless earbuds", "buds", "ear piece", "earpiece"],
    "headphones": ["headphones", "headphone", "headset", "over ear", "over-ear", "on ear", "on-ear", "cans"],
    "charger": ["charger", "chargers", "charging adapter", "adapter", "fast charger", "gan charger", "power adapter"],
    "tshirt": ["t-shirt", "t shirt", "tshirt", "tee", "tees"],
    "shirt": ["shirt", "shirts", "formal shirt", "casual shirt", "cotton shirt", "button down"],
    "jeans": ["jeans", "jean", "denim pants", "denim jeans"],
    "sneakers": ["sneakers", "sneaker", "shoes", "running shoes", "sports shoes", "footwear", "kicks"],
    "smartwatch": ["smartwatch", "smart watch", "smartwatch", "fitness watch", "fitness band"],
    "powerbank": ["power bank", "powerbank", "portable charger", "battery pack"],
    "laptop": ["laptop", "laptops", "notebook", "coding laptop", "gaming laptop"],
    "speaker": ["speaker", "speakers", "bluetooth speaker", "portable speaker", "party speaker"],
}
# Order matters: match multi-word / more specific categories first.
CATEGORY_MATCH_ORDER = ["earbuds", "headphones", "powerbank", "smartwatch", "charger", "tshirt", "shirt", "jeans", "sneakers", "laptop", "speaker"]

# Hybrid / Hinglish search words mapped to canonical categories
HINGLISH_CATEGORY_HINTS: dict[str, str] = {
    "earphone": "earbuds",
    "earephone": "earbuds",
    "headfone": "headphones",
    "charger": "charger",
    "juta": "sneakers",
    "jutey": "sneakers",
    "kapde": "tshirt",
    "watch": "smartwatch",
    "ghadi": "smartwatch",
}

COLOURS = [
    "black", "white", "blue", "navy", "red", "green", "olive", "grey", "gray", "silver", "gold", "pink",
    "yellow", "brown", "beige", "purple", "orange", "maroon", "teal", "cream", "multicolour",
]
MATERIALS = ["cotton", "denim", "leather", "polyester", "linen", "mesh", "nylon", "silicone", "metal", "wool", "rayon", "canvas"]
FITS = ["oversized", "slim fit", "slim", "regular fit", "regular", "relaxed fit", "relaxed", "skinny", "straight fit", "baggy"]
GENDERS = {
    "men": ["men", "men's", "mens", "man", "gents", "boys", "boy", "male", "ladke"],
    "women": ["women", "women's", "womens", "woman", "ladies", "girls", "girl", "female", "ladki"],
    "unisex": ["unisex"],
}

# canonical feature -> trigger phrases (regex-ish keywords)
FEATURES: dict[str, list[str]] = {
    "strong bass": ["bass", "good bass", "heavy bass", "punchy", "thumpy", "dhamaka bass"],
    "long battery life": ["long battery", "battery life", "long backup", "big battery", "battery backup", "backup"],
    "clear microphone": ["microphone", "mic", "calling", "calls", "call quality", "clear voice"],
    "active noise cancellation": ["noise cancellation", "noise cancelling", "noise canceling", "anc", "noise cancel"],
    "low latency gaming": ["gaming", "gaming mode", "low latency", "latency", "pubg", "bgmi", "gamers"],
    "waterproof": ["waterproof", "water resistant", "ipx", "ip67", "ip68", "sweat resistant", "sweatproof"],
    "fast charging": ["fast charging", "fast charger", "quick charge", "65w", "45w", "33w", "65 watt", "super fast"],
    "wireless": ["wireless", "bluetooth", "tws", "cordless", "bt"],
    "lightweight": ["lightweight", "light weight", "light"],
    "comfortable": ["comfortable", "comfort", "all day", "ergonomic", "soft"],
    "portable": ["portable", "travel", "travelling", "traveling", "compact", "pocket"],
}
# These words are only hints, not hard filters (e.g. "calling" is a use case)
SOFT_FEATURE_HINTS = {"clear microphone", "low latency gaming", "portable", "comfortable"}

USE_CASE_KEYWORDS: dict[str, list[str]] = {
    "calling": ["calling", "calls", "call", "office calls", "meetings", "wfh", "work from home"],
    "gaming": ["gaming", "gamer", "games", "pubg", "bgmi", "valorant", "fps"],
    "music": ["music", "songs", "listening", "bass", "party", "movies", "video"],
    "travelling": ["travel", "travelling", "traveling", "trip", "flight", "commute", "commuting", "airport"],
    "coding": ["coding", "programming", "developer", "development", "software", "work"],
    "running": ["running", "gym", "workout", "exercise", "jogging", "sports", "training"],
    "summer": ["summer", "summers", "garmi", "hot weather"],
    "outdoor": ["outdoor", "outdoors", "rain", "monsoon"],
    "study": ["study", "college", "student", "classes", "online class"],
    "gifting": ["gift", "gifting", "present"],
}

DEFAULT_BRANDS = [
    "boAt", "JBL", "Sony", "Samsung", "Noise", "Boult", "Realme", "OnePlus", "Xiaomi", "Mi", "Anker", "Portronics",
    "Ambrane", "Spigen", "Puma", "Nike", "Adidas", "Bata", "Campus", "Levi's", "Wrangler", "H&M", "Zara", "Van Heusen",
    "Peter England", "Wildcraft", "Fastrack", "Fire-Boltt", "Noise", "Dell", "HP", "Lenovo", "Asus", "Acer", "Apple",
    "Lenovo", "Boat", "Mivi", "Engage", "Ubon", "Zebronics", "Syska", "Mi", "Redmi", "Oppo", "Vivo", "Nothing",
]

STOPWORDS = {
    "the", "a", "an", "and", "or", "for", "to", "of", "in", "on", "with", "best", "good", "find", "me", "show", "want",
    "need", "please", "under", "below", "less", "than", "within", "budget", "buy", "i", "my", "is", "are", "which",
    "one", "ones", "only", "some", "give", "suggest", "recommend", "recommendation", "top", "rupees", "rs", "inr",
    "ke", "ka", "ki", "liye", "hai", "ho", "chahiye", "batao", "do", "dijiye", "sasta", "sahi", "accha", "achha",
    "tha", "se", "ko", "me", "mein", "par", "bhi", "kuch", "wala", "wali", "like", "about", "that", "this", "it",
}

GREETINGS = {"hi", "hello", "hey", "namaste", "hola", "yo", "hii"}


# ---------------------------------------------------------------------------
# Parsed query
# ---------------------------------------------------------------------------

@dataclass
class ParsedQuery:
    raw: str
    category: str | None = None
    maximum_price: float | None = None
    minimum_price: float | None = None
    currency: str = "INR"
    features: list[str] = field(default_factory=list)
    use_case: str | None = None
    country: str = "IN"
    gender: str | None = None
    fit: str | None = None
    colour: str | None = None
    material: str | None = None
    size: str | None = None
    brands: list[str] = field(default_factory=list)
    device_brand: str | None = None
    keywords: list[str] = field(default_factory=list)
    intent: str = "search"
    corrected_query: str | None = None
    language: str = "en"
    clarifying_question: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _parse_number(raw: str, suffix: str | None = None) -> float | None:
    cleaned = raw.replace(",", "").strip()
    try:
        value = float(cleaned)
    except ValueError:
        return None
    if suffix and suffix.lower() in ("k", "thousand"):
        value *= 1000
    return value


_BUDGET_PATTERNS = [
    # under 2000, below ₹2,000, less than 2k, within 5000, upto 700, max 3000, budget 2000
    re.compile(
        r"\b(?:under|below|less\s+than|within|upto|up\s+to|max(?:imum)?|budget(?:\s+is|\s+of)?|around|about|tak|andar|se\s+kam)\s*(?:rs\.?|inr|₹)?\s*(?:of\s+)?(?:₹|rs\.?|inr)?\s*([\d][\d,]*\.?\d*)\s*(k|thousand)?\b",
        re.I,
    ),
    # 2000 rupees, ₹2,000, 2k budget ... "budget 2000"
    re.compile(r"(?:₹|rs\.?|inr)\s*([\d][\d,]*\.?\d*)\s*(k|thousand)?\b", re.I),
    re.compile(r"\b([\d][\d,]*\.?\d*)\s*(k|thousand)?\s*(?:rupees|rupaye|rs|inr|budget|ke\s+andar|ke\s+liye)\b", re.I),
]
_MIN_PATTERNS = [
    re.compile(r"\b(?:above|over|more\s+than|at\s+least|minimum|min|starting\s+from|from)\s*(?:₹|rs\.?|inr)?\s*([\d][\d,]*\.?\d*)\s*(k|thousand)?\b", re.I),
]


def extract_budget(text: str) -> tuple[float | None, float | None]:
    """Return (maximum_price, minimum_price)."""
    maximum = None
    minimum = None
    for pattern in _BUDGET_PATTERNS:
        match = pattern.search(text)
        if match:
            maximum = _parse_number(match.group(1), match.group(2))
            if maximum is not None and maximum >= 50:
                break
            maximum = None
    for pattern in _MIN_PATTERNS:
        match = pattern.search(text)
        if match:
            minimum = _parse_number(match.group(1), match.group(2))
            break
    # "between 1000 and 2000"
    between = re.search(r"between\s*(?:₹|rs\.?)?\s*([\d,]+)\s*(?:and|to|-)\s*(?:₹|rs\.?)?\s*([\d,]+)", text, re.I)
    if between:
        minimum = _parse_number(between.group(1))
        maximum = _parse_number(between.group(2))
    if maximum and minimum and minimum >= maximum:
        minimum = None
    return maximum, minimum


def _word_in(text: str, phrase: str) -> bool:
    return re.search(r"(?<![a-z0-9])" + re.escape(phrase.lower()) + r"(?![a-z0-9])", text) is not None


def detect_category(text: str, extra_categories: dict[str, list[str]] | None = None) -> str | None:
    synonyms = {k: list(v) for k, v in CATEGORY_SYNONYMS.items()}
    if extra_categories:
        for slug, words in extra_categories.items():
            synonyms.setdefault(slug, []).extend(words)
    for slug in CATEGORY_MATCH_ORDER + [s for s in synonyms if s not in CATEGORY_MATCH_ORDER]:
        for word in sorted(synonyms.get(slug, []), key=len, reverse=True):
            if _word_in(text, word):
                return slug
    for hint, slug in HINGLISH_CATEGORY_HINTS.items():
        if _word_in(text, hint) and hint in CATEGORY_SYNONYMS or _word_in(text, hint):
            if slug in synonyms:
                return slug
    return None


def detect_brands(text: str, known_brands: list[str] | None = None) -> list[str]:
    brands = known_brands if known_brands else DEFAULT_BRANDS
    found: list[str] = []
    lowered = text.lower()
    for brand in brands:
        b = brand.lower()
        if _word_in(lowered, b):
            if brand not in found:
                found.append(brand)
        elif b == "boat" and re.search(r"\bbo\s?at\b", lowered):
            if brand not in found:
                found.append(brand)
    return found


def _split_brands(raw: str, brands: list[str]) -> tuple[list[str], str | None]:
    """Separate "charger for Samsung" (device the product must work with) from brand filters."""
    if not brands:
        return [], None
    lowered = raw.lower()
    kept: list[str] = []
    device: str | None = None
    for brand in brands:
        pattern = re.compile(r"\bfor\s+(?:my\s+|a\s+|an\s+)?" + re.escape(brand.lower()) + r"\b|compatible\s+with\s+" + re.escape(brand.lower()) + r"\b")
        if pattern.search(lowered):
            device = device or brand
        else:
            kept.append(brand)
    return kept, device


def detect_features(text: str) -> list[str]:
    found: list[str] = []
    lowered = text.lower()
    for feature, triggers in FEATURES.items():
        if any(_word_in(lowered, t) or (len(t) > 4 and t in lowered) for t in triggers):
            found.append(feature)
    return found


def detect_use_case(text: str) -> str | None:
    lowered = text.lower()
    for use_case, words in USE_CASE_KEYWORDS.items():
        if any(_word_in(lowered, w) for w in words):
            return use_case
    return None


def detect_size(text: str) -> str | None:
    m = re.search(r"\b(?:size|fit)\s*(?:is|=|-|:)?\s*(xxs|xs|xl|xxl|xxxl|s|m|l|uk\s*\d{1,2}|us\s*\d{1,2}|\d{1,2})\b", text, re.I)
    if m:
        return m.group(1).upper().replace(" ", "")
    m = re.search(r"\b(xxl|xxxl|xl|xs)\b", text, re.I)
    if m:
        return m.group(1).upper()
    return None


def detect_language(text: str) -> str:
    hinglish_tokens = {"ke", "ki", "ka", "liye", "chahiye", "batao", "sasta", "sahi", "accha", "achha", "kuch", "wala", "wali", "mein", "andar", "tak", "dijiye", "hai", "ho"}
    tokens = set(re.findall(r"[a-z]+", text.lower()))
    if tokens & hinglish_tokens:
        return "hinglish"
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    return "en"


def parse_query(
    raw_query: str,
    known_brands: list[str] | None = None,
    extra_categories: dict[str, list[str]] | None = None,
) -> ParsedQuery:
    raw = (raw_query or "").strip()
    text = raw.lower()
    text = text.replace("₹", " ₹ ")
    text = re.sub(r"\s+", " ", text).strip()

    parsed = ParsedQuery(raw=raw)
    parsed.language = detect_language(raw)

    if text in GREETINGS or not text:
        parsed.intent = "greeting" if text else "empty"
        return parsed

    category = detect_category(text, extra_categories)
    max_price, min_price = extract_budget(text)
    features = detect_features(text)
    use_case = detect_use_case(text)
    brands, device_brand = _split_brands(raw, detect_brands(raw, known_brands))

    colour = next((c for c in COLOURS if _word_in(text, c)), None)
    material = next((m for m in MATERIALS if _word_in(text, m)), None)
    fit = next((f for f in sorted(FITS, key=len, reverse=True) if _word_in(text, f)), None)
    gender = next((g for g, words in GENDERS.items() if any(_word_in(text, w) for w in words)), None)
    size = detect_size(text)
    # "gaming" is both a use case and a feature; keep both, ranking uses requirement weighting
    if use_case == "coding" and category is None and "under" in text:
        category = "laptop"

    # Remove price / filler words for keyword extraction
    keyword_text = re.sub(r"(?:₹|rs\.?|inr)\s*[\d,.]+(?:\s*k)?", " ", text)
    for word in list(category and CATEGORY_SYNONYMS.get(category, []) or []) + list(FEATURES) + list(USE_CASE_KEYWORDS):
        keyword_text = keyword_text.replace(word, " ")
    tokens: list[str] = []
    for tok in re.findall(r"[a-z][a-z0-9\-']+", keyword_text):
        if tok in STOPWORDS or len(tok) < 3 or tok.isdigit() or tok in tokens:
            continue
        tokens.append(tok)

    parsed.category = category
    parsed.maximum_price = max_price
    parsed.minimum_price = min_price
    parsed.features = features
    parsed.use_case = use_case
    parsed.brands = brands
    parsed.device_brand = device_brand
    if device_brand:
        tokens.append(device_brand.lower())
    parsed.colour = colour
    parsed.material = material
    parsed.fit = fit
    parsed.gender = gender
    parsed.size = size
    parsed.keywords = tokens[:12]

    if any(w in text for w in ("which one", "should i", "worth", "is it", "does it", "can i", "what is the best", "or wait", "compare")):
        parsed.intent = "question"
    if any(w in text for w in ("only", "sirf", "show me only")) and not category and (brands or features or colour):
        parsed.intent = "refine"
    if parsed.category is None and (features or use_case or brands) and re.search(r"\b(with|having|wala|wali)\b", text) and not max_price:
        parsed.intent = "refine"

    if parsed.category is None and not features and not brands and not parsed.keywords and not max_price:
        parsed.intent = "unknown"

    # typo correction suggestion
    if parsed.category is None and parsed.keywords:
        vocab = list(DEFAULT_BRANDS) + [w for words in CATEGORY_SYNONYMS.values() for w in words] + [w for words in FEATURES.values() for w in words]
        suggestion = suggest_correction(raw, vocab)
        if suggestion and suggestion.lower() != raw.lower():
            parsed.corrected_query = suggestion

    return parsed


def suggest_correction(query: str, vocabulary: list[str]) -> str | None:
    words = query.split()
    changed = False
    out: list[str] = []
    vocab_lower = {v.lower(): v for v in vocabulary if " " not in v}
    for word in words:
        key = re.sub(r"[^a-z0-9]", "", word.lower())
        if len(key) < 4 or key in vocab_lower:
            out.append(word)
            continue
        close = difflib.get_close_matches(key, list(vocab_lower.keys()), n=1, cutoff=0.82)
        if close and close[0] != key:
            replacement = vocab_lower[close[0]]
            out.append(replacement)
            changed = True
        else:
            out.append(word)
    return " ".join(out) if changed else None


def merge_refinement(previous: dict[str, Any] | ParsedQuery | None, parsed: ParsedQuery, raw_query: str) -> ParsedQuery:
    """Merge a conversational refinement into the previous parsed query."""
    if previous is None:
        result = parsed
    else:
        prev = previous.to_dict() if isinstance(previous, ParsedQuery) else dict(previous)
        result = ParsedQuery(**{k: prev.get(k) for k in ParsedQuery.__dataclass_fields__ if k in prev})
        if prev.get("raw"):
            result.raw = prev["raw"] + " | " + parsed.raw if parsed.raw not in prev["raw"] else prev["raw"]

    text = raw_query.lower().strip()
    starts_only = bool(re.match(r"^(only|show only|just|sirf)\b", text))
    starts_show = bool(re.match(r"^(show|filter|sirf)\s+(only|me)?\b", text))

    if parsed.category:
        result.category = parsed.category
    if parsed.maximum_price:
        result.maximum_price = parsed.maximum_price
    if parsed.minimum_price:
        result.minimum_price = parsed.minimum_price
    if parsed.use_case:
        result.use_case = parsed.use_case
    for attr in ("colour", "material", "fit", "gender", "size", "device_brand"):
        val = getattr(parsed, attr)
        if val:
            setattr(result, attr, val)

    # brands: "only Sony and JBL" replaces the brand filter
    if parsed.brands:
        if starts_only or starts_show or "from" in text or "brands" in text or "wale" in text:
            result.brands = parsed.brands
        else:
            result.brands = list(dict.fromkeys(result.brands + parsed.brands))

    if parsed.features:
        if starts_only and len(parsed.features) == 1 and re.search(r"\b(ones|wale|wali|sirf)\b", text):
            result.features = parsed.features
        else:
            result.features = list(dict.fromkeys(result.features + parsed.features))

    # "wireless ones" after "only" -> handled by feature detection of "wireless"
    if re.search(r"\b(raise|increase)\s+(my\s+)?budget\b", text) and parsed.maximum_price is None:
        pass
    result.intent = "search" if result.category else parsed.intent
    if result.intent == "refine" and result.category:
        result.intent = "search"
    return result


# ---------------------------------------------------------------------------
# Text similarity helpers (used for ranking, semantic search and typo tolerant matching)
# ---------------------------------------------------------------------------

_SYNONYM_GROUPS = [
    {"earbuds", "earphone", "earphones", "tws", "buds"},
    {"headphones", "headset"},
    {"mic", "microphone", "calling"},
    {"battery", "backup"},
    {"anc", "noise", "cancellation"},
    {"shoes", "sneakers", "footwear"},
    {"tshirt", "tee"},
    {"fast", "quick", "charging", "charger"},
    {"cheap", "budget", "affordable", "sasta"},
    {"laptop", "notebook"},
    {"powerbank", "battery"},
]
_SYNONYM_MAP: dict[str, set[str]] = {}
for group in _SYNONYM_GROUPS:
    for word in group:
        _SYNONYM_MAP.setdefault(word, set()).update(group)


def tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
    expanded: list[str] = []
    for tok in tokens:
        if tok in STOPWORDS or len(tok) < 2:
            continue
        expanded.append(tok)
        if len(tok) > 3 and tok.endswith("s"):
            expanded.append(tok[:-1])
        if tok in _SYNONYM_MAP:
            expanded.extend(sorted(_SYNONYM_MAP[tok] - {tok}))
    return expanded


def text_vector(text: str) -> dict[str, float]:
    tokens = tokenize(text)
    vec: dict[str, float] = {}
    for tok in tokens:
        vec[tok] = vec.get(tok, 0.0) + 1.0
    norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
    return {k: v / norm for k, v in vec.items()}


def cosine_similarity(a: dict[str, float], b: dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b.get(k, 0.0) for k, v in a.items())


def semantic_similarity(query: str, text: str) -> float:
    return cosine_similarity(text_vector(query), text_vector(text))
