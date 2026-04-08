# PoE2 Filter Generator

Auto-generates a Path of Exile 2 loot filter based on real market prices from poe2db.tw and the official trade API.

## Architecture

Template-based pipeline: `filter_template.filter` contains all static rules with `{{PLACEHOLDER}}` markers. The generator reads price JSONs, classifies items into tiers, fills placeholders, validates, runs tests, and outputs `claude_YYYY-MM-DD.filter`.

```
poe2db.tw ──> poe2_prices.py ──> poe2_currency_prices.json ─┐
                                                              ├──> poe2_filter_generator.py ──> claude_YYYY-MM-DD.filter
trade API ──> poe2_unique_prices.py ──> poe2_unique_prices.json ┘
                                        poe2_unique_sizes.json ──┘
```

The generator writes to a temp file first, runs `test_filter.py` against it, and only moves to final output if all tests pass. If the output file already exists, it appends `_v2`, `_v3`, etc.

## Files

| File | Purpose | Notes |
|------|---------|-------|
| `filter_template.filter` | Base template (~76k tokens) with static rules + `{{GOLD}}`, `{{RUNES}}`, `{{GEMS}}`, `{{CURRENCY}}`, `{{UNIQUES}}` placeholders | First-match-wins order. Edit directly for static rule changes |
| `poe2_filter_generator.py` | Main generator: loads data, classifies items, fills template, validates, runs tests | Config at top: `MIN_EXALTS_PER_SQUARE`, `CALC_BY_SQUARE`, `TOLERANCE`, `EXALTS_PER_DIVINE` |
| `poe2_prices.py` | Async scraper for poe2db.tw — fetches all currency/essence/rune/gem/fragment prices | ~5 sec, no auth. Uses aiohttp with SSL verification disabled. 20 concurrent requests |
| `poe2_unique_prices.py` | Trade API scraper for unique prices by base type | ~30 min, needs `POESESSID` env var. Rate-limited (sleeps 4s between requests, 65s on 429). Saves progress for resume |
| `poe2_filter_analyzer.py` | Standalone analysis: prints show/hide recommendations for unique bases | Reads same JSON files, outputs `poe2_filter_analysis.json` |
| `filter_preview.py` | Generates HTML visual preview of all Show rules | Opens in browser. Imports `parse_filter` from `test_filter.py` |
| `test_filter.py` | Filter validation: ~100 must-show items, ~17 must-hide items, checks for sound on hide rules | Run automatically by generator. Can also run standalone |

### Data files (auto-generated, not in git)

| File | Source |
|------|--------|
| `poe2_currency_prices.json` | Array of `{name, category, divine_value, raw_price}` from poe2db.tw |
| `poe2_unique_prices.json` | `{base_types: {BaseName: {squares, uniques: {UniqueName: {price_divine, total_listings, valid_listings}}}}}` |
| `poe2_unique_sizes.json` | Array of `{name, base_type, squares}` from poe2db.tw + trade API |
| `poe2_unique_prices_progress.json` | Resume file for interrupted unique price runs |

## Workflow

- **Daily**: `python3 poe2_prices.py && python3 poe2_filter_generator.py`
- **Weekly**: also run `POESESSID=xxx python3 poe2_unique_prices.py --fresh`
- **Static rule changes**: edit `filter_template.filter` directly
- **Preview**: `python3 filter_preview.py` (opens HTML in browser)

## Tier System

| Tier | Range | Font | Sound | Min divine_value |
|------|-------|------|-------|-----------------|
| T0 | 1000+ div | 52 | Sound 6 | 1000 |
| T1 | 20-1000 div | 45 | Sound 3 | 20 |
| T2 | 1-20 div | 45 | Sound 1 | 1 |
| T3 | 50ex-1div | 42 | None | 50/EXALTS_PER_DIVINE |
| T4 | 5-50ex | 40 | None | 5/EXALTS_PER_DIVINE |

**No sound below 1 divine.** All thresholds have 10% tolerance (e.g., T4 threshold is actually 4.5 ex).

## Key Classification Logic

### Currency (`classify_currency`)
- Filters by `CURRENCY_CATEGORIES`: Currency, Essences, Ritual, Breach, Delirium, Abyss, Incursion, Expedition, Fragments
- Skips: Divine Orb, Mirror, Hinekora's Lock (hardcoded), splinters, Runes/Soul Cores/Gems (separate sections)

### Runes (`classify_runes`)
- Category "Runes" or "Soul Cores" only
- Tiered by price, hide block at end for remaining

### Gems (`classify_gems`)
- Boss gems (category "Gems"): named skill/support gems, tiered by price
- Uncut gems (category "Uncut Gems"): exact `GemLevel` match (NOT >=), cold green style
- Both require price >= MIN_EXALTS_PER_SQUARE threshold

### Uniques (`classify_uniques`)
- **Show threshold**: `price_ex / squares >= 45` (50 with 10% tolerance), or flat 20ex when `CALC_BY_SQUARE=False`
- **Single-base**: all non-zero-priced uniques on the base are within 1 tier of each other -> styled by best tier
- **Multi-base**: tier gap > 1 between best and worst non-zero unique -> flat brown-orange "check manually" style
- **Jewel bases**: Diamond, Emerald, Ruby, Sapphire, Time-Lost Diamond, Timeless Jewel -> always special orange/gold style with Sound 3
- **Silk Robe**: hardcoded as multi-base (Temporalis is rare, many false positives)

## Colors

### Currency & Single-Base Uniques
| Tier | Text | Border | Background |
|------|------|--------|------------|
| T0 | 255 255 255 (white) | 255 215 0 (gold) | 120 0 0 (dark red) |
| T1 | 0 0 0 (black) | 200 150 0 (gold) | 255 200 50 (gold) |
| T2 | 255 0 0 (red) | 255 0 0 (red) | 255 255 255 (white) |
| T3 | 0 0 0 (black) | 200 100 80 | 250 180 160 (peach) |
| T4 | 180 160 120 | 140 120 80 | 60 50 35 (dark brown) |

### Special Styles
| Style | Text | Border | Background |
|-------|------|--------|------------|
| Multi-base | 220 180 140 | 188 96 37 | 70 30 10 |
| Jewels | 255 255 255 | 255 175 0 | 200 75 0 |
| Gems | 180 220 180 | 100 160 100 | 20 45 20 |
| Mirror/Hinekora | 255 255 0 | 255 255 0 | 100 0 150 |

### Splinters (always shown, purple, stack-size tiered)
| Stack | Font | Text | Background |
|-------|------|------|------------|
| 20+ | 45 | white | DC00FF |
| 8+ | 45 | black | DC00FF |
| 4+ | 42 | black | B04BE1 |
| 2+ | 40 | C84BC8 | none |
| 1 | 38 | C84BC8 | none |

## Filter Section Order (first match wins)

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
13. **{{RUNES}}** — Runes & Soul Cores (market-driven)
14. Jewels (corrupted 5-mod)
15. Relics
16. **{{GEMS}}** — Gems & Uncut Gems (market-driven)
17. Waystones
18. **{{CURRENCY}}** — Currency (market-driven)
19. Misc map-like (logbooks, pinnacle keys, vault keys)
20. **{{UNIQUES}}** — Uniques (market-driven)
21. Splinters, tablets, fragments
22. Misc map items (Djinn Barya, ultimatum, trial keys)
23. Remaining currency (hidden)
24. Leveling rules
25. Catch-all Hide

## Special Rules

| Item | Rule |
|------|------|
| Mirror / Hinekora's Lock | Hardcoded T0, font 50, yellow/purple, Sound 6 |
| Divine Orb | Hardcoded T2 |
| Silk Robe (Temporalis) | Forced multi-base |
| Djinn Barya ilvl 86+ | T1 style (in template, not generated) |
| Splinters | Always shown, stack-size colors (in template) |
| Waystones T15+ | Shown, no sound (in template) |
| Chancing bases | Heavy Belt, Tribal Mask (Normal rarity), green style (in template) |
| Quality 30 + ilvl 82+ | T2 style (in template) |
| Extra sockets + ilvl 82+ | T1 style (in template) |
| Gold | Hidden (generated as {{GOLD}}) |

## Test Coverage

`test_filter.py` simulates items and finds the first matching rule:
- **MUST_SHOW** (~100 items): Mirror, Divine, high-value currency, omens, essences, reliquary keys, jewels, uniques across all tiers, splinters at all stack sizes, boss gems, uncut gems, runes, fragments, logbooks, tablets, catalysts, waystones T15+
- **MUST_HIDE** (~17 items): Gold, Scroll of Wisdom, Armourer's Scrap, generic magic/rare/normal gear, low waystones
- Also checks: no Hide rules have PlayAlertSound

The test simulates the PoE2 filter matching engine including Continue rules (decorators that don't finalize).

## Dependencies

- `aiohttp` (for poe2_prices.py async fetching)
- Standard library only for everything else

## League

Current league: **Fate of the Vaal** (hardcoded in `poe2_unique_prices.py` as URL-encoded `Fate%20of%20the%20Vaal`)
