#!/usr/bin/env python3
"""
Fetch PoE2 currency prices from poe2db.tw (individual item pages for accuracy).
Uses exalted price when available (more accurate for sub-divine items).
Async for speed.
"""

import asyncio
import json
import os
import re
import ssl
import aiohttp

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

SSL_CTX = ssl.create_default_context()
SSL_CTX.check_hostname = False
SSL_CTX.verify_mode = ssl.CERT_NONE

HEADERS = {"User-Agent": "Mozilla/5.0"}
OUTPUT_PATH = os.path.join(SCRIPT_DIR, "poe2_currency_prices.json")
BASE_URL = "https://poe2db.tw/us"

CATEGORIES = {
    "Currency": "Economy_Currency",
    "Essences": "Economy_Essences",
    "Fragments": "Economy_Fragments",
    "Runes": "Economy_Runes",
    "Breach": "Economy_Breach",
    "Delirium": "Economy_Delirium",
    "Expedition": "Economy_Expedition",
    "Ritual": "Economy_Ritual",
    "Soul Cores": "Economy_Soul_Cores",
    "Abyss": "Economy_Abyss",
    "Incursion": "Economy_Incursion",
    "Gems": "Economy_Gems",
    "Uncut Gems": "Economy_Uncut_Gems",
}

CATEGORY_SLUGS = set(CATEGORIES.values())
MAX_CONCURRENT = 20
EXALTS_PER_DIVINE = 235  # updated at runtime


async def fetch_page(session, path):
    """Fetch a poe2db page."""
    url = f"{BASE_URL}/{path}"
    async with session.get(url) as resp:
        return await resp.text()


def get_item_links_from_html(html, cat_name):
    """Parse item names and slugs from a category list page."""
    rows = re.findall(r"<tr><td>(.*?)</td><td>(.*?)</td>", html, re.DOTALL)
    items = []
    for name_cell, _ in rows:
        name_match = re.search(r"/>([^<]+)</a>", name_cell)
        if not name_match:
            continue
        item_name = name_match.group(1).strip()
        link_match = re.search(r'href="(Economy_[a-z][\w-]+)"', name_cell)
        if not link_match:
            continue
        slug = link_match.group(1)
        if slug in CATEGORY_SLUGS:
            continue
        items.append({"name": item_name, "slug": slug, "category": cat_name})
    return items


def parse_price_from_html(html):
    """Extract price from an individual item page."""
    idx = html.find("24h Value")
    if idx == -1:
        return None

    chunk = html[idx: idx + 3000]
    prices = re.findall(
        r'([\d,.]+)\s*<a[^>]*href="Economy_([^"]+)"[^>]*>(?:<img[^>]*/>)?([^<]*)</a>\s*<i[^>]*>[^<]*</i>\s*([\d,.]+)',
        chunk,
    )

    divine_value = None
    exalted_value = None
    raw_price = None

    for left_amt, href, _, right_amt in prices:
        left = float(left_amt.replace(",", ""))
        right = float(right_amt.replace(",", ""))

        if "divine" in href:
            divine_value = left / right
            if raw_price is None:
                raw_price = f"{left_amt} divine per {right_amt}"
        elif "exalted" in href:
            exalted_value = left / right
            raw_price = f"{left_amt} exalted per {right_amt}"
        elif "chaos" in href:
            if divine_value is None:
                divine_value = (left / right) / 35
                raw_price = f"{left_amt} chaos per {right_amt}"

    if exalted_value is not None:
        final_divine = exalted_value / EXALTS_PER_DIVINE
    elif divine_value is not None:
        final_divine = divine_value
    else:
        return None

    return {"divine_value": round(final_divine, 6), "raw_price": raw_price}


async def fetch_item_price(session, sem, item):
    """Fetch a single item's price with concurrency control."""
    async with sem:
        try:
            html = await fetch_page(session, item["slug"])
            price = parse_price_from_html(html)
            if price:
                ex = price["divine_value"] * EXALTS_PER_DIVINE
                print(f"  {item['name']:<40} {ex:>8.1f} ex  ({price['raw_price']})")
                return {
                    "name": item["name"],
                    "category": item["category"],
                    "divine_value": price["divine_value"],
                    "raw_price": price["raw_price"],
                }
            else:
                print(f"  {item['name']:<40} NO PRICE")
                return None
        except Exception as e:
            print(f"  {item['name']:<40} ERROR: {e}")
            return None


async def main():
    global EXALTS_PER_DIVINE

    connector = aiohttp.TCPConnector(ssl=SSL_CTX, limit=MAX_CONCURRENT)
    async with aiohttp.ClientSession(headers=HEADERS, connector=connector) as session:

        # Step 1: Fetch all category list pages concurrently
        all_slugs = []
        cat_tasks = []
        for cat_name, cat_url in CATEGORIES.items():
            cat_tasks.append((cat_name, fetch_page(session, cat_url)))

        for cat_name, coro in cat_tasks:
            try:
                html = await coro
                items = get_item_links_from_html(html, cat_name)
                all_slugs.extend(items)
                print(f"[{cat_name}] {len(items)} items")
            except Exception as e:
                print(f"[{cat_name}] ERROR: {e}")

        print(f"\nTotal items to fetch: {len(all_slugs)}")

        # Get exalted rate
        try:
            html = await fetch_page(session, "Economy_exalted")
            price = parse_price_from_html(html)
            if price and price["divine_value"] > 0:
                EXALTS_PER_DIVINE = round(1.0 / price["divine_value"])
                print(f"Exalted rate: 1 divine = {EXALTS_PER_DIVINE} exalted\n")
        except Exception:
            print(f"Using default exalted rate: {EXALTS_PER_DIVINE}\n")

        # Step 2: Fetch all item pages concurrently
        sem = asyncio.Semaphore(MAX_CONCURRENT)
        tasks = [fetch_item_price(session, sem, item) for item in all_slugs]
        results = await asyncio.gather(*tasks)

    # Filter and sort
    all_items = [r for r in results if r is not None]
    all_items.sort(key=lambda x: x["divine_value"], reverse=True)

    with open(OUTPUT_PATH, "w") as f:
        json.dump(all_items, f, indent=2)

    print(f"\nSaved {len(all_items)} items to {OUTPUT_PATH}")


if __name__ == "__main__":
    asyncio.run(main())
