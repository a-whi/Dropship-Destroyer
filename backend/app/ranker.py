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


def normalize_candidates(raw_items: list[dict[str, Any]], target_currency: str) -> list[CandidateProduct]:
    candidates: list[CandidateProduct] = []
    for idx, item in enumerate(raw_items[:10]):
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


def select_picks(
    raw_items: list[dict[str, Any]],
    target_currency: str,
) -> tuple[CandidateProduct | None, CandidateProduct | None, CandidateProduct | None, list[str], int]:
    notes: list[str] = []
    top_10 = normalize_candidates(raw_items, target_currency)
    if not top_10:
        return None, None, None, ["No valid priced products found in top results."], 0

    # 1. Cheapest (no review guardrail)
    cheapest = min(top_10, key=lambda c: c.price)

    # 2. Highest rated (no review/sales guardrail; items without ratings sort last)
    highest_rated = max(
        top_10,
        key=lambda c: (
            c.rating_score if c.rating_score is not None else -1.0,
            c.orders_count,
            -c.price,
        ),
    )

    # 3. Best price-to-rating (remove items with no review; factor in sales volume)
    reviewed_pool = [c for c in top_10 if c.rating_score is not None]
    with_sales_pool = [c for c in reviewed_pool if c.orders_count > 0]
    ratio_pool = with_sales_pool if with_sales_pool else reviewed_pool

    best_value: CandidateProduct | None = None
    if ratio_pool:
        for item in ratio_pool:
            # Sales confidence multiplier (1.0x up to ~1.5x for high order volume)
            sales_boost = 1.0 + min(0.5, math.log10(item.orders_count + 1) / 6.0)
            # Higher rating and sales_boost over lower price => higher value_score
            score = ((item.rating_score or 0.0) ** 2) * sales_boost / item.price
            item.value_score = round(score, 4)
        best_value = max(ratio_pool, key=lambda c: c.value_score or 0.0)
    else:
        # Fallback if none of the top 10 have a review: pick item closest to median price
        med_price = median(c.price for c in top_10)
        best_value = min(top_10, key=lambda c: abs(c.price - med_price))
        notes.append("No reviewed items in top 10; selected median-priced item for best value fallback.")

    return best_value, highest_rated, cheapest, notes, len(top_10)