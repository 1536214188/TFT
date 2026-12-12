"""Build private S18 metadata and icons from a pinned CommunityDragon snapshot."""
import argparse
import html
import json
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from build_history_catalog import save_icon

PATCH = '16.18'
BASE = f'https://raw.communitydragon.org/{PATCH}'


def variable_hash(name):
    result = 2166136261
    for byte in name.lower().encode():
        result = ((result ^ byte) * 16777619) & 0xffffffff
    return '{%08x}' % result


def describe(text, values):
    text = re.sub(r'%i:scale[A-Za-z]+%', '', text, flags=re.I)

    def value(match):
        key, multiplier = match.groups()
        amount = values.get(key, values.get(variable_hash(key)))
        if not isinstance(amount, (float, int)):
            return '（数值未收录）'
        return f'{amount * float(multiplier or 1):.5g}'

    text = re.sub(r'@([\w{}]+)(?:\*([\d.]+))?@', value, text)
    text = re.sub(r'<br\s*/?>|<li>', '\n', text, flags=re.I)
    return html.unescape(re.sub(r'<[^>]*>', '', text)).strip()


def build(data, assets):
    current = next(row for row in data['setData'] if row['number'] == 18 and row['mutator'] == 'TFTSet18')
    catalog = {'set': 18, 'version': PATCH, 'units': {}, 'traits': {}, 'items': {}}
    pending = []

    def icon(kind, key, row, field='icon'):
        path = str(row.get(field) or '').lower()
        if re.fullmatch(r'assets/[a-z0-9_./ -]+\.(tex|dds|png)', path) and '..' not in path and re.fullmatch(r'[A-Za-z0-9_-]+', key):
            relative = f'{kind}/s18-{key}.png'
            pending.append((relative, f'{BASE}/game/{urllib.parse.quote(path.rsplit(".", 1)[0])}.png'))
            return relative
        return ''

    traits = {t['name']: t['apiName'] for t in current['traits']}
    for row in current['champions']:
        key = row['apiName']
        if not key or not row.get('name'):
            continue
        ability = row.get('ability') or {}
        # CommunityDragon omits values for some calculated spells. Do not invent them.
        values = {x['name']: x['value'][1] for x in ability.get('variables', [])
                  if isinstance(x.get('value'), list) and len(x['value']) > 1
                  and len(set(v for v in x['value'][1:4] if isinstance(v, (int, float)))) == 1}
        catalog['units'][key] = {'name': row['name'], 'cost': row.get('cost'),
            'icon': icon('units', key, row, 'squareIcon') or icon('units', key, row),
            'traits': [traits[t] for t in row.get('traits', []) if t in traits],
            'ability': {'name': ability.get('name', ''), 'description': describe(ability.get('desc') or '', values)}}
    for row in current['traits']:
        key = row['apiName']
        raw = row.get('desc') or ''
        lines = re.findall(r'<row[^>]*>(.*?)</row>', raw, re.I | re.S)
        base = re.sub(r'<row[^>]*>.*?</row>', '', raw, flags=re.I | re.S)
        tiers = [x for x in row.get('effects', []) if (x.get('minUnits') or 0) > 0]
        def values(t):
            return {**(t.get('variables') or {}), 'MinUnits': t.get('minUnits'), 'MaxUnits': t.get('maxUnits')}
        # Some descriptions put all thresholds in repeated <row> elements; others use only a base description.
        levels = [{'count': t['minUnits'], 'description': describe(lines[min(i, len(lines)-1)], values(t)) if lines
                   else describe(base, values(t))} for i, t in enumerate(tiers)]
        entry = {'name': row['name'], 'icon': icon('traits', key, row),
                 'description': describe(base, values(tiers[0]) if tiers else {}), 'levels': levels, 'champions': []}
        for ck, unit in catalog['units'].items():
            if key in unit['traits']:
                entry['champions'].append({'key': ck, **{k: unit[k] for k in ('name', 'cost', 'icon')}})
        catalog['traits'][key] = entry
    item_keys = set(current['items'])
    for row in data['items']:
        key = row['apiName']
        if key not in item_keys or row.get('isAugment') or not row.get('name'):
            continue
        catalog['items'][key] = {'name': row['name'], 'icon': icon('items', key, row),
                                 'description': describe(row.get('desc') or '', row.get('effects') or {})}
    def download(task):
        path, url = task
        return path if save_icon(url, assets/'history-icons'/path) else ''
    with ThreadPoolExecutor(max_workers=16) as pool:
        available = set(pool.map(download, pending)) - {''}
    for table in ('units', 'items', 'traits'):
        for row in catalog[table].values():
            for entry in [row, *row.get('champions', [])]:
                if entry.get('icon') not in available:
                    entry['icon'] = ''
    (assets/'history-s18.zh.json').write_text(json.dumps(catalog, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print({k: (len(catalog[k]), sum(bool(x['icon']) for x in catalog[k].values())) for k in ('units','items','traits')}, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets', type=Path, default=Path('assets'))
    parser.add_argument('--data', type=Path, help='cached CommunityDragon zh_cn.json')
    args = parser.parse_args()
    args.assets.mkdir(exist_ok=True, parents=True)
    if args.data:
        build(json.loads(args.data.read_bytes()), args.assets)
    else:
        with urllib.request.urlopen(f'{BASE}/cdragon/tft/zh_cn.json', timeout=40) as response:
            build(json.load(response), args.assets)
