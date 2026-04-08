"""
Filter validation test — ensures important items are shown (not hidden) by the generated filter.

Usage: python3 test_filter.py [filter_file]
Default: uses the most recent claude_YYYY-MM-DD.filter file.
"""

import re
import sys
import glob
import os


def parse_filter(filepath):
    """Parse a .filter file into a list of rules (Show/Hide blocks)."""
    rules = []
    current_rule = None
    line_num = 0

    with open(filepath) as f:
        for line in f:
            line_num += 1
            stripped = line.strip()

            if not stripped or stripped.startswith('#'):
                continue

            if stripped.startswith('Show') or stripped.startswith('Hide'):
                if current_rule:
                    rules.append(current_rule)
                action = 'Show' if stripped.startswith('Show') else 'Hide'
                comment = stripped.split('#', 1)[1].strip() if '#' in stripped else ''
                current_rule = {'action': action, 'comment': comment,
                                'conditions': [], 'line': line_num}
            elif current_rule is not None:
                current_rule['conditions'].append(stripped)

    if current_rule:
        rules.append(current_rule)
    return rules


def parse_string_list(value):
    """Parse quoted strings from a condition value."""
    return re.findall(r'"([^"]*)"', value)


STYLE_KEYS = ('SetFontSize', 'SetTextColor', 'SetBorderColor',
              'SetBackgroundColor', 'PlayAlertSound', 'PlayEffect',
              'MinimapIcon', 'DisableDropSound', 'CustomAlertSound',
              'CustomAlertSoundOptional')


def get_filter_conditions(rule):
    """Return only actual filter conditions (not style directives)."""
    return [c for c in rule['conditions'] if not c.startswith(STYLE_KEYS)]


def rule_has_continue(rule):
    return any(c.strip() == 'Continue' for c in rule['conditions'])


def is_bare_catchall(rule):
    """Check if rule has no filter conditions (catches everything)."""
    return len(get_filter_conditions(rule)) == 0


def item_matches_rule(item, rule):
    """Check if an item matches all conditions in a rule."""
    for cond in rule['conditions']:
        if cond.startswith(STYLE_KEYS):
            continue

        parts = cond.split(None, 1)
        if len(parts) < 2:
            if parts[0] == 'Continue':
                continue
            return False
        key, rest = parts

        if rest.startswith('=='):
            op, val = '==', rest[2:].strip()
        elif rest.startswith('>='):
            op, val = '>=', rest[2:].strip()
        elif rest.startswith('<='):
            op, val = '<=', rest[2:].strip()
        elif rest.startswith('>'):
            op, val = '>', rest[1:].strip()
        elif rest.startswith('<'):
            op, val = '<', rest[1:].strip()
        else:
            op, val = '==', rest.strip()

        if key == 'Class':
            values = parse_string_list(val) if '"' in val else val.split()
            if item.get('class') not in values:
                return False

        elif key == 'BaseType':
            values = parse_string_list(val) if '"' in val else val.split()
            if item.get('base_type') not in values:
                return False

        elif key == 'Rarity':
            rarities = val.split()
            if item.get('rarity', 'Normal') not in rarities:
                return False

        elif key == 'ItemLevel':
            if not _compare(item.get('ilvl', 83), op, int(val)):
                return False

        elif key == 'AreaLevel':
            if not _compare(item.get('area_level', 83), op, int(val)):
                return False

        elif key == 'GemLevel':
            glvl = item.get('gem_level')
            if glvl is None:
                return False
            if not _compare(glvl, op, int(val)):
                return False

        elif key == 'StackSize':
            if not _compare(item.get('stack_size', 1), op, int(val)):
                return False

        elif key == 'Quality':
            if not _compare(item.get('quality', 0), op, int(val)):
                return False

        elif key == 'Sockets':
            if not _compare(item.get('sockets', 0), op, int(val)):
                return False

        elif key == 'WaystoneTier':
            if not _compare(item.get('waystone_tier', 0), op, int(val)):
                return False

        elif key == 'Corrupted':
            if item.get('corrupted', False) != (val == 'True'):
                return False

        elif key == 'Mirrored':
            if item.get('mirrored', False) != (val == 'True'):
                return False

        elif key == 'Identified':
            if item.get('identified', False) != (val == 'True'):
                return False

        elif key == 'TwiceCorrupted':
            if not item.get('twice_corrupted', False):
                return False

        elif key == 'AnyEnchantment':
            if item.get('any_enchantment', False) != (val == 'True'):
                return False

        elif key == 'HasExplicitMod':
            if not item.get('has_explicit_mod_match', False):
                return False

        elif key == 'HasImplicitMod':
            if not item.get('has_implicit_mod_match', False):
                return False

        elif key == 'HasEnchantment':
            if not item.get('has_enchantment_match', False):
                return False

        elif key == 'FracturedItem':
            if item.get('fractured', False) != (val == 'True'):
                return False

        elif key == 'SynthesisedItem':
            if item.get('synthesised', False) != (val == 'True'):
                return False

        elif key == 'HasInfluence':
            if item.get('influence') not in val.split():
                return False

        elif key == 'Replica':
            if item.get('replica', False) != (val == 'True'):
                return False

        elif key == 'DropLevel':
            if not _compare(item.get('drop_level', 1), op, int(val)):
                return False

        elif key in ('Height', 'Width'):
            dim = item.get(key.lower(), 1)
            if not _compare(dim, op, int(val)):
                return False

        elif key in ('BaseArmour', 'BaseEvasion', 'BaseEnergyShield', 'BaseWard', 'BaseDefencePercentile'):
            if not _compare(item.get(key.lower(), 0), op, int(val)):
                return False

        elif key == 'LinkedSockets':
            if not _compare(item.get('linked_sockets', 0), op, int(val)):
                return False

        elif key == 'SocketGroup':
            if not item.get('socket_group_match', False):
                return False

        elif key == 'MapTier':
            if not _compare(item.get('map_tier', 0), op, int(val)):
                return False

        elif key == 'TransfiguredGem':
            if item.get('transfigured_gem', False) != (val == 'True'):
                return False

        elif key == 'GemQualityType':
            if item.get('gem_quality_type', 'Superior') != val.strip():
                return False

        elif key == 'Continue':
            pass

        else:
            # Unknown condition — conservatively no match
            return False

    return True


def _compare(actual, op, threshold):
    if op == '>=': return actual >= threshold
    if op == '<=': return actual <= threshold
    if op == '>':  return actual > threshold
    if op == '<':  return actual < threshold
    if op == '==': return actual == threshold
    return False


def find_matching_rule(item, rules):
    """Find the first finalizing rule that matches an item."""
    for i, rule in enumerate(rules):
        if item_matches_rule(item, rule):
            if rule_has_continue(rule):
                continue
            return i, rule
    return None, None


def make_item(base_type, item_class='Stackable Currency', rarity='Normal', **kwargs):
    item = {'base_type': base_type, 'class': item_class, 'rarity': rarity}
    item.update(kwargs)
    return item


# ============================================================================
# MUST-SHOW ITEMS
# ============================================================================

MUST_SHOW_ITEMS = [
    # Currency: T0+
    ('Mirror of Kalandra', make_item('Mirror of Kalandra')),
    ("Hinekora's Lock", make_item("Hinekora's Lock")),
    ('Divine Orb', make_item('Divine Orb')),

    # Currency: T1
    ('Fracturing Orb', make_item('Fracturing Orb')),
    ('Ancient Collarbone', make_item('Ancient Collarbone')),
    ('Ancient Jawbone', make_item('Ancient Jawbone')),
    ('Ancient Rib', make_item('Ancient Rib')),

    # Omens
    ('Omen of Dextral Erasure', make_item('Omen of Dextral Erasure', item_class='Omen')),
    ('Omen of Light', make_item('Omen of Light', item_class='Omen')),
    ('Omen of Sinistral Annulment', make_item('Omen of Sinistral Annulment', item_class='Omen')),
    ('Omen of Sinistral Erasure', make_item('Omen of Sinistral Erasure', item_class='Omen')),
    ('Omen of Whittling', make_item('Omen of Whittling', item_class='Omen')),
    ('Omen of Chance', make_item('Omen of Chance', item_class='Omen')),
    ('Omen of Dextral Annulment', make_item('Omen of Dextral Annulment', item_class='Omen')),
    ('Omen of Dextral Crystallisation', make_item('Omen of Dextral Crystallisation', item_class='Omen')),
    ('Omen of Sanctification', make_item('Omen of Sanctification', item_class='Omen')),
    ('Omen of Abyssal Echoes', make_item('Omen of Abyssal Echoes', item_class='Omen')),
    ('Omen of Corruption', make_item('Omen of Corruption', item_class='Omen')),

    # Reliquary Keys
    ('Azmeri Reliquary Key', make_item('Azmeri Reliquary Key', item_class='Vault Keys')),
    ("Trialmaster's Reliquary Key", make_item("The Trialmaster's Reliquary Key", item_class='Vault Keys')),
    ("Olroth's Reliquary Key", make_item("Olroth's Reliquary Key", item_class='Map Fragments')),
    ("Tangmazu's Reliquary Key", make_item("Tangmazu's Reliquary Key", item_class='Map Fragments')),

    # Essences
    ('Essence of Horror', make_item('Essence of Horror')),
    ('Essence of Hysteria', make_item('Essence of Hysteria')),
    ('Essence of the Abyss', make_item('Essence of the Abyss')),
    ('Essence of Delirium', make_item('Essence of Delirium')),

    # Currency T2-T4
    ('Perfect Chaos Orb', make_item('Perfect Chaos Orb')),
    ('Chaos Orb', make_item('Chaos Orb')),
    ("Gemcutter's Prism", make_item("Gemcutter's Prism")),
    ('Vaal Cultivation Orb', make_item('Vaal Cultivation Orb')),
    ('Perfect Exalted Orb', make_item('Perfect Exalted Orb')),
    ('Orb of Annulment', make_item('Orb of Annulment')),
    ('Orb of Chance', make_item('Orb of Chance')),

    # Unique Jewels
    ('Unique Diamond', make_item('Diamond', item_class='Jewels', rarity='Unique')),
    ('Unique Ruby', make_item('Ruby', item_class='Jewels', rarity='Unique')),
    ('Unique Time-Lost Diamond', make_item('Time-Lost Diamond', item_class='Jewels', rarity='Unique')),
    ('Unique Timeless Jewel', make_item('Timeless Jewel', item_class='Jewels', rarity='Unique')),

    # Unique T0 single-base
    ('Unique Golden Charm', make_item('Golden Charm', item_class='Charms', rarity='Unique')),
    ('Unique Incense Relic', make_item('Incense Relic', item_class='Relics', rarity='Unique')),

    # Unique T1 single-base
    ('Unique Ornate Gauntlets', make_item('Ornate Gauntlets', item_class='Gloves', rarity='Unique')),
    ('Unique Sacrificial Regalia', make_item('Sacrificial Regalia', item_class='Body Armours', rarity='Unique')),

    # Unique T2 single-base
    ('Unique Grand Manchettes', make_item('Grand Manchettes', item_class='Gloves', rarity='Unique')),
    ('Unique Sacred Focus', make_item('Sacred Focus', item_class='Foci', rarity='Unique')),

    # Unique multi-base
    ('Unique Heavy Belt (multi)', make_item('Heavy Belt', item_class='Belts', rarity='Unique')),
    ('Unique Gold Ring (multi)', make_item('Gold Ring', item_class='Rings', rarity='Unique')),
    ('Unique Silk Robe (Temporalis)', make_item('Silk Robe', item_class='Body Armours', rarity='Unique')),
    ('Unique Tribal Mask (multi)', make_item('Tribal Mask', item_class='Helmets', rarity='Unique')),

    # Splinters (all stack sizes must show)
    ('Breach Splinter x20', make_item('Breach Splinter', stack_size=20)),
    ('Breach Splinter x8', make_item('Breach Splinter', stack_size=8)),
    ('Breach Splinter x4', make_item('Breach Splinter', stack_size=4)),
    ('Breach Splinter x2', make_item('Breach Splinter', stack_size=2)),
    ('Breach Splinter x1', make_item('Breach Splinter', stack_size=1)),
    ('Simulacrum Splinter x1', make_item('Simulacrum Splinter', stack_size=1)),

    # Boss gems
    ("Esh's Radiance", make_item("Esh's Radiance", item_class='Skill Gems')),
    ("Uhtred's Augury", make_item("Uhtred's Augury", item_class='Skill Gems')),
    ("Uul-Netol's Embrace", make_item("Uul-Netol's Embrace", item_class='Skill Gems')),
    ("Xoph's Pyre", make_item("Xoph's Pyre", item_class='Skill Gems')),
    ("Dialla's Desire", make_item("Dialla's Desire", item_class='Support Gems')),

    # Uncut gems (high level)
    ('Uncut Spirit Gem lvl 20', make_item('Uncut Spirit Gem', item_class='Skill Gems', gem_level=20)),
    ('Uncut Skill Gem lvl 20', make_item('Uncut Skill Gem', item_class='Skill Gems', gem_level=20)),

    # Runes T2+
    ('Greater Rune of Alacrity', make_item('Greater Rune of Alacrity', item_class='Augment')),
    ('Rebirth Rune', make_item('Rebirth Rune', item_class='Augment')),
    ('Soul Core of Azcapa', make_item('Soul Core of Azcapa', item_class='Augment')),
    ('Soul Core of Jiquani', make_item('Soul Core of Jiquani', item_class='Augment')),

    # Fragments / Map-like
    ('Breachstone', make_item('Breachstone', item_class='Map Fragments')),
    ('Simulacrum', make_item('Simulacrum', item_class='Map Fragments')),
    ('Cowardly Fate', make_item('Cowardly Fate', item_class='Map Fragments')),
    ('Deadly Fate', make_item('Deadly Fate', item_class='Map Fragments')),

    # Expedition Logbooks
    ('Expedition Logbook', make_item('Expedition Logbook', item_class='Expedition Logbooks')),

    # Tablets (rare)
    ('Rare Precursor Tablet', make_item('Precursor Tablet', item_class='Tablets', rarity='Rare')),
    ('Rare Breach Precursor Tablet', make_item('Breach Precursor Tablet', item_class='Tablets', rarity='Rare')),

    # Catalysts
    ('Neural Catalyst', make_item('Neural Catalyst')),
    ('Reaver Catalyst', make_item('Reaver Catalyst')),

    # Calamity Fragments (10+ div each)
    ('Primary Calamity Fragment', make_item('Primary Calamity Fragment', item_class='Map Fragments')),
    ('Secondary Calamity Fragment', make_item('Secondary Calamity Fragment', item_class='Map Fragments')),
    ('Tertiary Calamity Fragment', make_item('Tertiary Calamity Fragment', item_class='Map Fragments')),
    ('Ancient Crisis Fragment', make_item('Ancient Crisis Fragment', item_class='Map Fragments')),

    # Reliquary Keys (all)
    ('Ritualistic Reliquary Key', make_item('Ritualistic Reliquary Key', item_class='Vault Keys')),
    ("Xesht's Reliquary Key", make_item("Xesht's Reliquary Key", item_class='Vault Keys')),
    ("Zarokh's Reliquary Key", make_item("Zarokh's Reliquary Key: Against the Darkness", item_class='Vault Keys')),

    # Concentrated Liquids (Delirium)
    ('Concentrated Liquid Isolation', make_item('Concentrated Liquid Isolation')),
    ('Concentrated Liquid Suffering', make_item('Concentrated Liquid Suffering')),

    # Incursion
    ('Vaal Cultivation Orb', make_item('Vaal Cultivation Orb')),
    ('Crystallised Corruption', make_item('Crystallised Corruption')),
    ("Guatelitzi's Thesis", make_item("Guatelitzi's Thesis")),
    ("Jiquani's Thesis", make_item("Jiquani's Thesis")),

    # Abyss items
    ("Tecrod's Gaze", make_item("Tecrod's Gaze")),
    ('Preserved Cranium', make_item('Preserved Cranium')),
    ("Amanamu's Gaze", make_item("Amanamu's Gaze")),

    # Boss gems (additional high value)
    ("Garukhan's Resolve", make_item("Garukhan's Resolve", item_class='Skill Gems')),
    ("Rakiata's Flow", make_item("Rakiata's Flow", item_class='Skill Gems')),
    ("Rigwald's Ferocity", make_item("Rigwald's Ferocity", item_class='Skill Gems')),
    ("Tul's Stillness", make_item("Tul's Stillness", item_class='Skill Gems')),
    ("Uhtred's Omen", make_item("Uhtred's Omen", item_class='Skill Gems')),
    ("Uhtred's Exodus", make_item("Uhtred's Exodus", item_class='Skill Gems')),
    ("Atalui's Bloodletting", make_item("Atalui's Bloodletting", item_class='Skill Gems')),
    ("Hayoxi's Fulmination", make_item("Hayoxi's Fulmination", item_class='Skill Gems')),
    ("Khatal's Rejuvenation", make_item("Khatal's Rejuvenation", item_class='Skill Gems')),
    ("Arbiter's Ignition", make_item("Arbiter's Ignition", item_class='Skill Gems')),

    # High-value runes
    ('Greater Rune of Tithing', make_item('Greater Rune of Tithing', item_class='Augment')),
    ('Greater Rune of Nobility', make_item('Greater Rune of Nobility', item_class='Augment')),
    ('Lesser Resolve Rune', make_item('Lesser Resolve Rune', item_class='Augment')),
    ("Greatwolf's Rune of Willpower", make_item("The Greatwolf's Rune of Willpower", item_class='Augment')),
    ('Soul Core of Zalatl', make_item('Soul Core of Zalatl', item_class='Augment')),

    # Uncut gems (other high-value levels)
    ('Uncut Spirit Gem lvl 8', make_item('Uncut Spirit Gem', item_class='Skill Gems', gem_level=8)),
    ('Uncut Spirit Gem lvl 9', make_item('Uncut Spirit Gem', item_class='Skill Gems', gem_level=9)),

    # Fates (all)
    ('Victorious Fate', make_item('Victorious Fate', item_class='Map Fragments')),

    # Waystones T15+
    ('Waystone T15', make_item('Waystone', item_class='Waystones', waystone_tier=15)),
    ('Waystone T16', make_item('Waystone', item_class='Waystones', waystone_tier=16)),
]

# ============================================================================
# MUST-HIDE ITEMS
# ============================================================================

MUST_HIDE_ITEMS = [
    ('Gold', make_item('Gold')),
    ('Scroll of Wisdom (endgame)', make_item('Scroll of Wisdom', area_level=83)),
    ("Armourer's Scrap", make_item("Armourer's Scrap")),

    # Below T5: blue (magic) and rare gear should be hidden at endgame
    ('Magic Soldier Cuirass', make_item('Soldier Cuirass', item_class='Body Armours', rarity='Magic')),
    ('Magic Drakeskin Boots', make_item('Drakeskin Boots', item_class='Boots', rarity='Magic')),
    ('Magic Cryptic Crown', make_item('Cryptic Crown', item_class='Helmets', rarity='Magic')),
    ('Magic Massive Mitts', make_item('Massive Mitts', item_class='Gloves', rarity='Magic')),
    ('Rare Soldier Cuirass', make_item('Soldier Cuirass', item_class='Body Armours', rarity='Rare')),
    ('Rare Drakeskin Boots', make_item('Drakeskin Boots', item_class='Boots', rarity='Rare')),
    ('Rare Cryptic Crown', make_item('Cryptic Crown', item_class='Helmets', rarity='Rare')),
    ('Rare Massive Mitts', make_item('Massive Mitts', item_class='Gloves', rarity='Rare')),
    ('Magic Dueling Wand', make_item('Dueling Wand', item_class='Wands', rarity='Magic')),
    ('Rare Dueling Wand', make_item('Dueling Wand', item_class='Wands', rarity='Rare')),
    ('Magic Gemini Bow', make_item('Gemini Bow', item_class='Bows', rarity='Magic')),
    ('Rare Gemini Bow', make_item('Gemini Bow', item_class='Bows', rarity='Rare')),
    ('Normal Soldier Cuirass', make_item('Soldier Cuirass', item_class='Body Armours', rarity='Normal')),
    ('Normal Ring', make_item('Ring', item_class='Rings', rarity='Normal')),

    # Low waystones should be hidden
    ('Waystone T14', make_item('Waystone', item_class='Waystones', waystone_tier=14)),
    ('Waystone T10', make_item('Waystone', item_class='Waystones', waystone_tier=10)),
    ('Waystone T5', make_item('Waystone', item_class='Waystones', waystone_tier=5)),
]


def main():
    if len(sys.argv) > 1:
        filter_path = sys.argv[1]
    else:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        filters = sorted(glob.glob(os.path.join(script_dir, 'claude_????-??-??.filter')))
        if not filters:
            filters = sorted(glob.glob(os.path.join(script_dir, 'claude_*.filter')))
        if not filters:
            print('ERROR: No claude_*.filter file found')
            sys.exit(1)
        filter_path = filters[-1]

    print(f'Testing filter: {filter_path}')
    rules = parse_filter(filter_path)
    print(f'Parsed {len(rules)} rules')

    # Warn about bare catch-all Hides
    bare_hides = [(i, r) for i, r in enumerate(rules) if r['action'] == 'Hide' and is_bare_catchall(r)]
    if bare_hides:
        print(f'\nWARNING: {len(bare_hides)} bare catch-all Hide(s) with no conditions:')
        for i, r in bare_hides:
            print(f'  Rule #{i} (line {r["line"]}): {r["comment"][:70]}')
        print('  These will hide ALL items that reach them!\n')

    fails = 0
    passes = 0

    print('=' * 70)
    print('MUST-SHOW ITEMS')
    print('=' * 70)
    for name, item in MUST_SHOW_ITEMS:
        idx, rule = find_matching_rule(item, rules)
        if rule is None:
            print(f'  FAIL  {name} — no rule matched!')
            fails += 1
        elif rule['action'] == 'Hide':
            bare = ' [BARE CATCH-ALL]' if is_bare_catchall(rule) else ''
            print(f'  FAIL  {name} — HIDDEN by rule #{idx} (line {rule["line"]}): '
                  f'{rule["comment"][:50]}{bare}')
            fails += 1
        else:
            print(f'  ok    {name} — {rule["comment"][:60]}')
            passes += 1

    print()
    print('=' * 70)
    print('MUST-HIDE ITEMS')
    print('=' * 70)
    for name, item in MUST_HIDE_ITEMS:
        idx, rule = find_matching_rule(item, rules)
        if rule is None:
            print(f'  ok    {name} — no rule matched (effectively hidden)')
            passes += 1
        elif rule['action'] == 'Show':
            print(f'  FAIL  {name} — SHOWN by rule #{idx} (line {rule["line"]}): '
                  f'{rule["comment"][:50]}')
            fails += 1
        else:
            print(f'  ok    {name} — hidden')
            passes += 1

    # Check: no Hide rules should have sound
    print()
    print('=' * 70)
    print('HIDE RULES WITH SOUND (should be none)')
    print('=' * 70)
    for i, rule in enumerate(rules):
        if rule['action'] != 'Hide':
            continue
        for c in rule['conditions']:
            if c.startswith('PlayAlertSound'):
                print(f'  FAIL  Rule #{i} (line {rule["line"]}): {rule["comment"][:50]}')
                print(f'        {c}')
                fails += 1
                break

    # Summary
    print()
    print('=' * 70)
    total = passes + fails
    if fails == 0:
        print(f'ALL {total} TESTS PASSED')
    else:
        print(f'{fails} FAILED / {total} total')
    print('=' * 70)
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
