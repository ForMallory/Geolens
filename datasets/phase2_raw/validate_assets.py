#!/usr/bin/env python3
"""Validate a curated GeoLens phase-2 raw photo collection. Offline only."""
from __future__ import annotations
import csv,hashlib,json,math,re,sys
from pathlib import Path
from collections import Counter
from urllib.parse import urlsplit
from PIL import Image
from collect_candidates import photo_hash, ALLOWED
from finalize_collection import near
ROOT=Path(__file__).resolve().parent
def check():
 rows=[json.loads(l) for l in (ROOT/'manifest.jsonl').read_text().splitlines() if l.strip()]
 assert len(rows)>=50,'too few groups'
 assert len({r['group_id'] for r in rows})==len(rows),'duplicate group ID'
 assert len({r['page_id'] for r in rows})==len(rows),'duplicate Commons file'
 assert len({r['sha256'] for r in rows})==len(rows),'duplicate SHA256'
 assert len({r['blake2b_256'] for r in rows})==len(rows),'duplicate BLAKE2b'
 original_hashes=[r['commons_original_sha1'] for r in rows if r['commons_original_sha1']]
 assert len(set(original_hashes))==len(original_hashes),'duplicate original image hash'
 byid={r['group_id']:r for r in rows}
 category_counts=Counter(r['category'] for r in rows)
 assert set(category_counts)=={'urban','rural','architecture','mountain','coastal'},'missing scene category'
 expected=set()
 phase1=[]
 for p in (ROOT.parent/'demo').glob('question_*/**/*.webp'):
  with Image.open(p) as im: d,ph=photo_hash(im)
  phase1.append({'dhash64':d,'phash63':ph,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
 for i,r in enumerate(rows):
  gid=r['group_id'];assert re.fullmatch(r'raw_\d{4}',gid),gid
  assert r['image_path']==f'images/{gid}.webp'
  f=(ROOT/r['image_path']);assert f.is_file() and not f.is_symlink(); expected.add(f.name)
  b=f.read_bytes();assert len(b)==r['size_bytes']
  assert hashlib.sha256(b).hexdigest()==r['sha256']; assert hashlib.blake2b(b,digest_size=32).hexdigest()==r['blake2b_256']
  with Image.open(f) as im:
   assert im.format=='WEBP' and im.mode=='RGB'; assert im.size==(r['width'],r['height'])
   assert 850<=im.width<=1000 and 500<=im.height<=900
   assert not im.getexif(); assert not any(k.lower().startswith(('exif','xmp','iptc')) for k in im.info)
   assert im.info.get('icc_profile') is None
   d,ph=photo_hash(im);assert (d,ph)==(r['dhash64'],r['phash63'])
   im.load()
  assert not any(near(r,o) or o['sha256']==r['sha256'] for o in phase1),'phase1 duplicate'
  assert not any(near(r,o) for o in rows[:i]),'perceptual near duplicate'
  lat,lon=r['latitude'],r['longitude'];assert math.isfinite(lat) and math.isfinite(lon) and -90<=lat<=90 and -180<=lon<=180
  assert abs(lat)>=.001 or abs(lon)>=.001
  assert r['coordinate_source_type']=='Wikimedia Commons file-page GPSLatitude/GPSLongitude'
  assert r['coordinate_source_url']==r['source_page'] and urlsplit(r['source_page']).hostname=='commons.wikimedia.org'
  assert urlsplit(r['original_image_url']).hostname=='upload.wikimedia.org'
  assert urlsplit(r['thumb_url']).hostname in ('upload.wikimedia.org','thumb.wikimedia.org')
  assert r['license'] in ALLOWED and r['author'].strip() and '…' not in r['author'] and '...' not in r['author'], 'missing or truncated license/author'
  lu=urlsplit(r['license_url']);assert lu.scheme=='https' and lu.hostname in ('creativecommons.org','commons.wikimedia.org')
  assert r['provenance']=='real_photo_raw' and r['data_mode']=='raw_collection_no_cv'
  assert r['annotation_status']=='not_generated' and r['dem_status']=='not_generated' and r['user_model_status']=='not_run'
  assert r['visual_screening_status']=='reviewed_contact_sheet_accepted'
  rid=r['reference_candidate_id'];assert rid and rid in byid and rid!=gid and byid[rid]['category']==r['category']
 actual={p.name for p in (ROOT/'images').glob('*.webp')};assert actual==expected, 'unmanifested images'
 with (ROOT/'manifest.csv').open(encoding='utf-8-sig',newline='') as f:csvrows=list(csv.DictReader(f))
 assert [r['group_id'] for r in csvrows]==[r['group_id'] for r in rows]
 with (ROOT/'visual_review.csv').open(encoding='utf-8-sig',newline='') as f:reviews=list(csv.DictReader(f))
 for r in rows:
  found=[x for x in reviews if x['final_group_id']==r['group_id']]
  assert len(found)==1 and found[0]['review_status']=='accept' and int(found[0]['page_id'])==r['page_id']
 summary=json.loads((ROOT/'summary.json').read_text());assert summary['selected_groups']==len(rows)
 assert summary['category_counts']==dict(category_counts)
 assert summary['image_bytes']==sum(r['size_bytes'] for r in rows)
 assert summary['license_counts']==dict(Counter(r['license'] for r in rows))
 print(f"[PASS] {len(rows)} real raw groups")
 print("[PASS] Neutral paths; WebP RGB dimensions; SHA256/BLAKE2b/dHash/pHash; no EXIF/XMP/IPTC/ICC")
 print("[PASS] Exact/pHash/dHash/phase1 duplicate constraints; metadata license/author/GPS bounds; reviewed candidate linkage; category reference IDs")
 print("[PASS] JSONL, CSV, audit log, summary, filesystem consistent")
 print("Categories",dict(category_counts),"size",round(summary['image_bytes']/1e6,2),"MB","reviewed",summary['reviewed_actual_thumbnails'])
 print("Note: validation verifies stored facts/consistency, not current external license validity or survey-accuracy of camera coordinates.")
if __name__=='__main__':
 try:check()
 except Exception as e: print('[FAIL]',type(e).__name__,e,file=sys.stderr);raise SystemExit(1)
