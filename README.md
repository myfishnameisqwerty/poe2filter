# poe2filter

Auto-generates a Path of Exile 2 loot filter based on real market prices.

## Setup

```bash
pip install aiohttp
```

## Usage

### Full refresh (first time or weekly)

```bash
cd poe2filter

# 1. Fetch currency prices (~5 sec, no auth needed)
python3 poe2_prices.py

# 2. Fetch unique prices (~30 min, needs trade API cookies)
#    Edit COOKIES in poe2_unique_prices.py first (see "Trade API Auth" below)
python3 poe2_unique_prices.py --fresh

# 3. Generate filter
python3 poe2_filter_generator.py
```

### Quick refresh (daily)

```bash
cd poe2filter
python3 poe2_prices.py && python3 poe2_filter_generator.py
```

### Resume interrupted unique price run

```bash
# Resumes from where it left off (no --fresh)
python3 poe2_unique_prices.py

```

Output: `claude_YYYY-MM-DD.filter` — copy to your PoE2 filter folder and select in-game.

### Trade API Auth

`poe2_unique_prices.py` needs valid cookies from pathofexile.com. To get them:

1. Open https://www.pathofexile.com/trade2/search/poe2/ in browser
2. Open DevTools (F12) → Network tab
3. Search for any item
4. Find a request to `api/trade2/search` → copy `Cookie` header
5. Update `COOKIES` variable in `poe2_unique_prices.py`

The `cf_clearance` cookie expires frequently. `POESESSID` lasts longer.

If the script gets rate limited (429 errors), it waits 65 seconds and resumes. If interrupted, just run again — progress is saved.

---

## Files

### Scripts

| Script | Purpose | Speed | Auth |
|--------|---------|-------|------|
| `poe2_prices.py` | Currency/essence/rune/gem prices | ~5 sec | None |
| `poe2_unique_prices.py` | Unique item prices by name | ~30 min | Trade cookies |
| `poe2_filter_generator.py` | Generate .filter from price data | Instant | None |
| `poe2_filter_analyzer.py` | Analyze prices, compare filters | Instant | None |

### Template

| File | Purpose |
|------|---------|
| `filter_template.filter` | Base template with `{{PLACEHOLDER}}` markers for dynamic sections |

Static rules (decorators, hiding layers, waystones, splinters, leveling, etc.) live in the template.
Dynamic sections (`{{GOLD}}`, `{{RUNES}}`, `{{GEMS}}`, `{{CURRENCY}}`, `{{UNIQUES}}`) are filled by the generator.

To change static rules, edit the template directly.

### Data files (auto-generated)

| File | Source |
|------|--------|
| `poe2_currency_prices.json` | poe2db.tw (all currency/essence/rune/gem/fragment prices) |
| `poe2_unique_prices.json` | pathofexile.com trade API (unique prices by base type) |
| `poe2_unique_sizes.json` | poe2db.tw + trade API (item inventory dimensions) |
| `poe2_unique_prices_progress.json` | Resume file for interrupted unique price runs |

---

## Configuration

Top of `poe2_filter_generator.py`:

```python
MIN_EXALTS_PER_SQUARE = 50   # Show/hide threshold for uniques
CALC_BY_SQUARE = True         # False = league start mode (flat threshold)
MIN_EXALTS_FLAT = 20          # Used when CALC_BY_SQUARE=False
TOLERANCE = 0.10              # 10% tolerance for borderline items
```

**League start**: Set `CALC_BY_SQUARE = False` — shows more items regardless of inventory size.

---

## Tiers

### Price Ranges

| Tier | Range | Font | Sound | Description |
|------|-------|------|-------|-------------|
| T0 | 1000+ divine | 52 | Sound 6 (loud) | Mirror-tier drops |
| T1 | 20-1000 divine | 45 | Sound 3 | High value |
| T2 | 1-20 divine | 45 | Sound 1 | Good value |
| T3 | 50ex - 1div | 42 | None | Decent |
| T4 | 5-50 exalted | 40 | None | Worth picking up |
| Hidden | <5 exalted | - | - | Not shown |

**No sound on anything below 1 divine.**

---

## Colors

### Drop Preview

How items look at each tier:

![T0](https://placehold.co/280x45/780000/FFFFFF.png?text=T0++Mirror+of+Kalandra&font=montserrat) 1000+ div
![T1](https://placehold.co/280x45/FFC832/000000.png?text=T1++Fracturing+Orb&font=montserrat) 20–1000 div
![T2](https://placehold.co/280x45/FFFFFF/FF0000.png?text=T2++Divine+Orb&font=montserrat) 1–20 div
![T3](https://placehold.co/280x45/FAB4A0/000000.png?text=T3++Greater+Jewellers&font=montserrat) 50 ex – 1 div
![T4](https://placehold.co/280x45/3C3223/B4A078.png?text=T4++Chaos+Orb&font=montserrat) 5–50 ex

![Multi](https://placehold.co/280x45/461E0A/DCB48C.png?text=Multi++Heavy+Belt&font=montserrat)
![Jewel](https://placehold.co/280x45/C84B00/FFFFFF.png?text=Jewel++Timeless+Jewel&font=montserrat)
![Gem](https://placehold.co/280x45/142D14/B4DCB4.png?text=Gem++Uncut+Skill+Gem&font=montserrat)
![Splinter](https://placehold.co/280x45/DC00FF/FFFFFF.png?text=Splinter++Breach+x20&font=montserrat)

### Currency & Single-Base Uniques

Items with deterministic value (you know what you're getting).

| Tier | Text | Border | Background |
|------|------|--------|------------|
| T0 | ![](https://placehold.co/16x16/FFFFFF/FFFFFF.png) `#FFFFFF` white | ![](https://placehold.co/16x16/FFD700/FFD700.png) `#FFD700` gold | ![](https://placehold.co/16x16/780000/780000.png) `#780000` dark red |
| T1 | ![](https://placehold.co/16x16/000000/000000.png) `#000000` black | ![](https://placehold.co/16x16/C89600/C89600.png) `#C89600` gold | ![](https://placehold.co/16x16/FFC832/FFC832.png) `#FFC832` gold |
| T2 | ![](https://placehold.co/16x16/FF0000/FF0000.png) `#FF0000` red | ![](https://placehold.co/16x16/FF0000/FF0000.png) `#FF0000` red | ![](https://placehold.co/16x16/FFFFFF/FFFFFF.png) `#FFFFFF` white |
| T3 | ![](https://placehold.co/16x16/000000/000000.png) `#000000` black | ![](https://placehold.co/16x16/C86450/C86450.png) `#C86450` | ![](https://placehold.co/16x16/FAB4A0/FAB4A0.png) `#FAB4A0` peach |
| T4 | ![](https://placehold.co/16x16/B4A078/B4A078.png) `#B4A078` | ![](https://placehold.co/16x16/8C7850/8C7850.png) `#8C7850` | ![](https://placehold.co/16x16/3C3223/3C3223.png) `#3C3223` dark brown |

### Multi-Base Uniques

Items where the base type has multiple uniques with a big price gap (could be treasure or trash). One flat style — "check this manually."

| | Text | Border | Background |
|-|------|--------|------------|
| Multi | ![](https://placehold.co/16x16/DCB48C/DCB48C.png) `#DCB48C` warm | ![](https://placehold.co/16x16/BC6025/BC6025.png) `#BC6025` brown-orange | ![](https://placehold.co/16x16/461E0A/461E0A.png) `#461E0A` dark brown |

Examples: Heavy Belt (Headhunter or trash), Gold Ring (Andvarius or trash)

### Unique Jewels

Always special style with sound, regardless of tier.

| | Text | Border | Background | Sound |
|-|------|--------|------------|-------|
| Jewel | ![](https://placehold.co/16x16/FFFFFF/FFFFFF.png) `#FFFFFF` white | ![](https://placehold.co/16x16/FFAF00/FFAF00.png) `#FFAF00` gold | ![](https://placehold.co/16x16/C84B00/C84B00.png) `#C84B00` orange | Sound 3 |

Applies to: Diamond, Emerald, Ruby, Sapphire, Time-Lost Diamond, Timeless Jewel

### Gems (open-world uncut)

Cold green style, tiered by price. Exact `GemLevel` match (not >=).

| | Text | Border | Background |
|-|------|--------|------------|
| Gem | ![](https://placehold.co/16x16/B4DCB4/B4DCB4.png) `#B4DCB4` cold green | ![](https://placehold.co/16x16/64A064/64A064.png) `#64A064` | ![](https://placehold.co/16x16/142D14/142D14.png) `#142D14` dark green |

### Splinters

Always shown, tiered by stack size:

| Stack | Font | Style |
|-------|------|-------|
| 20+ | 45 | ![](https://placehold.co/16x16/FFFFFF/FFFFFF.png) `#FFFFFF` text, ![](https://placehold.co/16x16/DC00FF/DC00FF.png) `#DC00FF` bg |
| 8+ | 45 | ![](https://placehold.co/16x16/000000/000000.png) `#000000` text, ![](https://placehold.co/16x16/DC00FF/DC00FF.png) `#DC00FF` bg |
| 4+ | 42 | ![](https://placehold.co/16x16/000000/000000.png) `#000000` text, ![](https://placehold.co/16x16/B04BE1/B04BE1.png) `#B04BE1` bg |
| 2+ | 40 | ![](https://placehold.co/16x16/C84BC8/C84BC8.png) `#C84BC8` text, no bg |
| 1 | 38 | ![](https://placehold.co/16x16/C84BC8/C84BC8.png) `#C84BC8` text, no bg |

Sound only if stack value > 1 divine.

---

## Show/Hide Logic

### Currency
Show if price >= 5 exalted (with 10% tolerance = 4.5 ex).

### Uniques
1. Ignore uniques with 0 or null price
2. Show base type if best unique's `price_ex / squares >= 45` (50 with 10% tolerance)
3. **Single style**: lowest and highest priced uniques within 1 tier of each other
4. **Multi style**: tier gap > 1 (gamble)

### Special Rules

| Item | Rule |
|------|------|
| Mirror / Hinekora's Lock | Hardcoded T0, font 50, ![](https://placehold.co/16x16/FFFF00/FFFF00.png) `#FFFF00` / ![](https://placehold.co/16x16/640096/640096.png) `#640096` bg, sound 6 |
| Divine Orb | Hardcoded T2 |
| Silk Robe (Temporalis) | Forced multi-base (rare drop, many false positives) |
| Djinn Barya ilvl 86+ | T1 style (20+ div value) |
| Splinters | Always shown, stack-size colors |
| Waystones T15+ | Shown, no sound |
| Chancing bases | Heavy Belt, Tribal Mask (Normal rarity), ![](https://placehold.co/16x16/7DFF59/7DFF59.png) `#7DFF59` green style |
| Quality 30 + ilvl 82+ | T2 style |
| Extra sockets + ilvl 82+ | T1 style |
| T5 magic bases | Custom list (see below), no sound |
| Tablets / Logbooks | Shown with sound |
| Gold | Hidden |

### T5 Magic Bases

Akoyan Spear, Chiming Staff, Dueling Wand, Maji Talisman, Obliterator Bow, Omen Sceptre, Rattling Sceptre, Reaping Staff, Sacred Focus, Tasalian Focus, Vile Robe, Visceral Quiver, Voltaic Staff

---

## Filter Section Order

The template processes items in this order (first match wins):

1. Gold (hidden)
2. Exotic bases (breach rings, kalandra items, sanctum keys)
3. Exceptional items (quality 30, extra sockets, chancing bases)
4. Identified mods (recombinator prefixes)
5. Rare item decorators (Continue rules)
6. Custom T5 magic bases
7. Normal/magic/rare hiding layers
8. High unidentified mod tier
9. Endgame flasks & charms
10. Normal & magic endgame crafting
11. Hide layers 1 & 2
12. Rare jewellery & gear tiering
13. **Runes & Soul Cores** _(market-driven)_
14. Jewels (corrupted 5-mod)
15. Relics
16. **Gems & Uncut Gems** _(market-driven)_
17. Waystones
18. **Currency** _(market-driven)_
19. Misc map-like (logbooks, pinnacle keys, vault keys)
20. **Uniques** _(market-driven)_
21. Splinters, tablets, fragments
22. Misc map items (Djinn Barya, ultimatum, trial keys)
23. Remaining currency (hidden)
24. Leveling rules
25. Catch-all Hide
