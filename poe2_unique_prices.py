#!/usr/bin/env python3
"""
Fetch PoE2 unique item prices by name from official trade API.
Groups by base type (what the loot filter sees).
Saves progress so it can be resumed if interrupted.

Output format:
{
  "Heavy Belt": {
    "Headhunter": {"price_divine": 7.0, "listings": 50},
    "Wurm's Molt": {"price_divine": 0.004, "listings": 200}
  },
  ...
}
"""

import json
import os
import ssl
import sys
import tempfile
import urllib.request
import time
from datetime import datetime, timezone, timedelta

# Bypass SSL verification (needed on some macOS Python installs)
ssl._create_default_https_context = ssl._create_unverified_context

LEAGUE = "Fate%20of%20the%20Vaal"
SEARCH_URL = f"https://www.pathofexile.com/api/trade2/search/poe2/{LEAGUE}"
FETCH_URL = "https://www.pathofexile.com/api/trade2/fetch"

POESESSID = os.environ.get("POESESSID", "")
CF_CLEARANCE = os.environ.get("CF_CLEARANCE", "")
if not POESESSID:
    print("ERROR: Set POESESSID environment variable (from browser cookies)")
    print("  export POESESSID='your_session_id_here'")
    sys.exit(1)
COOKIES = f"POESESSID={POESESSID}"
if CF_CLEARANCE:
    COOKIES += f"; cf_clearance={CF_CLEARANCE}"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 6.0; Nexus 5 Build/MRA58N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Mobile Safari/537.36",
    "Content-Type": "application/json",
    "Cookie": COOKIES,
    "Referer": f"https://www.pathofexile.com/trade2/search/poe2/{LEAGUE}",
    "X-Requested-With": "XMLHttpRequest",
}
FETCH_HEADERS = {k: v for k, v in HEADERS.items() if k != "Content-Type"}

MAX_LISTING_AGE_DAYS = 3
MAX_FETCH_ITEMS = 10

SIZES_PATH = os.path.join(SCRIPT_DIR, "poe2_unique_sizes.json")
PROGRESS_PATH = os.path.join(tempfile.gettempdir(), "poe2_unique_prices_progress.json")
OUTPUT_PATH = os.path.join(SCRIPT_DIR, "poe2_unique_prices.json")
CURRENCY_PRICES_PATH = os.path.join(SCRIPT_DIR, "poe2_currency_prices.json")

# Trade API currency ID -> full currency name mapping
CURRENCY_ID_TO_NAME = {
    "divine": "Divine Orb",
    "chaos": "Chaos Orb",
    "exalted": "Exalted Orb",
    "regal": "Regal Orb",
    "alchemy": "Orb of Alchemy",
    "chance": "Orb of Chance",
    "vaal": "Vaal Orb",
    "gcp": "Gemcutter's Prism",
    "arcanist": "Arcanist's Etcher",
    "augmentation": "Orb of Augmentation",
    "transmutation": "Orb of Transmutation",
    "whetstone": "Blacksmith's Whetstone",
    "scrap": "Armourer's Scrap",
    "glassblower": "Glassblower's Bauble",
    "artificer": "Artificer's Orb",
    "annulment": "Orb of Annulment",
    "wisdom": "Scroll of Wisdom",
    "greater-exalted": "Greater Exalted Orb",
    "greater-chaos": "Greater Chaos Orb",
    "greater-jewellers": "Greater Jeweller's Orb",
    "lesser-jewellers": "Lesser Jeweller's Orb",
    "perfect-jewellers": "Perfect Jeweller's Orb",
    "perfect-chaos": "Perfect Chaos Orb",
    "perfect-exalted": "Perfect Exalted Orb",
    "perfect-regal": "Perfect Regal Orb",
    "perfect-augmentation": "Perfect Orb of Augmentation",
    "perfect-transmutation": "Perfect Orb of Transmutation",
    "greater-regal": "Greater Regal Orb",
    "greater-augmentation": "Greater Orb of Augmentation",
    "greater-transmutation": "Greater Orb of Transmutation",
    "chance-shard": "Chance Shard",
    "artificer-shard": "Artificer's Shard",
}

RATES = {}


def load_exchange_rates():
    """Load current exchange rates from poe2_currency_prices.json."""
    global RATES
    try:
        with open(CURRENCY_PRICES_PATH) as f:
            prices = json.load(f)

        # Build name -> divine_value lookup
        name_to_div = {}
        for item in prices:
            name_to_div[item["name"]] = item["divine_value"]

        # Map trade API currency IDs to divine values
        RATES["divine"] = 1.0
        for trade_id, full_name in CURRENCY_ID_TO_NAME.items():
            if full_name in name_to_div:
                RATES[trade_id] = name_to_div[full_name]

        print(f"Loaded {len(RATES)} exchange rates")
        print(f"  1 div = {1/RATES.get('chaos', 0.028):.0f} chaos, {1/RATES.get('exalted', 0.004):.0f} exalted")
    except FileNotFoundError:
        print("WARNING: poe2_currency_prices.json not found!")
        print("Run poe2_prices.py first to fetch currency rates.")
        RATES = {"divine": 1.0, "chaos": 0.028, "exalted": 0.004}


def price_to_divine(amount, currency):
    """Convert a price to divine orbs."""
    rate = RATES.get(currency, 0)
    if rate == 0:
        for k, v in RATES.items():
            if k in currency or currency in k:
                return amount * v
        return 0
    return amount * rate


def search_unique(name, base_type):
    """Search for a specific unique by name, sorted by price."""
    query = {
        "query": {
            "status": {"option": "securable"},
            "name": name,
            "type": base_type,
            "stats": [{"type": "and", "filters": [], "disabled": False}],
            "filters": {
                "misc_filters": {
                    "filters": {
                        "identified": {"option": "false"},
                    },
                    "disabled": False,
                },
                "type_filters": {
                    "filters": {
                        "rarity": {"option": "unique"}
                    },
                    "disabled": False,
                },
            },
        },
        "sort": {"price": "asc"},
    }

    data = json.dumps(query).encode()
    req = urllib.request.Request(SEARCH_URL, data=data, headers=HEADERS, method="POST")
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read())


def fetch_listings(result_ids, query_id, count=10):
    """Fetch item details for given result IDs."""
    ids = ",".join(result_ids[:count])
    url = f"{FETCH_URL}/{ids}?query={query_id}&realm=poe2"
    req = urllib.request.Request(url, headers=FETCH_HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read())


def analyze_listings(fetch_data):
    """
    From cheapest 10 listings:
    - Prefer recent (within 3 days) listings and average those
    - If no recent listings, average all 10 (stale but real prices)
    """
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=MAX_LISTING_AGE_DAYS)

    recent_prices = []
    all_prices = []
    for r in fetch_data.get("result", []):
        listing = r.get("listing", {})
        price_info = listing.get("price", {})
        indexed = listing.get("indexed", "")

        if not price_info or not indexed:
            continue

        try:
            listed_at = datetime.fromisoformat(indexed.replace("Z", "+00:00"))
        except ValueError:
            continue

        amount = price_info.get("amount", 0)
        currency = price_info.get("currency", "")
        div_val = price_to_divine(amount, currency)

        if div_val > 0:
            all_prices.append(div_val)
            if listed_at >= cutoff:
                recent_prices.append(div_val)

    if recent_prices:
        # Average recent listings
        prices = recent_prices
        avg = sum(prices) / len(prices)
    elif all_prices:
        # No recent listings - take cheapest only
        prices = [min(all_prices)]
        avg = prices[0]
    else:
        return None, 0
    return round(avg, 6), len(prices)


def load_progress():
    """Load progress from previous run."""
    if os.path.exists(PROGRESS_PATH):
        with open(PROGRESS_PATH) as f:
            return json.load(f)
    return {}


def save_progress(progress):
    """Save progress to disk."""
    with open(PROGRESS_PATH, "w") as f:
        json.dump(progress, f, indent=2)


def main():
    import sys
    fresh = "--fresh" in sys.argv

    if fresh:
        for path in [PROGRESS_PATH, OUTPUT_PATH]:
            if os.path.exists(path):
                os.remove(path)
                print(f"Deleted {os.path.basename(path)}")

    load_exchange_rates()

    # Load all uniques: name -> base_type
    with open(SIZES_PATH) as f:
        unique_sizes = json.load(f)

    print(f"Total uniques: {len(unique_sizes)}")

    # Load or start fresh
    progress = {} if fresh else load_progress()
    done_keys = set(progress.keys())
    print(f"Already done: {len(done_keys)}")

    remaining = [u for u in unique_sizes if u["name"] not in done_keys]
    print(f"Remaining: {len(remaining)}")
    print(f"Estimated time: ~{len(remaining) * 5 // 60} minutes\n")

    for i, item in enumerate(remaining):
        name = item["name"]
        base = item["base_type"]
        progress_str = f"[{len(done_keys) + i + 1}/{len(unique_sizes)}]"

        try:
            search_result = search_unique(name, base)
            result_ids = search_result.get("result", [])
            query_id = search_result.get("id", "")
            total = search_result.get("total", 0)

            if not result_ids:
                progress[name] = {
                    "base_type": base,
                    "price_divine": None,
                    "total_listings": 0,
                    "valid_listings": 0,
                }
                print(f"{progress_str} {name:<40} ({base}) NO LISTINGS")
                save_progress(progress)
                time.sleep(1)
                continue

            time.sleep(1.5)
            fetch_count = min(MAX_FETCH_ITEMS, len(result_ids))
            fetch_data = fetch_listings(result_ids, query_id, count=fetch_count)

            avg_price, valid_count = analyze_listings(fetch_data)

            progress[name] = {
                "base_type": base,
                "price_divine": avg_price,
                "total_listings": total,
                "valid_listings": valid_count,
            }

            if avg_price:
                print(f"{progress_str} {name:<40} ({base}) = {avg_price:.4f} div  [{valid_count}/{total}]")
            else:
                print(f"{progress_str} {name:<40} ({base}) NO RECENT  [{total} total]")

            save_progress(progress)
            time.sleep(4)

        except Exception as e:
            err_msg = str(e)
            print(f"{progress_str} {name:<40} ERROR: {err_msg}")

            if "429" in err_msg:
                print("  Rate limited! Waiting 65 seconds...")
                time.sleep(65)
            else:
                time.sleep(3)

    # Build final output grouped by base type
    by_base = {}
    for name, data in progress.items():
        base = data["base_type"]
        if base not in by_base:
            by_base[base] = {}
        by_base[base][name] = {
            "price_divine": data["price_divine"],
            "total_listings": data["total_listings"],
            "valid_listings": data["valid_listings"],
        }

    # Add size info
    sizes_by_base = {}
    for item in unique_sizes:
        if item["base_type"] not in sizes_by_base:
            sizes_by_base[item["base_type"]] = item["squares"]

    output = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "league": "Fate of the Vaal",
        "max_listing_age_days": MAX_LISTING_AGE_DAYS,
        "base_types": {},
    }

    for base, uniques in sorted(by_base.items()):
        output["base_types"][base] = {
            "squares": sizes_by_base.get(base, 0),
            "uniques": uniques,
        }

    with open(OUTPUT_PATH, "w") as f:
        json.dump(output, f, indent=2)

    print(f"\nDone! Saved to {OUTPUT_PATH}")
    print(f"Base types: {len(output['base_types'])}")


if __name__ == "__main__":
    main()
