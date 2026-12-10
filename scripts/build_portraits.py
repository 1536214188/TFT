"""Build a local portrait atlas from the public CommunityDragon TFT catalog."""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

PATCH = '16.17'
SIZE, COLS = 36, 20
root = Path(__file__).resolve().parents[1]
source = json.loads(Path(sys.argv[1]).read_bytes())
paths = {}
for table in source['setData']:
    if table['number'] not in {16, 17, 18}:
        continue
    for unit in table['champions']:
        path = unit.get('squareIcon', '').lower()
        if path.startswith('assets/') and path.endswith('.tex'):
            entry = paths.setdefault(path, set())
            entry.update(key for key in [unit.get('apiName'), unit.get('characterName')] if key)

def get(path):
    try:
        data = subprocess.check_output(['curl', '--fail', '--silent', '--max-time', '12',
                                        '--max-filesize', str(3*1024*1024),
                                        f'https://raw.communitydragon.org/{PATCH}/game/{path[:-4]}.png'], timeout=14)
        with Image.open(BytesIO(data)) as img:
            return path, ImageOps.fit(img.convert('RGB'), (SIZE, SIZE), Image.Resampling.LANCZOS)
    except (OSError, ValueError, subprocess.SubprocessError):
        return path, None

with ThreadPoolExecutor(max_workers=20) as pool:
    results = [(path, img) for path, img in pool.map(get, sorted(paths)) if img is not None]
if len(results) < 50:
    raise SystemExit(f'Too few portraits: {len(results)}')
if len(results) > COLS * 20:
    raise SystemExit('Atlas exceeds 400 slots')
atlas = Image.new('RGB', (COLS * SIZE, 20 * SIZE))
index = {}
for i, (path, img) in enumerate(results):
    atlas.paste(img, (i%COLS*SIZE, i//COLS*SIZE))
    for alias in sorted(paths[path]):
        index.setdefault(alias, i)
atlas.save(root/'web/portraits.webp', 'WEBP', quality=80)
(root/'assets/portraits.json').write_text(json.dumps(index, sort_keys=True, separators=(',',':'))+'\n', encoding='utf-8')
print(f'{len(results)}/{len(paths)} portraits, {len(index)} aliases, atlas size {atlas.size}')
