#!/usr/bin/env python3
"""
Analyze PoE2 unique prices and recommend which base types to show in loot filter.

Configurable thresholds:
  - MIN_EXALTS_PER_SQUARE: minimum value per inventory square to show (default 50)
  - IGNORE_SIZE: if True, ignore item size and just use flat minimum value
  - MIN_EXALTS_FLAT: flat minimum value when ignoring size (default 20)

Uses data from:
  - poe2_unique_prices.json (unique prices by base type)
  - poe2_unique_sizes.json (item dimensions)
  - poe2_currency_prices.json (exchange rates)
"""

import json
import os

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# ============================================================
# CONFIGURATION
# ============================================================

# Minimum exalts per square to show in filter
MIN_EXALTS_PER_SQUARE = 50

# Set True to ignore item size (e.g. league start)
IGNORE_SIZE = False

# Flat minimum exalts when ignoring size
MIN_EXALTS_FLAT = 20

# ============================================================

PRICES_PATH = os.path.join(SCRIPT_DIR, "poe2_unique_prices.json")
SIZES_PATH = os.path.join(SCRIPT_DIR, "poe2_unique_sizes.json")
CURRENCY_PATH = os.path.join(SCRIPT_DIR, "poe2_currency_prices.json")


def load_exalt_rate():
    """Get exalted orbs per divine from currency prices."""
    try:
        with open(CURRENCY_PATH) as f:
            prices = json.load(f)
        for item in prices:
            if item["name"] == "Exalted Orb":
                return 1.0 / item["divine_value"]  # exalts per divine
        return 235  # fallback
    except FileNotFoundError:
        return 235


def main():
    exalts_per_divine = load_exalt_rate()
    print(f"Exchange rate: 1 divine = {exalts_per_divine:.0f} exalted\n")

    with open(PRICES_PATH) as f:
        price_data = json.load(f)

    base_types = price_data["base_types"]

    show = []
    hide = []

    for base, info in base_types.items():
        squares = info["squares"]
        max_divine = info.get("max_price_divine") or 0
        max_exalts = max_divine * exalts_per_divine

        # Find which unique drives the max price
        best_unique = None
        best_price = 0
        for uname, udata in info["uniques"].items():
            p = udata.get("price_divine") or 0
            if p > best_price:
                best_price = p
                best_unique = uname

        if IGNORE_SIZE:
            threshold_exalts = MIN_EXALTS_FLAT
            meets = max_exalts >= threshold_exalts
        else:
            threshold_exalts = MIN_EXALTS_PER_SQUARE * squares
            meets = max_exalts >= threshold_exalts

        entry = {
            "base_type": base,
            "squares": squares,
            "best_unique": best_unique,
            "max_exalts": round(max_exalts, 1),
            "max_divine": round(max_divine, 4),
            "threshold_exalts": threshold_exalts,
            "exalts_per_square": round(max_exalts / squares, 1) if squares > 0 else 0,
            "num_uniques": len(info["uniques"]),
        }

        if meets:
            show.append(entry)
        else:
            hide.append(entry)

    # Sort show by exalts/square desc, hide by exalts desc
    show.sort(key=lambda x: x["exalts_per_square"], reverse=True)
    hide.sort(key=lambda x: x["max_exalts"], reverse=True)

    # Print results
    mode = "FLAT" if IGNORE_SIZE else "PER SQUARE"
    threshold = MIN_EXALTS_FLAT if IGNORE_SIZE else MIN_EXALTS_PER_SQUARE
    print(f"Mode: {mode}")
    print(f"Threshold: {threshold} exalted {'flat' if IGNORE_SIZE else 'per square'}")
    print()

    print("=" * 90)
    print(f"  SHOW ({len(show)} base types)")
    print("=" * 90)
    print(f"  {'Base Type':<30} {'Sq':>3} {'Best Unique':<25} {'Ex':>8} {'Ex/Sq':>7} {'Div':>8}")
    print("-" * 90)
    for e in show:
        print(
            f"  {e['base_type']:<30} {e['squares']:>3} "
            f"{(e['best_unique'] or '?'):<25} "
            f"{e['max_exalts']:>8.1f} {e['exalts_per_square']:>7.1f} "
            f"{e['max_divine']:>8.4f}"
        )

    print()
    print("=" * 90)
    print(f"  HIDE ({len(hide)} base types)")
    print("=" * 90)
    print(f"  {'Base Type':<30} {'Sq':>3} {'Best Unique':<25} {'Ex':>8} {'Ex/Sq':>7} {'Threshold':>10}")
    print("-" * 90)
    for e in hide[:30]:
        print(
            f"  {e['base_type']:<30} {e['squares']:>3} "
            f"{(e['best_unique'] or '?'):<25} "
            f"{e['max_exalts']:>8.1f} {e['exalts_per_square']:>7.1f} "
            f"{e['threshold_exalts']:>10}"
        )
    if len(hide) > 30:
        print(f"  ... and {len(hide) - 30} more")

    # Output filter-ready lists
    show_bases = sorted(e["base_type"] for e in show)
    hide_bases = sorted(e["base_type"] for e in hide)

    print()
    print("=" * 90)
    print("FILTER-READY BASE TYPES TO SHOW:")
    print("=" * 90)
    print('" "'.join(f'"{b}"' for b in show_bases))

    # Save analysis
    output = {
        "config": {
            "min_exalts_per_square": MIN_EXALTS_PER_SQUARE,
            "ignore_size": IGNORE_SIZE,
            "min_exalts_flat": MIN_EXALTS_FLAT,
            "exalts_per_divine": round(exalts_per_divine, 1),
        },
        "show": show,
        "hide": hide,
    }
    output_path = os.path.join(SCRIPT_DIR, "poe2_filter_analysis.json")
    with open(output_path, "w") as f:
        json.dump(output, f, indent=2)
    print(f"\nSaved analysis to {output_path}")


if __name__ == "__main__":
    main()
