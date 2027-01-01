"""Verify the published reference input without a GPU or network."""
import hashlib,json
from pathlib import Path
p=Path(__file__).parent
def rows(n):return [json.loads(s) for s in (p/n).read_text(encoding='utf8').splitlines() if s.strip()]
r=rows('manifest.jsonl');old=rows('legacy_reference_index.jsonl');su=json.loads((p/'summary.json').read_text())
assert len(r)==su['new_accepted'] and len(old)==su['old_indexed']
assert len({x['group_id'] for x in r+old})==len(r)+len(old)
assert len({x['sha256'] for x in r+old})==len(r)+len(old)
for x in r:
 assert x['role']=='reference_candidate' and x['usage']=='reference_only_never_a_question' and x['question_import']=='never'
 assert x['source_page'].startswith(('https://commons.wikimedia.org/wiki/','https://www.mapillary.com/app/?pKey=','https://www.inaturalist.org/photos/','https://zenodo.org/records/','https://github.com/detectRecog/ccpd/blob/')) and x['author'] and x['license']
 assert x['license_url'] or x['license']=='Public domain'
 assert x['visual_review_status']=='accepted' and x['model_status']=='not_run'
 assert x['width']>0 and x['height']>0 and max(x['width'],x['height'])<=800
 path=p/x['image_path'];assert path.is_file() and path.stat().st_size==x['size_bytes']
 assert hashlib.sha256(path.read_bytes()).hexdigest()==x['sha256']
assert len(list((p/'images').glob('*.webp')))==len(r)
print(f"VERIFIED {len(r)} new real photos; {len(old)} legacy reference records (old assets separate); {len(r)+len(old)} total references")
