#!/usr/bin/env python3
"""
PoE2 Loot Filter Generator.
Reads filter_template.filter (derived from v09 with {{PLACEHOLDER}} markers),
fills in market-driven sections from price data.
"""

import json
import os
import re
import sys
import subprocess
from datetime import datetime

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# ============================================================
# CONFIGURATION
# ============================================================

MIN_EXALTS_PER_SQUARE = 50
CALC_BY_SQUARE = True
MIN_EXALTS_FLAT = 20
TOLERANCE = 0.10
EXALTS_PER_DIVINE = 231

TEMPLATE_PATH = os.path.join(SCRIPT_DIR, "filter_template.filter")
CURRENCY_PRICES_PATH = os.path.join(SCRIPT_DIR, "poe2_currency_prices.json")
UNIQUE_PRICES_PATH = os.path.join(SCRIPT_DIR, "poe2_unique_prices.json")
UNIQUE_SIZES_PATH = os.path.join(SCRIPT_DIR, "poe2_unique_sizes.json")

today = datetime.now().strftime("%Y-%m-%d")

def _get_output_path():
    """Get output path, appending version suffix (v2, v3...) if file already exists."""
    base = os.path.join(SCRIPT_DIR, f"claude_{today}.filter")
    if not os.path.exists(base):
        return base
    v = 2
    while True:
        path = os.path.join(SCRIPT_DIR, f"claude_{today}_v{v}.filter")
        if not os.path.exists(path):
            return path
        v += 1

OUTPUT_PATH = _get_output_path()

UNIQUE_JEWEL_BASES = ["Diamond", "Emerald", "Ruby", "Sapphire", "Time-Lost Diamond", "Timeless Jewel"]
SILK_ROBE_OVERRIDE = True

# ============================================================
# TIER SYSTEM
# ============================================================

TIERS = [
    {"name": "T0", "min_div": 1000},
    {"name": "T1", "min_div": 20},
    {"name": "T2", "min_div": 1},
    {"name": "T3", "min_div": 0.217},  # ~50 ex
    {"name": "T4", "min_div": 0.0217}, # ~5 ex
]

TIER_STYLES = {
    "T0": {"font": 52, "text": "255 255 255 255", "border": "255 215 0 255", "bg": "120 0 0 255",
            "sound": "PlayAlertSound 6 300", "effect": "Red", "icon": "0 Red Star"},
    "T1": {"font": 45, "text": "0 0 0 255", "border": "200 150 0 255", "bg": "255 200 50 255",
            "sound": "PlayAlertSound 3 300", "effect": "Red", "icon": "0 Red Star"},
    "T2": {"font": 45, "text": "255 0 0 255", "border": "255 0 0 255", "bg": "255 255 255 255",
            "sound": "PlayAlertSound 1 300", "effect": "Red", "icon": "0 Red Star"},
    "T3": {"font": 42, "text": "0 0 0 255", "border": "200 100 80 255", "bg": "250 180 160 255",
            "sound": None, "effect": "Yellow", "icon": "1 Red Circle"},
    "T4": {"font": 40, "text": "180 160 120 255", "border": "140 120 80 255", "bg": "60 50 35 255",
            "sound": None, "effect": "Yellow", "icon": "1 Yellow Circle"},
}

MULTI_STYLE = {"font": 42, "text": "220 180 140 255", "border": "188 96 37 255",
               "bg": "70 30 10 255", "effect": "Brown", "icon": "1 Brown Star"}

JEWEL_STYLE = {"font": 45, "text": "255 255 255 255", "border": "255 175 0 255",
               "bg": "200 75 0 255", "sound": "PlayAlertSound 3 300",
               "effect": "Red", "icon": "0 Red Star"}

GEM_STYLE_BG = {"text": "180 220 180 255", "border": "100 160 100 255", "bg": "20 45 20 255"}

# Categories that go into the currency section (not runes/gems)
CURRENCY_CATEGORIES = {"Currency", "Essences", "Ritual", "Breach", "Delirium",
                        "Abyss", "Incursion", "Expedition", "Fragments"}

# ============================================================
# HELPERS
# ============================================================

def get_tier(divine_value):
    for tier in TIERS:
        if divine_value >= tier["min_div"] * (1 - TOLERANCE):
            return tier["name"]
    return None


def should_show_unique(price_ex, squares):
    if CALC_BY_SQUARE:
        threshold = MIN_EXALTS_PER_SQUARE * (1 - TOLERANCE)
        return price_ex / squares >= threshold if squares > 0 else price_ex >= threshold
    else:
        threshold = MIN_EXALTS_FLAT * (1 - TOLERANCE)
        return price_ex >= threshold


def fmt_basetype(bases):
    return " ".join(f'"{b}"' for b in sorted(bases))


def make_show_block(comment, conditions, style):
    lines = [f"Show # {comment}"]
    for c in conditions:
        lines.append(f"\t{c}")
    lines.append(f"\tSetFontSize {style['font']}")
    lines.append(f"\tSetTextColor {style['text']}")
    lines.append(f"\tSetBorderColor {style['border']}")
    lines.append(f"\tSetBackgroundColor {style['bg']}")
    if style.get("sound"):
        lines.append(f"\t{style['sound']}")
    if style.get("effect"):
        lines.append(f"\tPlayEffect {style['effect']}")
    if style.get("icon"):
        lines.append(f"\tMinimapIcon {style['icon']}")
    return "\n".join(lines)


def make_hide_block(comment, conditions):
    lines = [f"Hide # {comment}"]
    for c in conditions:
        lines.append(f"\t{c}")
    lines.append("\tSetFontSize 18")
    lines.append("\tDisableDropSound True")
    return "\n".join(lines)


# ============================================================
# DATA LOADING & CLASSIFICATION
# ============================================================

def load_data():
    global EXALTS_PER_DIVINE

    with open(CURRENCY_PRICES_PATH) as f:
        currency_prices = json.load(f)
    with open(UNIQUE_PRICES_PATH) as f:
        unique_data = json.load(f)
    with open(UNIQUE_SIZES_PATH) as f:
        unique_sizes = json.load(f)

    for p in currency_prices:
        if p["name"] == "Exalted Orb" and p["divine_value"] > 0:
            EXALTS_PER_DIVINE = round(1.0 / p["divine_value"])
            break

    TIERS[3]["min_div"] = 50 / EXALTS_PER_DIVINE
    TIERS[4]["min_div"] = 5 / EXALTS_PER_DIVINE

    return currency_prices, unique_data, unique_sizes


def classify_currency(currency_prices):
    """Classify currency items (excluding runes, gems, splinters) into tiers."""
    skip_names = {"Divine Orb", "Mirror of Kalandra", "Hinekora's Lock"}
    splinter_names = {"Breach Splinter", "Petition Splinter", "Runic Splinter", "Simulacrum Splinter"}
    skip_cats = {"Gems", "Uncut Gems", "Runes", "Soul Cores"}

    tiered = {}
    for item in currency_prices:
        name = item["name"]
        cat = item.get("category", "")
        if name in skip_names or name in splinter_names or cat in skip_cats:
            continue
        if cat not in CURRENCY_CATEGORIES:
            continue
        tier = get_tier(item["divine_value"])
        if tier:
            tiered.setdefault(tier, []).append(name)
    return tiered


def classify_runes(currency_prices):
    """Classify runes/soul cores into tiers."""
    tiered = {}
    for item in currency_prices:
        if item.get("category") not in ("Runes", "Soul Cores"):
            continue
        tier = get_tier(item["divine_value"])
        if tier:
            tiered.setdefault(tier, []).append(item["name"])
    return tiered


def classify_gems(currency_prices):
    """Classify gems. Returns boss_tiered, uncut_items."""
    min_div = (MIN_EXALTS_PER_SQUARE * (1 - TOLERANCE)) / EXALTS_PER_DIVINE

    boss_tiered = {}
    uncut_items = []

    for item in currency_prices:
        if item.get("category") == "Gems" and item["divine_value"] >= min_div:
            tier = get_tier(item["divine_value"])
            if tier:
                boss_tiered.setdefault(tier, []).append(item["name"])
        elif item.get("category") == "Uncut Gems" and item["divine_value"] >= min_div:
            uncut_items.append(item)

    return boss_tiered, uncut_items


def classify_uniques(unique_data, unique_sizes):
    """Classify unique bases into single/multi/hidden."""
    size_by_base = {}
    for item in unique_sizes:
        if item["base_type"] not in size_by_base:
            size_by_base[item["base_type"]] = item["squares"]

    single_bases = {}  # tier -> [bases]
    multi_bases = []
    jewel_bases = []

    for base, info in unique_data["base_types"].items():
        squares = info.get("squares") or size_by_base.get(base, 1)

        if SILK_ROBE_OVERRIDE and base == "Silk Robe":
            multi_bases.append(base)
            continue

        if base in UNIQUE_JEWEL_BASES:
            jewel_bases.append(base)
            continue

        non_zero = [(n, u.get("price_divine") or 0)
                     for n, u in info["uniques"].items()
                     if (u.get("price_divine") or 0) > 0]

        if not non_zero:
            continue

        best_div = max(p for _, p in non_zero)
        best_ex = best_div * EXALTS_PER_DIVINE

        if not should_show_unique(best_ex, squares):
            continue

        worst_div = min(p for _, p in non_zero)
        best_tier = get_tier(best_div)
        worst_tier = get_tier(worst_div)

        if best_tier and worst_tier:
            tier_names = [t["name"] for t in TIERS]
            best_idx = tier_names.index(best_tier)
            worst_idx = tier_names.index(worst_tier)
            if worst_idx - best_idx <= 1:
                single_bases.setdefault(best_tier, []).append(base)
            else:
                multi_bases.append(base)
        elif best_tier:
            multi_bases.append(base)

    return single_bases, multi_bases, jewel_bases


# ============================================================
# SECTION GENERATORS
# ============================================================

def gen_gold():
    lines = [
        "#===============================================================================================================",
        "# [[0100]] Gold",
        "#===============================================================================================================",
        "",
        make_hide_block("Gold hidden", ['Class == "Gold"']),
    ]
    return "\n".join(lines)


def gen_currency(tiered):
    lines = [
        "#===============================================================================================================",
        "# [[2400]] Currency (all types: regular, catalysts, essences, omens, emotions)",
        "#===============================================================================================================",
        f"# Generated {today} | 1 divine = {EXALTS_PER_DIVINE} exalted",
        "",
        # Mirror + Hinekora hardcoded
        make_show_block("Mirror + Hinekora", [
            'Class == "Incubators" "Stackable Currency"',
            'BaseType == "Hinekora\'s Lock" "Mirror of Kalandra"',
        ], {"font": 50, "text": "255 255 0 255", "border": "255 255 0 255",
            "bg": "100 0 150 255", "sound": "PlayAlertSound 6 300",
            "effect": "Red", "icon": "0 Red Star"}),
        "",
        # Divine hardcoded
        make_show_block("Divine Orb", [
            'Class == "Incubators" "Stackable Currency"',
            'BaseType == "Divine Orb"',
        ], TIER_STYLES["T2"]),
        "",
    ]

    # Tiered currency (includes essences, catalysts, omens, emotions, fragments, etc.)
    currency_classes = '"Incubators" "Stackable Currency" "Omen" "Map Fragments" "Pinnacle Keys" "Vault Keys"'
    for tier_name in ["T0", "T1", "T2", "T3", "T4"]:
        names = tiered.get(tier_name, [])
        if names:
            lines.append(make_show_block(f"Currency {tier_name} ({len(names)} items)", [
                f'Class == {currency_classes}',
                f"BaseType == {fmt_basetype(names)}",
            ], TIER_STYLES[tier_name]))
            lines.append("")

    # NOTE: Currency hide rule is in the template AFTER splinters/fragments sections
    # to avoid hiding splinters and fragments that share Stackable Currency class

    return "\n".join(lines)


def gen_runes(tiered):
    lines = [
        "#===============================================================================================================",
        "# [[1700]] Socketables - Runes and Soul Cores",
        "#===============================================================================================================",
        f"# Generated {today}",
        "",
    ]
    for tier_name in ["T0", "T1", "T2", "T3", "T4"]:
        names = tiered.get(tier_name, [])
        if names:
            lines.append(make_show_block(f"Runes/Cores {tier_name} ({len(names)} items)", [
                'Class == "Augment"',
                f"BaseType == {fmt_basetype(names)}",
            ], TIER_STYLES[tier_name]))
            lines.append("")

    lines.append(make_hide_block("Hide remaining runes/cores", ['Class == "Augment"']))
    return "\n".join(lines)


def gen_gems(boss_tiered, uncut_items):
    lines = [
        "#===============================================================================================================",
        "# [[2000]] Gems and Uncut Gems",
        "#===============================================================================================================",
        f"# Generated {today}",
        "",
    ]

    # Boss gems (skill/support gems with known names)
    for tier_name in ["T0", "T1", "T2", "T3", "T4"]:
        names = boss_tiered.get(tier_name, [])
        if names:
            lines.append(make_show_block(f"Boss gems {tier_name} ({len(names)} items)", [
                'Class == "Skill Gems" "Support Gems"',
                f"BaseType == {fmt_basetype(names)}",
            ], TIER_STYLES[tier_name]))
            lines.append("")

    # Uncut gems — exact level, cold green style
    for item in sorted(uncut_items, key=lambda x: x["divine_value"], reverse=True):
        tier_name = get_tier(item["divine_value"])
        if not tier_name:
            continue

        level_match = re.search(r"Level (\d+)", item["name"])
        gem_type_match = re.search(r"(Uncut \w+ Gem)", item["name"])
        if not (level_match and gem_type_match):
            continue

        style = {
            "font": TIER_STYLES[tier_name]["font"],
            "text": GEM_STYLE_BG["text"],
            "border": GEM_STYLE_BG["border"],
            "bg": GEM_STYLE_BG["bg"],
            "sound": TIER_STYLES[tier_name]["sound"],
            "effect": "Green",
            "icon": TIER_STYLES[tier_name]["icon"],
        }
        lines.append(make_show_block(f"{item['name']} ({item['divine_value']:.2f} div)", [
            f"GemLevel {level_match.group(1)}",
            f'BaseType "{gem_type_match.group(1)}"',
        ], style))
        lines.append("")

    # Hide remaining gems
    lines.append(make_hide_block("Hide remaining gems", [
        'Class == "Skill Gems" "Support Gems"',
    ]))
    lines.append("")
    lines.append(make_hide_block("Hide remaining uncut gems", [
        'BaseType "Uncut Skill Gem" "Uncut Support Gem" "Uncut Spirit Gem"',
    ]))

    return "\n".join(lines)


def gen_uniques(single_bases, multi_bases, jewel_bases):
    lines = [
        "#===============================================================================================================",
        "# [[2700]] Uniques",
        "#===============================================================================================================",
        f"# Generated {today}",
        "",
    ]

    # Jewels special style
    if jewel_bases:
        lines.append(make_show_block("Unique jewels (always show)", [
            "Rarity Unique",
            f"BaseType == {fmt_basetype(jewel_bases)}",
        ], JEWEL_STYLE))
        lines.append("")

    # Single-base by tier
    for tier_name in ["T0", "T1", "T2", "T3", "T4"]:
        bases = single_bases.get(tier_name, [])
        if bases:
            lines.append(make_show_block(f"Unique single-base {tier_name} ({len(bases)} bases)", [
                "Rarity Unique",
                f"BaseType == {fmt_basetype(bases)}",
            ], TIER_STYLES[tier_name]))
            lines.append("")

    # Multi-base (gamble items)
    if multi_bases:
        lines.append(make_show_block(f"Unique multi-base ({len(multi_bases)} bases — check manually)", [
            "Rarity Unique",
            f"BaseType == {fmt_basetype(multi_bases)}",
        ], MULTI_STYLE))
        lines.append("")

    # Hide remaining uniques
    lines.append(make_hide_block("Hide remaining uniques", ["Rarity Unique"]))
    return "\n".join(lines)


# ============================================================
# MAIN
# ============================================================

def generate_filter():
    currency_prices, unique_data, unique_sizes = load_data()
    print(f"Exchange rate: 1 divine = {EXALTS_PER_DIVINE} exalted")

    # Classify everything
    currency_tiered = classify_currency(currency_prices)
    runes_tiered = classify_runes(currency_prices)
    boss_gems, uncut_gems = classify_gems(currency_prices)
    single_bases, multi_bases, jewel_bases = classify_uniques(unique_data, unique_sizes)

    # Read template
    with open(TEMPLATE_PATH) as f:
        template = f.read()

    # Fill placeholders
    replacements = {
        "{{GOLD}}": gen_gold(),
        "{{RUNES}}": gen_runes(runes_tiered),
        "{{GEMS}}": gen_gems(boss_gems, uncut_gems),
        "{{CURRENCY}}": gen_currency(currency_tiered),
        "{{UNIQUES}}": gen_uniques(single_bases, multi_bases, jewel_bases),
    }

    result = template
    for placeholder, content in replacements.items():
        if placeholder in result:
            result = result.replace(placeholder, content)
        else:
            print(f"  WARNING: {placeholder} not found in template!")

    import tempfile
    tmp_path = os.path.join(tempfile.gettempdir(), f"claude_{today}_tmp.filter")
    with open(tmp_path, "w") as f:
        f.write(result)

    # Stats
    print(f"\nFilter generated: {tmp_path} (pending tests)")
    print(f"  Currency: {sum(len(v) for v in currency_tiered.values())} items shown")
    print(f"  Runes/Cores: {sum(len(v) for v in runes_tiered.values())} items shown")
    print(f"  Boss gems: {sum(len(v) for v in boss_gems.values())} items shown")
    print(f"  Uncut gems: {len(uncut_gems)} levels shown")
    print(f"  Unique single: {sum(len(v) for v in single_bases.values())} bases")
    print(f"  Unique multi: {len(multi_bases)} bases")
    print(f"  Unique jewels: {len(jewel_bases)} bases")

    validate_filter(result)
    return tmp_path


def validate_filter(content):
    """Check that critical items are handled correctly."""
    print("\n=== VALIDATION ===")
    errors = 0

    # Parse all blocks
    blocks = []
    current = None
    for line in content.split('\n'):
        if line.startswith('Show') or line.startswith('Hide'):
            if current:
                blocks.append(current)
            current = {"action": line[:4].strip(), "text": line, "lines": [line]}
        elif current and (line.startswith('\t') or line.startswith(' ')):
            current["lines"].append(line)
    if current:
        blocks.append(current)

    def find_item(name):
        for block in blocks:
            full = '\n'.join(block["lines"])
            if f'"{name}"' in full:
                has_sound = "PlayAlertSound" in full
                return block["action"], has_sound
        return None, False

    # Must SHOW
    must_show = [
        ("Mirror of Kalandra", True),
        ("Hinekora's Lock", True),
        ("Divine Orb", True),
        ("Diamond", True),       # jewel
        ("Breach Splinter", None),
        ("Cowardly Fate", None),
        ("Djinn Barya", True),
    ]

    for name, expect_sound in must_show:
        action, has_sound = find_item(name)
        if action is None:
            print(f"  FAIL: {name} — NOT FOUND in any block!")
            errors += 1
        elif action == "Hide":
            # Check if there's also a Show before the Hide
            found_show = False
            for block in blocks:
                full = '\n'.join(block["lines"])
                if f'"{name}"' in full and block["action"] == "Show":
                    found_show = True
                    has_sound = "PlayAlertSound" in full
                    break
            if not found_show:
                print(f"  FAIL: {name} — HIDDEN (should be shown)")
                errors += 1
            else:
                sound_str = " +sound" if has_sound else ""
                print(f"  OK: {name} — Show{sound_str}")
        else:
            sound_ok = expect_sound is None or has_sound == expect_sound
            sound_str = " +sound" if has_sound else ""
            status = "OK" if sound_ok else f"SOUND WRONG (expected {'yes' if expect_sound else 'no'})"
            print(f"  OK: {name} — Show{sound_str} {status}")

    # Must HIDE
    must_hide = ["Gold"]
    for name in must_hide:
        action, _ = find_item(name)
        if action == "Show":
            # Check class filter
            for block in blocks:
                full = '\n'.join(block["lines"])
                if '"Gold"' in full and 'Class' in full and block["action"] == "Hide":
                    print(f"  OK: {name} — Hidden (class filter)")
                    break
            else:
                print(f"  FAIL: {name} — shown (should be hidden)")
                errors += 1
        elif action == "Hide":
            print(f"  OK: {name} — Hidden")
        else:
            print(f"  WARN: {name} — not found (may be caught by class filter)")

    # No cyan/pink catch-all Show blocks
    for block in blocks:
        full = '\n'.join(block["lines"])
        if "0 255 255" in full and "255 0 255" in full and block["action"] == "Show":
            print(f"  FAIL: Cyan/Pink catch-all Show still exists!")
            errors += 1
            break

    # No Show catch-all restex
    for block in blocks:
        if block["action"] == "Show" and "restex" in block["text"]:
            print(f"  FAIL: Show catch-all restex still exists: {block['text'].strip()}")
            errors += 1

    if errors == 0:
        print(f"\n  All checks passed!")
    else:
        print(f"\n  {errors} FAILURES found!")


if __name__ == "__main__":
    tmp_path = generate_filter()

    # Run full filter test suite against tmp file
    print("\n=== RUNNING FILTER TESTS ===")
    test_result = subprocess.run(
        [sys.executable, os.path.join(SCRIPT_DIR, "test_filter.py"), tmp_path],
        cwd=SCRIPT_DIR,
    )
    if test_result.returncode != 0:
        os.remove(tmp_path)
        print(f"\nFilter tests FAILED! Temp file removed: {tmp_path}")
        sys.exit(1)

    # Tests passed — move to output
    import shutil
    shutil.move(tmp_path, OUTPUT_PATH)
    print(f"\nTests passed. Filter saved: {OUTPUT_PATH}")
