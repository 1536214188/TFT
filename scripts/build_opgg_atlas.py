"""Build offline name/icon lookup from a saved S19 MetaTFT zh_CN catalog (Pillow + curl)."""
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

source = json.loads(Path(sys.argv[1]).read_bytes())
assert source['_metadata']['set'] == 'TFTSet19'
root = Path(__file__).resolve().parents[1]
lookup = {k: {r['apiName']: r['name'] for r in source[k] if r.get('apiName') and r.get('name')}
          for k in ('units', 'items', 'traits')}
paths = {}
for kind in ('units', 'augments'):
    for row in source[kind]:
        key = row.get('apiName')
        icon = key if kind == 'units' else row.get('icon')
        if key and row.get('icon') and icon and re.fullmatch('[A-Za-z0-9_]+', icon):
            paths.setdefault(('champions' if kind == 'units' else kind, icon.lower()), []).append(key)


def fetch(path):
    try:
        body = subprocess.check_output(['curl', '-fLs', '--max-time', '8', '--max-filesize', '1048576',
                                        'https://cdn.metatft.com/file/metatft/'+ '/'.join(path)+'.png'], timeout=10)
        with Image.open(BytesIO(body)) as im:
            return ImageOps.fit(im.convert('RGBA'), (36, 36), Image.Resampling.LANCZOS)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


atlas = Image.new('RGBA', (720, 720))
slots = {}
# Prioritize units, then allocate remaining slots to unique augment artwork.
ordered = sorted(paths, key=lambda k: (k[0] != 'champions', k[1]))[:400]
with ThreadPoolExecutor(max_workers=20) as pool:
    for i, (path, im) in enumerate(zip(ordered, pool.map(fetch, ordered))):
        if im is None:
            continue
        atlas.paste(im, (i % 20 * 36, i // 20 * 36))
        for key in paths[path]:
            slots[key] = i
assert len(slots.keys() & lookup['units'].keys()) >= 70, len(slots)
lookup['portraits'] = slots
atlas.save(root/'web/opgg-portraits.webp', lossless=False, quality=78)
(root/'assets/opgg.zh.json').write_text(json.dumps(lookup, ensure_ascii=False, separators=(',', ':'))+'\n', encoding='utf-8')
print('Units with art:', len(slots.keys() & lookup['units'].keys()), 'Augments with art:', len(slots.keys() - lookup['units'].keys()))
