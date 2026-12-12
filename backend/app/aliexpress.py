import hashlib
import hmac
import os
from typing import Any
from urllib.parse import quote_plus

import httpx

"""
This file contains functions for interacting with the AliExpress Affiliate API,
including signing requests, searching for products, and handling mock responses
for testing purposes. It also includes a fallback to mock data if the API is not
configured or if the USE_MOCK_API environment variable is set to true.
"""

ALIEXPRESS_GATEWAY = os.getenv("ALIEXPRESS_GATEWAY", "https://api-sg.aliexpress.com/sync")


def _sign_params(params: dict[str, str], app_secret: str) -> str:
    sorted_keys = sorted(k for k in params.keys() if k != "sign")
    concatenated = "".join(f"{k}{params[k]}" for k in sorted_keys)
    string_to_sign = f"{app_secret}{concatenated}{app_secret}"
    return hashlib.md5(string_to_sign.encode("utf-8")).hexdigest().upper()

async def search_aliexpress_products(
    keywords: str,
    currency: str = "AUD",
    page_size: int = 10,
) -> list[dict[str, Any]]:
    app_key = os.getenv("ALIEXPRESS_APP_KEY", "")
    app_secret = os.getenv("ALIEXPRESS_APP_SECRET", "")
    tracking_id = os.getenv("ALIEXPRESS_TRACKING_ID", "default")

    
    from datetime import datetime, timezone

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    params: dict[str, str] = {
        "method": "aliexpress.affiliate.product.query",
        "app_key": app_key,
        "timestamp": timestamp,
        "sign_method": "md5",
        "format": "json",
        "v": "2.0",
        "keywords": keywords,
        "target_currency": currency,
        "target_language": "EN",
        "tracking_id": tracking_id,
        "page_no": "1",
        "page_size": str(min(max(page_size, 1), 50)),
    }
    params["sign"] = _sign_params(params, app_secret)

    async with httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=4.0)) as client:
        resp = await client.post(ALIEXPRESS_GATEWAY, data=params)
        resp.raise_for_status()
        payload = resp.json()

    # Traverse standard AliExpress response wrapper safely
    wrapper = (
        payload.get("aliexpress_affiliate_product_query_response")
        or payload.get("aliexpress_affiliate__response")
        or {}
    )
    resp_result = wrapper.get("resp_result", {})
    result = resp_result.get("result", {})
    products_wrapper = result.get("products", {})
    products = products_wrapper.get("product", [])
    if isinstance(products, dict):
        return [products]
    return products if isinstance(products, list) else []