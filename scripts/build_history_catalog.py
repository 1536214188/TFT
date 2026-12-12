"""Build a private S19 history lookup and local icon set from Data Dragon."""
import argparse
import html
import json
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

VERSION = '16.24.1'
BASE = f'https://ddragon.leagueoflegends.com/cdn/{VERSION}'


def fetch_json(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'TFTDesk local asset builder'})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read())


def clean(value):
    value = html.unescape(re.sub(r'<[^>]*>', '', str(value or '')))
    value = re.sub(r'%i:scale([A-Za-z]+)%', lambda m: {
        'AP': '法术强度', 'AD': '攻击力', 'AS': '攻击速度', 'Health': '生命值',
        'Mana': '法力值', 'Armor': '护甲', 'MR': '魔法抗性'
    }.get(m.group(1), m.group(1)), value)
    return re.sub(r'\s+', ' ', value).strip()


def opgg_records(path):
    if not path:
        return {}
    text = Path(path).read_text(encoding='utf-8')
    decoder, records = json.JSONDecoder(), {}
    for match in re.finditer(r'\{(?="(?:key|apiName)":)', text):
        try:
            value, _ = decoder.raw_decode(text, match.start())
        except (ValueError, RecursionError):
            continue
        if isinstance(value, dict) and isinstance(value.get('key'), str) and value['key'].startswith('DA_'):
            records.setdefault(value['key'], value)
    return records


def save_icon(url, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    signature = b'\x89PNG\r\n\x1a\n'
    if target.is_file():
        with target.open('rb') as file:
            if file.read(8) == signature:
                return True
    request = urllib.request.Request(url, headers={'User-Agent': 'TFTDesk local asset builder'})
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            content = response.read()
        if not content.startswith(signature):
            return False
        target.write_bytes(content)
        return True
    except (OSError, ValueError):
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--assets', type=Path, default=Path('assets'))
    parser.add_argument('--opgg-rsc', type=Path)
    parser.add_argument('--data-dir', type=Path, help='optional local directory with the three Data Dragon JSON files')
    args = parser.parse_args()

    datasets = {}
    for kind in ('tft-champion', 'tft-item', 'tft-trait'):
        data = (json.loads((args.data_dir/f'{kind}.json').read_text(encoding='utf-8')) if args.data_dir
                else fetch_json(f'{BASE}/data/zh_CN/{kind}.json'))
        if data.get('version') != VERSION:
            raise SystemExit(f'Unexpected Data Dragon version for {kind}: {data.get("version")}')
        datasets[kind] = data.get('data', {})

    opgg = opgg_records(args.opgg_rsc)
    champion_meta = {key: value for key, value in opgg.items()
                     if isinstance(value.get('ability'), dict) and 'cost' in value and isinstance(value.get('traits'), list)}
    trait_meta = {key: value for key, value in opgg.items()
                  if isinstance(value.get('levels'), list) and isinstance(value.get('champions'), list)}
    reverse_traits = {}
    for key, trait in trait_meta.items():
        for champion in trait['champions']:
            if isinstance(champion, dict) and champion.get('key'):
                reverse_traits.setdefault(champion['key'], []).append(key)

    catalog = {'version': VERSION, 'set': 19, 'units': {}, 'items': {}, 'traits': {}}
    items = {key: value for key, value in opgg.items() if 'components' in value}
    jobs = []
    for kind, group in [('units', 'tft-champion'), ('items', 'tft-item'), ('traits', 'tft-trait')]:
        for key, row in datasets[group].items():
            image = row.get('image', {}).get('full')
            if re.fullmatch(r'[A-Za-z0-9_-]+', key) and isinstance(image, str) and image:
                jobs.append((f'{kind}/{key}.png', f'{BASE}/img/{group}/{urllib.parse.quote(image, safe="")}'))

    def download(job):
        path, url = job
        return path if save_icon(url, args.assets/'history-icons'/path) else ''

    with ThreadPoolExecutor(max_workers=12) as pool:
        ready = set(pool.map(download, jobs)) - {''}

    for key, row in datasets['tft-champion'].items():
        icon_path = f'units/{key}.png'
        source = champion_meta.get(key, {})
        ability = source.get('ability') if isinstance(source.get('ability'), dict) else {}
        catalog['units'][key] = {
            'name': row.get('name') or source.get('name') or key,
            'cost': int(row.get('cost') or source.get('cost') or 0),
            'icon': icon_path if icon_path in ready else '',
            'ability': {'name': clean(ability.get('name')), 'description': clean(ability.get('description'))},
            'traits': [catalog_key for catalog_key in reverse_traits.get(key, [])]
        }

    for key, row in datasets['tft-item'].items():
        icon_path = f'items/{key}.png'
        catalog['items'][key] = {'name': row.get('name') or key,
                                 'icon': icon_path if icon_path in ready else '',
                                 'description': clean(items.get(key, {}).get('description'))}

    for key, row in datasets['tft-trait'].items():
        icon_path = f'traits/{key}.png'
        source = trait_meta.get(key, {})
        levels = [{'count': int(level.get('count') or 0), 'description': clean(level.get('description'))}
                  for level in source.get('levels', []) if isinstance(level, dict)]
        champions = []
        for champion in source.get('champions', []):
            if not isinstance(champion, dict):
                continue
            unit = catalog['units'].get(champion.get('key'), {})
            champions.append({'key': champion.get('key', ''), 'name': unit.get('name') or champion.get('name') or '',
                              'cost': int(unit.get('cost') or champion.get('cost') or 0), 'icon': unit.get('icon', '')})
        catalog['traits'][key] = {
            'name': row.get('name') or source.get('name') or key,
            'icon': icon_path if icon_path in ready else '',
            'description': clean(source.get('description')),
            'levels': levels, 'champions': champions
        }
        for champion in champions:
            unit = catalog['units'].get(champion['key'])
            if unit and key not in unit['traits']:
                unit['traits'].append(key)

    out = args.assets/'history.zh.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(catalog, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(json.dumps({'version': VERSION, 'units': len(catalog['units']), 'items': len(catalog['items']),
                      'traits': len(catalog['traits']), 'unitsWithAbility': sum(bool(x['ability']['description']) for x in catalog['units'].values()),
                      'traitsWithDescription': sum(bool(x['description']) for x in catalog['traits'].values()),
                      'traitsWithRoster': sum(bool(x['champions']) for x in catalog['traits'].values()),
                      'icons': len(ready), 'missingIcons': sorted(path for path, _ in jobs if path not in ready),
                      'output': str(out)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
