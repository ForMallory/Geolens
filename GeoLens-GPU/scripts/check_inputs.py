"""Validate all distinct licensed question/ref images, dimensions and hashes."""
from pathlib import Path
from PIL import Image
import json,hashlib,os,collections
P=Path(__file__).resolve().parents[1];p=P/'data'
def rows(name):return [json.loads(x) for x in (p/name).read_text().splitlines()]
manifest=os.environ.get('GEOLENS_MANIFEST','pilot25.jsonl')
questions=rows(manifest);refs=rows(os.environ.get('GEOLENS_REFERENCE_MANIFEST','reference_manifest.jsonl'))
all_questions=rows('manifest.jsonl')
assert len(all_questions)==200 and len(refs)==242
assert len(questions)==(25 if manifest=='pilot25.jsonl' else 200)
all_index={r['group_id']:r for r in all_questions}
assert all(all_index.get(r['group_id'])==r for r in questions)
assert len({r['group_id'] for r in questions})==len(questions)
ids=set();digests=set()
for r,role in [(r,'question_candidate') for r in all_questions]+[(r,'reference_candidate') for r in refs]:
 assert r['role']==role
 assert r['group_id'] not in ids
 ids.add(r['group_id']);path=(p/r['image_path']).resolve()
 assert path.is_relative_to(p.resolve()) and path.is_file()
 digest=hashlib.sha256(path.read_bytes()).hexdigest()
 assert digest==r['sha256'] and digest not in digests,(r['group_id'],'sha256')
 digests.add(digest)
 assert all(r.get(k) for k in ('author','source_page','license_url','license')),r['group_id']
 if r['role']=='question_candidate':
  assert -90<=r['latitude']<=90 and -180<=r['longitude']<=180
 with Image.open(path) as im:
  assert im.size==(r['width'],r['height']) and not im.getexif(),r['group_id']
  im.verify()
print(f'Input check passed: {len(questions)} questions / {len(all_questions)} full questions / {len(refs)} independent refs',dict(collections.Counter(r['category'] for r in questions)))
