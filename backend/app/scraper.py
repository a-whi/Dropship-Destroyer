import ipaddress
import json
import re
import socket
from typing import Optional
from urllib.parse import urlparse, urlunparse

from bs4 import BeautifulSoup
import httpx

"""
This file contains functions for scraping product data from public e-commerce pages, 
including title, image, price, and currency. It also includes URL validation to 
prevent scraping private or local network addresses.
"""

PRIVATE_NETWORKS = [
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
]

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json,*/*;q=0.8",
    "Accept-Language": "en-AU,en;q=0.9",
}


def _shopify_json_url(url: str) -> str | None:
    parsed = urlparse(url)
    path = parsed.path.rstrip("/")
    if "/products/" in path and not path.endswith(".json"):
        json_path = f"{path}.json"
        return urlunparse(parsed._replace(path=json_path, query="", fragment=""))
    return None

class ScrapeError(Exception):
    pass


def validate_public_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ScrapeError("Please enter a valid http or https product URL.")

    hostname = parsed.hostname
    if not hostname:
        raise ScrapeError("Invalid URL hostname.")

    try:
        addr_info = socket.getaddrinfo(hostname, None)
    except socket.gaierror as exc:
        raise ScrapeError(f"Could not resolve domain '{hostname}'.") from exc

    for info in addr_info:
        ip_str = info[4][0]
        try:
            ip_obj = ipaddress.ip_address(ip_str)
            if any(ip_obj in net for net in PRIVATE_NETWORKS):
                raise ScrapeError("Private or local network URLs are not allowed.")
        except ValueError:
            continue

    return parsed.geturl()


def _parse_price_number(raw: Optional[str]) -> Optional[float]:
    if not raw:
        return None
    match = re.search(r"(\d[\d,]*\.?\d*)", str(raw).replace(",", ""))
    if not match:
        return None
    try:
        val = float(match.group(1))
        return val if val > 0 else None
    except ValueError:
        return None


def _extract_json_ld_product(soup: BeautifulSoup) -> dict:
    for script in soup.find_all("script", type="application/ld+json"):
        text = script.string or script.get_text() or ""
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            continue

        items = data if isinstance(data, list) else [data]
        for entry in items:
            if isinstance(entry, dict) and entry.get("@graph") and isinstance(entry["@graph"], list):
                items.extend(entry["@graph"])

        for obj in items:
            if not isinstance(obj, dict):
                continue
            obj_type = obj.get("@type")
            if obj_type == "Product" or (isinstance(obj_type, list) and "Product" in obj_type):
                offers = obj.get("offers", {})
                if isinstance(offers, list) and offers:
                    offers = offers[0]
                image = obj.get("image")
                if isinstance(image, list) and image:
                    image = image[0]
                if isinstance(image, dict):
                    image = image.get("url")
                return {
                    "title": obj.get("name"),
                    "image": image,
                    "price": offers.get("price") if isinstance(offers, dict) else None,
                    "currency": offers.get("priceCurrency") if isinstance(offers, dict) else None,
                }
    return {}


def _title_from_url_slug(url: str) -> Optional[str]:
    parsed = urlparse(url)
    segments = [seg for seg in parsed.path.split("/") if seg]
    if not segments:
        return None
    slug = segments[-1]
    slug = re.sub(r"\.(html?|php|aspx?)$", "", slug, flags=re.IGNORECASE)
    # Ignore pure numeric IDs like AliExpress /item/1005013539889247.html
    if slug.isdigit():
        return None
    cleaned = re.sub(r"[-_]+", " ", slug).strip()
    return cleaned.title() if len(cleaned) >= 3 else None

def _extract_fallback_price(soup: BeautifulSoup) -> Optional[float]:
    # 1. Check data-* price attributes (e.g. data-hk-price="$95.95", data-price="9595")
    for el in soup.find_all(True):
        for attr_name, attr_val in el.attrs.items():
            if "price" in attr_name.lower() and attr_name.startswith("data-"):
                parsed = _parse_price_number(str(attr_val))
                if parsed:
                    # Shopify data-price attributes are often in cents (e.g., 9595 -> 95.95)
                    if str(attr_val).strip().isdigit() and parsed >= 1000:
                        return round(parsed / 100.0, 2)
                    return parsed

    # 2. Check visible price elements
    for el in soup.select("[class*='price'], [id*='price'], [data-testid*='price']"):
        parsed = _parse_price_number(el.get_text(" ", strip=True))
        if parsed:
            return parsed

    return None

async def scrape_product_page(url: str, timeout_seconds: float = 8.0) -> dict:
    safe_url = validate_public_url(url)
    #slug_title = _title_from_url_slug(safe_url) # Added slug_title extraction for fallback title handling in case scraping fails or is blocked.
    shopify_url = _shopify_json_url(safe_url)
    if shopify_url:
        shopify_url = validate_public_url(shopify_url)

    try:
        async with httpx.AsyncClient(
            headers=BROWSER_HEADERS,
            follow_redirects=True,
            max_redirects=5,
            timeout=httpx.Timeout(timeout_seconds, connect=4.0),
        ) as client:
            if shopify_url:
                try:
                    s_resp = await client.get(shopify_url)
                    if s_resp.status_code == 200:
                        product = s_resp.json().get("product", {})
                        title = (product.get("title") or "").strip()
                        variants = product.get("variants") or []
                        price = _parse_price_number(variants[0].get("price")) if variants else None
                        images = product.get("images") or []
                        image_url = images[0].get("src") if images else (product.get("image") or {}).get("src")
                        if title:
                            return {
                                "title": title,
                                "price": price,
                                "currency": None,
                                "image_url": image_url,
                                "source_url": str(s_resp.url),
                            }
                except Exception:
                    pass  # Fall back to normal HTML scraping

            resp = await client.get(safe_url)
            if resp.status_code in (403, 429):
                slug_title = _title_from_url_slug(safe_url)
                if slug_title:
                    return {
                        "title": slug_title,
                        "image_url": None,
                        "price": None,
                        "currency": None,
                        "source_url": safe_url,
                        #"slug_title": slug_title,
                    }
                raise ScrapeError(
                    f"Store blocked automated page access (HTTP {resp.status_code}). "
                    "Try searching by product name instead."
                )
            resp.raise_for_status()
    except httpx.TimeoutException as exc:
        raise ScrapeError("Timed out while loading the product page.") from exc
    except httpx.HTTPError as exc:
        raise ScrapeError(f"Failed to fetch product page: {exc}") from exc

    soup = BeautifulSoup(resp.text, "html.parser")
    ld = _extract_json_ld_product(soup)

    og_title = soup.find("meta", property="og:title")
    og_image = soup.find("meta", property="og:image")
    og_price = soup.find("meta", property="product:price:amount")
    og_currency = soup.find("meta", property="product:price:currency")

    h1 = soup.find("h1")
    title = (
        ld.get("title")
        or (og_title.get("content") if og_title else None)
        or (h1.get_text(" ", strip=True) if h1 else None)
        or (soup.title.get_text(" ", strip=True) if soup.title else None)
    )

    image_url = ld.get("image") or (og_image.get("content") if og_image else None)

    price = _parse_price_number(
        str(ld.get("price")) if ld.get("price") is not None else (og_price.get("content") if og_price else None)
    )
    if price is None:
        price = _extract_fallback_price(soup)
  
    currency = (
        ld.get("currency")
        or (og_currency.get("content") if og_currency else None)
    )

    if not title:
        raise ScrapeError("Could not extract a product title from that page.")

    return {
        "title": str(title).strip(),
        "image_url": str(image_url).strip() if image_url else None,
        "price": price,
        "currency": str(currency).strip().upper() if currency else None,
        "source_url": str(resp.url),
        #"slug_title": slug_title, #Edit: Added slug_title to the returned dictionary for better debugging and fallback handling.
    }