"""
Generate an HTML visual preview of the filter — renders item labels as they appear in-game.

Usage: python3 filter_preview.py [filter_file]
Default: uses the most recent claude_YYYY-MM-DD.filter file.
Opens the preview in the default browser.
"""

import re
import sys
import glob
import os
import webbrowser
from test_filter import parse_filter, get_filter_conditions, STYLE_KEYS


def parse_rgba(value):
    """Parse 'R G B' or 'R G B A' into css rgba()."""
    parts = value.strip().split()
    r, g, b = int(parts[0]), int(parts[1]), int(parts[2])
    a = int(parts[3]) / 255 if len(parts) >= 4 else 1.0
    return f"rgba({r},{g},{b},{a})"


def extract_style(rule):
    """Extract visual style from a rule's conditions."""
    style = {}
    for cond in rule['conditions']:
        if cond.startswith('SetTextColor '):
            style['color'] = parse_rgba(cond[len('SetTextColor '):])
        elif cond.startswith('SetBackgroundColor '):
            style['bg'] = parse_rgba(cond[len('SetBackgroundColor '):])
        elif cond.startswith('SetBorderColor '):
            style['border'] = parse_rgba(cond[len('SetBorderColor '):])
        elif cond.startswith('SetFontSize '):
            style['font_size'] = int(cond[len('SetFontSize '):])
        elif cond.startswith('PlayAlertSound '):
            parts = cond.split()
            style['sound'] = f"Sound {parts[1]}"
        elif cond.startswith('PlayEffect '):
            style['beam'] = cond[len('PlayEffect '):]
        elif cond.startswith('MinimapIcon '):
            style['icon'] = cond[len('MinimapIcon '):]
    return style


def extract_item_info(rule):
    """Extract what items this rule matches."""
    info = {}
    for cond in rule['conditions']:
        if cond.startswith(STYLE_KEYS):
            continue
        parts = cond.split(None, 1)
        if len(parts) < 2:
            continue
        key, rest = parts
        if rest.startswith('=='):
            rest = rest[2:].strip()
        if key == 'BaseType':
            info['bases'] = re.findall(r'"([^"]*)"', rest)
        elif key == 'Class':
            info['classes'] = re.findall(r'"([^"]*)"', rest)
        elif key == 'Rarity':
            info['rarity'] = rest
        elif key == 'StackSize':
            info['stack'] = cond
        elif key == 'GemLevel':
            info['gem_level'] = cond
        elif key == 'WaystoneTier':
            info['waystone'] = cond
        elif key == 'ItemLevel':
            info['ilvl'] = cond
        elif key == 'Quality':
            info['quality'] = cond
        elif key == 'Sockets':
            info['sockets'] = cond
    return info


def describe_rule(rule):
    """Generate a human-readable description of what a rule does."""
    comment = rule['comment']
    info = extract_item_info(rule)
    conds = get_filter_conditions(rule)

    # Check specific patterns
    cond_text = ' '.join(c for c in conds if not c.startswith(STYLE_KEYS))

    # Our generated rules have clean comments
    if comment.startswith(('Mirror', 'Divine', 'Currency T', 'Runes/Cores T',
                           'Boss gems T', 'Uncut ', 'Unique jewel', 'Unique single',
                           'Unique multi', 'Hide remaining', 'Currency hidden',
                           'Gold hidden')):
        return comment

    # Exotic/rare base types
    if 'superexoticbases' in comment.lower():
        bases = info.get('bases', [])
        return f'Super rare bases ({", ".join(bases[:4])}...) — extremely rare drops'
    if 'kalandrabases' in comment.lower():
        return 'Kalandra bases (Dusk/Gloam/Penumbra/Tenebrous rings & amulets)'
    if 'commonexoticbases' in comment.lower():
        return 'Exotic bases (ilvl 82+)'
    if 'exoticbases' in comment.lower():
        bases = info.get('bases', [])
        if bases:
            return f'Exotic bases: {", ".join(bases[:4])}'
        return 'Exotic bases'

    # T5 magic rings/amulets
    if 't5_magic' in comment.lower():
        classes = ', '.join(info.get('classes', [])[:3])
        return f'High mod-tier magic items ({classes}) — worth identifying'

    # AlwaysShow
    if 'AlwaysShow True' in cond_text or 'alwaysshow' in comment.lower():
        return 'Game-flagged "always show" items — styled instead of default look'

    # UnidentifiedItemTier
    uit_match = re.search(r'UnidentifiedItemTier >= (\d+)', cond_text)
    if uit_match:
        classes = ', '.join(info.get('classes', [])[:3])
        return f'Unidentified tier {uit_match.group(1)}+ items ({classes}) — likely good mods'

    # Fishing rod
    if 'fishingrod' in comment.lower() or 'Fishing' in cond_text:
        return 'Fishing Rods (easter egg — extremely rare)'

    # Twice corrupted
    if 'TwiceCorrupted True' in cond_text:
        rarity = info.get('rarity', '')
        return f'Double-corrupted items ({rarity}) — two corruption implicits'

    # Quality
    quality_match = re.search(r'Quality >= (\d+)', cond_text)
    socket_match = re.search(r'Sockets >= (\d+)', cond_text)
    ilvl_match = re.search(r'ItemLevel >= (\d+)', cond_text)
    corrupted = 'Corrupted False' in cond_text
    rarity = info.get('rarity', '')

    if 'chancing' in comment.lower():
        qual = quality_match.group(1) if quality_match else None
        sock = socket_match.group(1) if socket_match else None
        if qual:
            return f'Chancing bases — Normal + Quality {qual}+ (use Orb of Chance for valuable unique)'
        elif sock:
            classes = ', '.join(info.get('classes', [])[:3])
            return f'Chancing bases — Normal + {sock}+ sockets ({classes})'
        return 'Chancing bases — Normal items on valuable unique bases'

    if quality_match and socket_match:
        return f'Quality {quality_match.group(1)}+ AND {socket_match.group(1)}+ sockets — top crafting bases'
    elif quality_match:
        qual = quality_match.group(1)
        if int(qual) >= 30:
            desc = f'Perfect quality ({qual}+) — top-tier crafting bases'
        else:
            desc = f'High quality ({qual}+) items'
        if ilvl_match:
            desc += f', ilvl {ilvl_match.group(1)}+'
        return desc
    elif socket_match:
        sock = socket_match.group(1)
        classes = ', '.join(info.get('classes', [])[:3])
        desc = f'Extra sockets ({sock}+)'
        if ilvl_match:
            desc += f', ilvl {ilvl_match.group(1)}+'
        if classes:
            desc += f' — {classes}'
        return desc

    # Waystones
    ws_match = re.search(r'WaystoneTier\s*(?:>=?)\s*(\d+)', cond_text)
    if ws_match or 'Waystones' in cond_text:
        if 'enchant' in comment.lower() or 'AnyEnchantment' in cond_text:
            return f'Enchanted waystones (tier {ws_match.group(1) if ws_match else "?"}+)'
        if 'corrupt' in comment.lower() or 'Corrupted True' in cond_text:
            return f'Corrupted waystones (tier {ws_match.group(1) if ws_match else "?"}+)'
        if ws_match:
            return f'Waystones tier {ws_match.group(1)}+'
        return 'Waystones'

    # Splinters
    if 'splinter' in comment.lower():
        stack_match = re.search(r'StackSize >= (\d+)', cond_text)
        if stack_match:
            return f'Splinters — stack size {stack_match.group(1)}+'
        return 'Splinters'

    # Logbooks
    if 'logbook' in comment.lower():
        if ilvl_match:
            return f'Expedition Logbooks (ilvl {ilvl_match.group(1)}+)'
        return 'Expedition Logbooks'

    # Tablets
    if 'tablet' in comment.lower():
        if 'Rare' in rarity:
            return 'Rare Precursor Tablets'
        return 'Precursor Tablets'

    # Relics
    if 'relic' in comment.lower():
        return 'Relics (Trial of the Sekhema)'

    # Jewels
    if 'jewel' in comment.lower():
        if 'timelost' in comment.lower():
            return 'Time-Lost Jewels'
        if '5mod' in comment.lower() or 'HasExplicitMod' in cond_text:
            return '5-mod corrupted jewels'
        if 'corruptedmod' in comment.lower():
            return 'Enchanted corrupted jewels'
        return 'Jewels'

    # Flasks
    if 'flask' in comment.lower():
        return 'Endgame flasks'

    # Charms
    if 'charm' in comment.lower():
        if quality_match:
            return f'Charms — Quality {quality_match.group(1)}+'
        return 'Charms'

    # Identified mods
    if 'identifiedmod' in comment.lower() or 'exoticmods' in comment.lower():
        classes = ', '.join(info.get('classes', [])[:3])
        # Extract mod names from HasExplicitMod
        mods = []
        for c in conds:
            if c.startswith('HasExplicitMod'):
                mods = re.findall(r'"([^"]*)"', c)
                break
        mod_str = ', '.join(mods[:5]) if mods else '?'
        if len(mods) > 5:
            mod_str += f' +{len(mods)-5} more'
        return f'Recombinator targets ({classes}) — items with T1 mods: {mod_str}'

    # Ultimatum
    if 'ultimatum' in comment.lower():
        return 'Inscribed Ultimatum'

    # Salvageable
    if 'salvag' in comment.lower():
        return 'Salvageable items (quality/sockets)'

    # Decorators
    if 'decorator' in comment.lower():
        if 'remover' in comment.lower():
            return f'{rarity} gear — hide decorator'
        return f'{rarity} gear — crafting highlight'

    # Leveling
    if 'leveling' in comment.lower():
        return 'Leveling items'

    # Fragments
    if 'fragment' in comment.lower() or 'fragments' in comment.lower():
        bases = info.get('bases', [])
        if bases:
            return f'Fragments: {", ".join(bases[:4])}'
        return 'Map fragments'

    # Keys
    if 'key' in comment.lower() or 'vault' in comment.lower():
        return 'Vault / Reliquary keys'

    # Fallback — clean up the NeverSink comment
    cleaned = comment.split('!')[0].strip()
    cleaned = re.sub(r'\$type->\S+\s*', '', cleaned)
    cleaned = re.sub(r'\$tier->\S+\s*', '', cleaned)
    cleaned = re.sub(r'%\S+\s*', '', cleaned)
    cleaned = cleaned.strip(' -')
    return cleaned if cleaned else comment[:60]


def _style_key(rule):
    """Return a hashable key representing a rule's visual style."""
    style = extract_style(rule)
    return (style.get('color'), style.get('bg'), style.get('border'),
            style.get('font_size'), style.get('sound'), style.get('beam'))


def _group_similar_rules(rules):
    """Group consecutive rules with the same visual style."""
    if not rules:
        return []
    groups = []
    current_group = [rules[0]]
    current_key = _style_key(rules[0][1])
    for idx_rule in rules[1:]:
        key = _style_key(idx_rule[1])
        if key == current_key:
            current_group.append(idx_rule)
        else:
            groups.append(current_group)
            current_group = [idx_rule]
            current_key = key
    groups.append(current_group)
    return groups


BEAM_COLORS = {
    'Red': '#ff0000', 'Green': '#00ff00', 'Blue': '#0000ff',
    'Yellow': '#ffff00', 'White': '#ffffff', 'Purple': '#aa00ff',
    'Orange': '#ff8800', 'Brown': '#8b4513', 'Cyan': '#00ffff',
    'Pink': '#ff69b4',
}

SOUND_ICONS = {
    'Sound 1': '🔔', 'Sound 2': '🔔', 'Sound 3': '🔔',
    'Sound 4': '🔔', 'Sound 5': '🔔', 'Sound 6': '🚨',
}


def generate_html(rules, filter_path):
    """Generate HTML preview of all Show rules."""
    # Skip Continue rules — they're visual decorators, not final Show rules
    from test_filter import rule_has_continue
    show_rules = [(i, r) for i, r in enumerate(rules)
                  if r['action'] == 'Show' and not rule_has_continue(r)]

    html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Filter Preview — {os.path.basename(filter_path)}</title>
<style>
  body {{
    background: #1a1a2e;
    color: #ccc;
    font-family: 'Segoe UI', Arial, sans-serif;
    padding: 20px;
    margin: 0;
  }}
  h1 {{
    color: #e0e0e0;
    border-bottom: 1px solid #333;
    padding-bottom: 10px;
  }}
  h2 {{
    color: #aaa;
    margin-top: 30px;
    font-size: 14px;
    font-weight: normal;
  }}
  .section {{
    margin-bottom: 30px;
    border: 1px solid #333;
    border-radius: 6px;
    padding: 15px;
    background: #16213e;
  }}
  .section-header {{
    font-size: 13px;
    color: #888;
    margin-bottom: 10px;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .rule-comment {{
    color: #666;
    font-size: 11px;
  }}
  .badges {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: flex-start;
  }}
  .meta {{
    display: flex;
    gap: 12px;
    margin-top: 8px;
    font-size: 11px;
  }}
  .meta span {{
    padding: 2px 6px;
    border-radius: 3px;
    background: #0f3460;
  }}
  .beam {{
    display: inline-block;
    width: 3px;
    height: 100%;
    min-height: 30px;
    position: absolute;
    left: -1px;
    top: 0;
    border-radius: 2px 0 0 2px;
  }}
  .label {{
    position: relative;
    display: inline-block;
    padding: 4px 12px;
    border-width: 2px;
    border-style: solid;
    text-align: center;
    white-space: nowrap;
    font-family: 'FontinSmallCaps', 'Fontin Sans', 'Segoe UI', sans-serif;
    letter-spacing: 0.5px;
  }}
  .hidden-section {{
    margin-top: 40px;
    border-color: #600;
  }}
  .hidden-section .section-header {{
    color: #c66;
  }}
  .filter-stats {{
    display: flex;
    gap: 20px;
    margin-bottom: 20px;
    flex-wrap: wrap;
  }}
  .stat {{
    background: #0f3460;
    padding: 10px 16px;
    border-radius: 6px;
    font-size: 13px;
  }}
  .stat strong {{
    color: #e0e0e0;
  }}
  .toc {{
    margin-bottom: 30px;
    columns: 3;
    font-size: 13px;
  }}
  .toc a {{
    color: #5dade2;
    text-decoration: none;
    display: block;
    padding: 2px 0;
  }}
  .toc a:hover {{
    text-decoration: underline;
  }}
</style>
</head>
<body>
<h1>Filter Preview — {os.path.basename(filter_path)}</h1>
"""

    # Stats
    total_show = len(show_rules)
    total_hide = sum(1 for _, r in enumerate(rules) if r['action'] == 'Hide')
    html += f"""<div class="filter-stats">
  <div class="stat"><strong>{total_show}</strong> Show rules</div>
  <div class="stat"><strong>{total_hide}</strong> Hide rules</div>
  <div class="stat"><strong>{len(rules)}</strong> total rules</div>
</div>
"""

    # Group rules by section (based on comments)
    current_section = None
    sections = []

    for idx, rule in show_rules:
        comment = rule['comment']
        desc = describe_rule(rule)
        # Detect section from description + comment
        if 'Mirror' in comment or 'Hinekora' in comment or 'Divine Orb' in comment:
            section = 'Currency — Special'
        elif 'Currency T' in comment or 'Currency hidden' in comment:
            section = 'Currency — Tiered'
        elif 'Unique jewel' in comment:
            section = 'Uniques — Jewels'
        elif 'Unique single' in comment:
            section = 'Uniques — Single-base'
        elif 'Unique multi' in comment:
            section = 'Uniques — Multi-base'
        elif 'Boss gem' in comment:
            section = 'Gems — Boss Drops'
        elif 'Uncut' in comment:
            section = 'Gems — Uncut'
        elif 'Runes' in comment or 'Cores' in comment:
            section = 'Runes & Soul Cores'
        elif 'splinter' in comment.lower():
            section = 'Splinters'
        elif 'waystone' in comment.lower() or 'maps' in comment.lower():
            section = 'Waystones'
        elif 'fragment' in comment.lower() or 'tablet' in comment.lower() or 'logbook' in comment.lower():
            section = 'Fragments & Tablets'
        elif 'chancing' in comment.lower():
            section = 'Crafting & Chancing — Normal bases for Orb of Chance'
        elif 'exoticbases' in comment.lower():
            section = 'Rare / Exotic Base Types'
        elif 'fishingrod' in comment.lower() or 'artifact' in comment.lower():
            section = 'Rare / Exotic Base Types'
        elif 'twicecorrupted' in comment.lower():
            section = 'Double-Corrupted Items'
        elif 'oversock' in comment.lower() or 'overqual' in comment.lower():
            section = 'Crafting — Extra Sockets / Perfect Quality'
        elif 'exceptional' in comment.lower():
            section = 'Crafting — Extra Sockets / Perfect Quality'
        elif 'exotic' in comment.lower():
            section = 'Other'
        elif 'identifiedmod' in comment.lower() or 'exoticmods' in comment.lower():
            section = 'Recombinator Targets — Identified items with T1 mods'
        elif 'flask' in comment.lower():
            section = 'Flasks'
        elif 'relic' in comment.lower():
            section = 'Relics'
        elif 'jewels' in comment.lower() or 'jewel' in comment.lower():
            section = 'Jewels (non-unique)'
        elif 'charm' in comment.lower():
            section = 'Charms'
        elif 'decorator' in comment.lower() or 'craft' in comment.lower():
            section = 'Crafting Decorators'
        elif 'salvag' in comment.lower():
            section = 'Salvageable'
        elif 'leveling' in comment.lower():
            section = 'Leveling'
        elif 'ultimatum' in comment.lower() or 'miscmap' in comment.lower():
            section = 'Misc Map Items'
        else:
            section = 'Other'

        if section != current_section:
            current_section = section
            sections.append({'name': section, 'rules': []})
        sections[-1]['rules'].append((idx, rule))

    # Render sections
    for sec in sections:
        sec_id = sec['name'].replace(' ', '-').replace('—', '').lower()
        html += f'<div class="section" id="{sec_id}">\n'
        html += f'<div class="section-header"><strong>{sec["name"]}</strong> '
        html += f'<span>{len(sec["rules"])} rules</span></div>\n'

        # Group consecutive rules with same style
        grouped = _group_similar_rules(sec['rules'])

        for group in grouped:
            first_idx, first_rule = group[0]
            style = extract_style(first_rule)

            text_color = style.get('color', 'rgba(200,200,200,1)')
            bg_color = style.get('bg', 'rgba(0,0,0,0.8)')
            border_color = style.get('border', 'rgba(100,100,100,1)')
            font_size = style.get('font_size', 32)
            css_font = max(11, min(24, int(font_size * 0.45)))

            html += f'<div style="margin-bottom: 14px;">\n'

            # Description — merge descriptions if grouped
            if len(group) == 1:
                desc = describe_rule(first_rule)
                html += f'<div class="rule-comment">Rule #{first_idx} (line {first_rule["line"]}): <strong style="color:#bbb">{desc}</strong></div>\n'
            else:
                desc = describe_rule(first_rule)
                # Use the first description but note how many rules are merged
                rule_range = f'Rules #{group[0][0]}-#{group[-1][0]}'
                line_range = f'lines {group[0][1]["line"]}-{group[-1][1]["line"]}'
                html += f'<div class="rule-comment">{rule_range} ({line_range}): <strong style="color:#bbb">{desc}</strong> <span style="color:#666">({len(group)} rules merged)</span></div>\n'

            html += f'<div class="badges">\n'

            # Collect all bases and info from all rules in group
            all_bases = []
            all_classes = []
            all_cond_parts = []
            merged_info = {}
            for idx, rule in group:
                info = extract_item_info(rule)
                all_bases.extend(info.get('bases', []))
                for cls in info.get('classes', []):
                    if cls not in all_classes:
                        all_classes.append(cls)
                if not merged_info:
                    merged_info = info

            if not all_bases:
                cond_parts = []
                for c in get_filter_conditions(first_rule):
                    key = c.split(None, 1)[0] if c.split() else ''
                    if key in ('UnidentifiedItemTier', 'AlwaysShow'):
                        cond_parts.append(c)
                if merged_info.get('rarity'):
                    cond_parts.append(merged_info['rarity'])
                if merged_info.get('quality'):
                    cond_parts.append(merged_info['quality'])
                if merged_info.get('sockets'):
                    cond_parts.append(merged_info['sockets'])
                if merged_info.get('ilvl'):
                    cond_parts.append(merged_info['ilvl'])
                if merged_info.get('waystone'):
                    cond_parts.append(merged_info['waystone'])
                if merged_info.get('gem_level'):
                    cond_parts.append(merged_info['gem_level'])
                if merged_info.get('stack'):
                    cond_parts.append(merged_info['stack'])
                for c in get_filter_conditions(first_rule):
                    key = c.split(None, 1)[0] if c.split() else ''
                    if key in ('Corrupted', 'Mirrored', 'TwiceCorrupted', 'AnyEnchantment', 'Identified'):
                        cond_parts.append(c)
                label_text = ' | '.join(cond_parts) if cond_parts else first_rule['comment'].split('!')[0].strip()[:50]
                html += _render_label(label_text, text_color, bg_color, border_color, css_font, style)
            else:
                for base in all_bases[:30]:
                    prefix = ''
                    if merged_info.get('gem_level'):
                        prefix = merged_info['gem_level'].replace('GemLevel', 'Lvl') + ' '
                    if merged_info.get('stack'):
                        prefix = merged_info['stack'].replace('StackSize >= ', 'x') + '+ '
                    html += _render_label(f"{prefix}{base}", text_color, bg_color, border_color, css_font, style)
                if len(all_bases) > 30:
                    html += f'<span style="color:#666;font-size:11px">...and {len(all_bases)-30} more</span>'

            html += '</div>\n'

            # Meta info
            meta_parts = []
            if style.get('sound'):
                icon = SOUND_ICONS.get(style['sound'], '🔔')
                meta_parts.append(f'{icon} {style["sound"]}')
            if style.get('beam'):
                beam_name = style['beam'].split()[0]
                beam_color = BEAM_COLORS.get(beam_name, '#fff')
                meta_parts.append(f'<span style="color:{beam_color}">▮</span> {style["beam"]} beam')
            if style.get('icon'):
                meta_parts.append(f'📍 {style["icon"]}')
            if merged_info.get('rarity'):
                meta_parts.append(f'Rarity: {merged_info["rarity"]}')
            if all_classes:
                cls_str = ', '.join(all_classes[:5])
                if len(all_classes) > 5:
                    cls_str += f' +{len(all_classes)-5} more'
                meta_parts.append(f'Class: {cls_str}')

            if meta_parts:
                html += '<div class="meta">' + ''.join(f'<span>{p}</span>' for p in meta_parts) + '</div>\n'

            html += '</div>\n'

        html += '</div>\n'

    html += """
</body>
</html>"""
    return html


def _render_label(text, color, bg, border, font_size, style):
    """Render a single item label."""
    beam_html = ''
    if style.get('beam'):
        beam_name = style['beam'].split()[0]
        beam_color = BEAM_COLORS.get(beam_name, '#fff')
        beam_html = f'<div class="beam" style="background:{beam_color}"></div>'

    return (
        f'<div class="label" style="'
        f'color:{color};'
        f'background:{bg};'
        f'border-color:{border};'
        f'font-size:{font_size}px;'
        f'">{beam_html}{text}</div>\n'
    )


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

    print(f'Generating preview for: {filter_path}')
    rules = parse_filter(filter_path)
    print(f'Parsed {len(rules)} rules')

    html = generate_html(rules, filter_path)

    output = os.path.join(os.path.dirname(os.path.abspath(filter_path)), 'filter_preview.html')
    with open(output, 'w') as f:
        f.write(html)

    print(f'Preview saved: {output}')
    webbrowser.open(f'file://{output}')


if __name__ == '__main__':
    main()
