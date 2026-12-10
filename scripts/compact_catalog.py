"""Extract Chinese labels from a downloaded CommunityDragon TFT JSON."""
import argparse
import json
from pathlib import Path


def compact(data):
    result = {'units': {}, 'traits': {}, 'items': {}}
    def add(kind, items, aliases=('apiName',)):
        for row in items:
            name = row.get('name')
            if not isinstance(name, str) or not name.strip() or name.startswith('{'):
                continue
            for alias in aliases:
                key = row.get(alias)
                if isinstance(key, str) and key:
                    result[kind].setdefault(key, name)
    for entry in data['setData']:
        add('units', entry['champions'], ('apiName','characterName'))
        add('traits', entry['traits'])
    add('items', data['items'])
    return {kind: dict(sorted(rows.items())) for kind, rows in result.items()}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path)
    p.add_argument('dest', type=Path)
    args = p.parse_args()
    data = compact(json.loads(args.source.read_text(encoding='utf-8')))
    args.dest.parent.mkdir(parents=True, exist_ok=True)
    args.dest.write_text(json.dumps(data, ensure_ascii=False, separators=(',',':'))+'\n', encoding='utf-8')
    print({key: len(value) for key,value in data.items()})
