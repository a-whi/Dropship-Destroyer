import html
import re

"""
This file contains functions for cleaning and normalizing 
product titles for search queries and comparisons.
"""

HYPE_WORDS = {
    "official", "original", "authentic", "genuine", "premium", "luxury",
    "deluxe", "ultra", "pro", "max", "plus", "magic", "miracle", "viral",
    "trending", "bestseller", "best", "seller", "new", "hot", "sale",
    "discount", "free", "shipping", "fast", "express", "limited", "edition",
    "exclusive", "must", "have", "musthave", "cozy", "cute", "awesome",
    "smart", "portable", "mini", "style", "version", "type", "set", "pack",
}

STOP_WORDS = {
    "the", "a", "an", "and", "or", "for", "with", "of", "to", "in", "on",
    "by", "from", "at", "is", "it", "your", "you",
}

SPEC_TOKEN_RE = re.compile(r"^\d+(?:\.\d+)?(?:mm|cm|m|kg|g|oz|lb|lbs|ml|l|w|v|mah|ah|gb|tb|inch|in|x)$")
NUMBER_RE = re.compile(r"^\d+(?:\.\d+)?$")


def clean_product_title(raw_title: str) -> str:
    # Decode entities and strip HTML tags if any leaked in
    text = html.unescape(raw_title)
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.lower()

    # Keep letters, numbers, and spaces; strip punctuation/symbols
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    tokens = text.split()
    kept: list[str] = []

    for tok in tokens:
        if tok in STOP_WORDS or tok in HYPE_WORDS:
            continue
        # Keep numbers/specs or alphabetic product words (length >= 2)
        if SPEC_TOKEN_RE.match(tok) or NUMBER_RE.match(tok) or len(tok) >= 2:
            kept.append(tok)

    # Deduplicate while preserving order
    deduped = list(dict.fromkeys(kept))
    return " ".join(deduped) if deduped else text


def build_fallback_queries(raw_title: str) -> list[str]:
    cleaned = clean_product_title(raw_title)
    words = cleaned.split()
    queries: list[str] = []

    if cleaned:
        # Tier 1: Up to 6 cleaned keywords (most specific)
        queries.append(" ".join(words[:6]))

    if len(words) > 3:
        # Tier 2: Up to 3 core keywords
        queries.append(" ".join(words[:3]))

    if len(words) > 2:
        # Tier 3: Last 2 words (often the core noun + main modifier, e.g., "massage slippers")
        queries.append(" ".join(words[-2:]))

    # Also include raw lowercase fallback if nothing else was produced
    raw_fallback = re.sub(r"[^a-z0-9\s]", " ", raw_title.lower()).strip()
    raw_fallback = re.sub(r"\s+", " ", raw_fallback)
    if raw_fallback and len(queries) < 2:
        queries.append(raw_fallback[:60])

    return list(dict.fromkeys(q for q in queries if q))