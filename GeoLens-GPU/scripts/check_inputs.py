"""Check actual bytes, manifest, and license metadata; no model or network."""
from pathlib import Path
from PIL import Image
import json,hashlib,os,collections
p=Path(__file__).resolve().parents[1]/'data'
manifest=os.environ.get('GEOLENS_MANIFEST','pilot25.jsonl')
rows=[json.loads(x) for x in (p/manifest).read_text().splitlines()]
ids=set();digests=set()
for r in rows:
 assert r['group_id'] not in ids
 ids.add(r['group_id'])
 path=(p/r['image_path']).resolve();assert path.is_relative_to(p.resolve()) and path.is_file()
 digest=hashlib.sha256(path.read_bytes()).hexdigest()
 assert digest==r['sha256'] and digest not in digests,(r['group_id'],'sha256')
 digests.add(digest)
 assert r['author'] and r['source_page'] and r['license_url'] and r['license']
 assert -90<=r['latitude']<=90 and -180<=r['longitude']<=180
 with Image.open(path) as im:
  assert im.size==(r['width'],r['height'])
  assert not im.getexif()
  im.verify()
print(f'Input check passed: {len(rows)} unique real images',dict(collections.Counter(r['category'] for r in rows)))
