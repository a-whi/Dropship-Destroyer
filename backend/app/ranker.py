import math
from statistics import median
from typing import Any

from app.models import CandidateProduct

"""
This file contains functions for normalizing and selecting candidate products
from raw scraped data, including price conversion, rating parsing, and value scoring.
"""

# Optional rough FX fallback if API returns a non-target currency
USD_TO_AUD_RATE = 1.53
DEFAULT_UNRATED_SCORE = 4.0


def _to_target_currency(amount: float, item_currency: str, target_currency: str) -> float:
    src = (item_currency or target_currency).upper()
    dst = target_currency.upper()
    if src == dst:
        return round(amount, 2)
    # Convert via USD pivot if needed
    rates_to_usd = {"USD": 1.0, "AUD": 1.0 / USD_TO_AUD_RATE, "EUR": 1.08, "GBP": 1.27}
    if src in rates_to_usd and dst in rates_to_usd:
        usd_val = amount * rates_to_usd[src]
        return round(usd_val / rates_to_usd[dst], 2)
    return round(amount, 2)


def _parse_rating_0_to_5(raw_val: Any) -> float | None:
    if raw_val is None or raw_val == "":
        return None
    s = str(raw_val).strip().rstrip("%")
    try:
        num = float(s)
    except ValueError:
        return None
    if math.isnan(num) or num <= 0:
        return None
    # AliExpress often reports positive feedback percentage (e.g. 97.5%) or 0-5 stars
    if "%" in str(raw_val) or num > 5.0:
        return round(min(5.0, max(0.0, (num / 100.0) * 5.0)), 3)
    return round(min(5.0, max(0.0, num)), 3)


def _parse_orders(raw_val: Any) -> int:
    if raw_val is None:
        return 0
    try:
        return max(0, int(float(str(raw_val).replace(",", "").strip())))
    except ValueError:
        return 0


def _parse_price(raw_val: Any) -> float | None:
    if raw_val is None or raw_val == "":
        return None
    try:
        val = float(str(raw_val).replace(",", "").strip())
        return val if val > 0 else None
    except ValueError:
        return None


def _effective_rating(rating_score: float | None, fallback: float = DEFAULT_UNRATED_SCORE) -> float:
    return rating_score if (rating_score is not None and rating_score > 0) else fallback


def normalize_candidates(
    raw_items: list[dict[str, Any]],
    target_currency: str,
    max_candidates: int = 50,
) -> list[CandidateProduct]:
    limit = max(1, min(max_candidates, 100))
    candidates: list[CandidateProduct] = []

    for idx, item in enumerate(raw_items[:limit]):
        price_raw = _parse_price(
            item.get("target_sale_price")
            or item.get("sale_price")
            or item.get("app_sale_price")
            or item.get("original_price")
        )
        if price_raw is None:
            continue

        item_curr = (
            item.get("target_sale_price_currency")
            or item.get("currency")
            or target_currency
        )
        price = _to_target_currency(price_raw, str(item_curr), target_currency)
        rating_score = _parse_rating_0_to_5(item.get("evaluate_rate") or item.get("rating"))
        orders_count = _parse_orders(item.get("lastest_volume") or item.get("orders"))

        url = (
            item.get("promotion_link")
            or item.get("product_detail_url")
            or "https://www.aliexpress.com"
        )

        candidates.append(
            CandidateProduct(
                product_id=str(item.get("product_id") or f"item-{idx}"),
                title=str(item.get("product_title") or item.get("title") or "AliExpress Product").strip(),
                price=price,
                currency=target_currency,
                image_url=item.get("product_main_image_url") or item.get("image_url"),
                affiliate_url=str(url),
                rating_score=rating_score,
                raw_rating=str(item.get("evaluate_rate")) if item.get("evaluate_rate") is not None else None,
                orders_count=orders_count,
                value_score=None,
            )
        )
    return candidates


def _compute_value_score(item: CandidateProduct) -> float:
    # Use actual rating when present; otherwise use a neutral baseline so unreviewed items aren't dropped
    effective_rating = _effective_rating(item.rating_score)
    # Soften exponent (1.35 instead of 2.0) so low price still has strong weight when ratings are absent
    rating_factor = (effective_rating / 5.0) ** 1.35
    # Gentle order confidence boost (1.0x up to ~1.35x) without zeroing out 0-order listings
    sales_boost = 1.0 + min(0.35, math.log10(max(item.orders_count, 0) + 1) / 10.0)
    safe_price = max(item.price, 0.01)
    return round((rating_factor * sales_boost) / safe_price, 6)


def select_picks(
    raw_items: list[dict[str, Any]],
    target_currency: str,
    max_candidates: int = 50,
) -> tuple[CandidateProduct | None, CandidateProduct | None, CandidateProduct | None, list[str], int]:
    notes: list[str] = []
    pool = normalize_candidates(raw_items, target_currency, max_candidates=max_candidates)
    if not pool:
        return None, None, None, ["No valid priced products found in search results."], 0

    # 1. Cheapest (no review or sales filter)
    cheapest = min(pool, key=lambda c: c.price)

    # 2. Highest rated (prefers real ratings, then orders, then lower price; unrated items sort after rated ones)
    highest_rated = max(
        pool,
        key=lambda c: (
            c.rating_score if c.rating_score is not None else -1.0,
            c.orders_count,
            -c.price,
        ),
    )
    if highest_rated.rating_score is None:
        notes.append("No star/feedback ratings available on candidates; highest-rated pick fell back to top volume/price.")

    # 3. Best value across ALL valid priced candidates (unrated & 0-order items included via neutral fallback)
    unrated_count = sum(1 for c in pool if c.rating_score is None)
    for item in pool:
        item.value_score = _compute_value_score(item)

    best_value = max(pool, key=lambda c: c.value_score or 0.0)

    if unrated_count == len(pool):
        notes.append("No ratings reported on returned items; best value used a neutral 4.0/5 baseline with price and sales volume.")
    elif unrated_count > 0:
        notes.append(f"{unrated_count} of {len(pool)} candidates had no rating and used a neutral 4.0/5 baseline in value scoring.")

    return best_value, highest_rated, cheapest, notes, len(pool)