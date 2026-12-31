#!/usr/bin/env python3
"""Finalize only visually reviewed and metadata-eligible candidates.
Input private cache decisions.json records explicit visual pass statuses.
Run --target 200 after all contact sheet review. No model evaluation occurs.
"""
from pathlib import Path
from collections import Counter, defaultdict
import json, hashlib, csv, shutil, argparse, sys
from PIL import Image
from collect_candidates import ROOT,CACHE,photo_hash,ALLOWED
CATS=['urban','rural','architecture','mountain','coastal']
REGION_GROUPS={
 'Japan':'Asia','South_Korea':'Asia','China':'Asia','Taiwan':'Asia','Vietnam':'Asia','Thailand':'Asia','Malaysia':'Asia','India':'Asia','Indonesia':'Asia','Middle_East':'West Asia',
 'Europe':'Europe','Africa':'Africa','North_America':'North America','Latin_America':'Latin America','Oceania':'Oceania','Asia':'Asia','Americas':'Americas',
}
CATEGORY_CN={'urban':'城市街道','rural':'乡村与聚落道路','architecture':'建筑外观','mountain':'山地道路及聚落','coastal':'海岸道路与港口'}
def dist(a,b):return (int(a,16)^int(b,16)).bit_count()
def near(a,b):
 return (dist(a['phash63'],b['phash63'])<=4 or (dist(a['phash63'],b['phash63'])<=10 and dist(a['dhash64'],b['dhash64'])<=7))

def key(r):return hashlib.sha256(f"{r['page_id']}|GeoLens-phase2".encode()).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--target',type=int,default=200);p.add_argument('--dry-run',action='store_true'); args=p.parse_args()
 decisions=json.loads((CACHE/'decisions.json').read_text());
 records={}
 for f in (CACHE/'photos').glob('*.json'):
  r=json.loads(f.read_text()); records[str(r['page_id'])]=r
 reviewed=[{**records[k],**v} for k,v in decisions.items() if k in records]
 accepted=[r for r in reviewed if r['decision']=='accept']
 print("Reviewed",len(reviewed),"accepted visual shortlist",Counter(r['category'] for r in accepted))
 # Group accepted by category and query. Round robin across queries ensures
 # numerous perspectives; reject duplicates globally before assignment.
 pool={}
 for c in CATS:
  buckets=defaultdict(list)
  for r in accepted:
   if r['category']==c:buckets[(r['discovery_region'],r['query'])].append(r)
  for v in buckets.values():v.sort(key=key)
  pool[c]=buckets
 phase1=[]
 for p in (ROOT.parent/'demo').glob('question_*/**/*.webp'):
  with Image.open(p) as im: d,ph=photo_hash(im)
  phase1.append({'dhash64':d,'phash63':ph,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'original_sha1_base36':'','page_id':'phase1'})
 selected=[]; selected_ids=set(); hashes=set(); orig_hashes=set(); reject_counts=Counter(); counters=Counter(); query_count=Counter();region_count=Counter(); coords=Counter()
 def good(r):
  if '…' in r['author'] or '...' in r['author']:reject_counts['ambiguous_truncated_author_credit']+=1;return False
  if r['sha256'] in hashes or r['original_sha1_base36'] and r['original_sha1_base36'] in orig_hashes:reject_counts['exact_duplicate']+=1;return False
  if any(near(r,o) or r['sha256']==o['sha256'] for o in phase1):reject_counts['phase1_duplicate_or_near_duplicate']+=1;return False
  if any(near(r,o) for o in selected):reject_counts['perceptual_near_duplicate']+=1;return False
  xy=(round(r['latitude'],4),round(r['longitude'],4))
  if coords[xy]>=2:reject_counts['coordinate_bucket_limit']+=1;return False
  return True
 def pick(category):
  buckets=pool[category]
  while any(buckets.values()):
   k=min((k for k in buckets if buckets[k]),key=lambda k:(query_count[k],region_count[k[0]],hashlib.sha256('|'.join(k).encode()).hexdigest()))
   r=buckets[k].pop(0)
   if not good(r):continue
   selected.append(r); selected_ids.add(r['page_id']); hashes.add(r['sha256']);orig_hashes.add(r['original_sha1_base36'])
   counters[category]+=1;query_count[k]+=1;region_count[k[0]]+=1;coords[(round(r['latitude'],4),round(r['longitude'],4))]+=1
   return True
  return False
 quota=args.target//len(CATS)
 # Interleave categories to mitigate duplicate bias.
 for _ in range(quota):
  for c in CATS:
   pick(c)
 while len(selected)<args.target:
  avail=[c for c in CATS if any(pool[c].values())]
  if not avail:break
  c=min(avail,key=lambda c:(counters[c],CATS.index(c)))
  pick(c)
 selected.sort(key=lambda r:(CATS.index(r['category']),r['discovery_region'],r['query'],r['page_id']))
 group_ids={r['page_id']:f"raw_{i:04d}" for i,r in enumerate(selected,1)}
 rows=[]
 for i,r in enumerate(selected,1):
  gid=group_ids[r['page_id']]
  options=[o for o in selected if o['page_id']!=r['page_id'] and o['category']==r['category']]
  # Prefer different search query and regions. Candidate relationship is
  # category-level human-screened only; no assertion of semantic similarity.
  options.sort(key=lambda o:(o['discovery_region']==r['discovery_region'],o['query']==r['query'],key(o)))
  reference=options[0] if options else None
  row={k:r[k] for k in ('page_id','file_title','source_page','original_image_url','thumb_url','original_sha1_base36','original_width','original_height','author','license','license_url','attribution_required','latitude','longitude','coordinate_source_type','coordinate_source_url','coordinate_reliability','source_description','source_date','commons_associated_coordinates','width','height','size_bytes','sha256','blake2b_256','dhash64','phash63')}
  row['commons_original_sha1']=row.pop('original_sha1_base36') # exact API value, no encoding conversion
  row.update(group_id=gid,image_path=f'images/{gid}.webp',category=r['category'],category_cn=CATEGORY_CN[r['category']],discovery_region=r['discovery_region'],discovery_query=r['query'],
   region_bucket=REGION_GROUPS.get(r['discovery_region'],r['discovery_region']), visual_screening_status='reviewed_contact_sheet_accepted', visual_screening_note='Reviewed actual candidate thumbnail for useful outdoor built/environment scene; no prominent identifying person/plate or obvious address identified at review scale; text/rights/field-coordinate precision require downstream reviewer.',
   provenance='real_photo_raw', data_mode='raw_collection_no_cv', user_model_status='not_run', dem_status='not_generated', annotation_status='not_generated', import_status='not_a_complete_question_package',
   image_processing='Downloaded Wikimedia-provided 960px thumbnail, EXIF orientation applied, RGB; proportional constrain to 1000×900, WebP q80 method4; no EXIF/XMP/IPTC; derived image retains original photo license (SA where required).',
   reference_candidate_id=group_ids[reference['page_id']] if reference else None,
   reference_relationship='Same manually assigned broad scene category; deliberately prefer different region bucket, not actual deep-feature/geometric matching; not a location or country inference.' if reference else None)
  # Order primary fields first for CSV inspection.
  first=['group_id','image_path','category','category_cn','region_bucket','discovery_region','discovery_query','latitude','longitude','coordinate_source_type','coordinate_reliability','page_id','file_title','author','license','license_url','source_page','original_image_url','thumb_url']
  row={**{k:row[k] for k in first},**row}
  rows.append(row)
 summary={
   'selected_groups':len(rows),'category_counts':dict(Counter(r['category'] for r in rows)),'region_bucket_counts':dict(Counter(r['region_bucket'] for r in rows)),
   'discovery_region_counts':dict(Counter(r['discovery_region'] for r in rows)),'distinct_discovery_queries':len(set(r['discovery_query'] for r in rows)),
   'license_counts':dict(Counter(r['license'] for r in rows)),'image_bytes':sum(r['size_bytes'] for r in rows),'reviewed_actual_thumbnails':len(reviewed),
   'accepted_before_final_selection':len(accepted),'final_selection_filter_rejections':dict(reject_counts),'shots_with_reference_candidate':sum(bool(r['reference_candidate_id']) for r in rows),
   'nonself_different_discovery_region_refs':sum(bool(r['reference_candidate_id']) and next(x['discovery_region'] for x in rows if x['group_id']==r['reference_candidate_id'])!=r['discovery_region'] for r in rows),
   'reference_status':'category-only candidate; no visual-model similarity calculated','source':'Wikimedia Commons file-page metadata, no geodetic field verification','data_status':'raw image collection, not gameplay imports'}
 print(json.dumps(summary,ensure_ascii=False,indent=2))
 if args.dry_run:return
 if len(rows)<50: raise SystemExit("Fewer than 50 approved assets; no collection finalized.")
 images=ROOT/'images';images.mkdir(exist_ok=True)
 # Only remove previous artifacts under this exact intended collection path;
 # never touch source photos or unrelated files.
 expected={Path(r['image_path']).name for r in rows}
 for f in images.glob('raw_*.webp'):
  if f.name not in expected:f.unlink()
 for r in rows:
  src=CACHE/'photos'/f"{r['page_id']}.webp"
  shutil.copyfile(src,ROOT/r['image_path'])
 (ROOT/'manifest.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
 with (ROOT/'manifest.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader()
  for r in rows:w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in r.items()})
 (ROOT/'summary.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
 # Review log records all inspected candidates, even not finally selected, no
 # image bytes of rejected candidates; summary is auditable from public IDs.
 with (ROOT/'visual_review.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=['page_id','source_page','review_status','category','screen_batch','screen_index','final_group_id','review_note']);w.writeheader()
  for r in reviewed:w.writerow({'page_id':r['page_id'],'source_page':r['source_page'],'review_status':r['decision'],'category':r['category'],'screen_batch':r['screen_batch'],'screen_index':r['screen_index'],'final_group_id':group_ids.get(r['page_id'],''),'review_note':r['review_note']})
 attr=['# 素材归属与许可证（包含地点来源，离线阅读）','','每张照片的许可以其原始 Commons 文件页为准。图片仅经 EXIF 方向应用、等比例缩放、WebP 编码及元数据清理。CC BY-SA 修改版仍按相同许可证分发；代码许可不适用于这些照片。所有源链接保持可核验。','','| 素材 ID | 作者 | 原图文件页 | 许可证 |','|---|---|---|---|']
 def esc(s):return str(s).replace('|','\\|').replace('[','\\[').replace(']','\\]')
 for r in rows:
  url=r['source_page'].replace(' ','%20').replace('(','%28').replace(')','%29')
  attr.append(f"| {r['group_id']} | {esc(r['author'])} | [{esc(r['file_title'])}]({url}) | [{r['license']}]({r['license_url']}) |")
 (ROOT/'ATTRIBUTIONS.md').write_text('\n'.join(attr)+'\n',encoding='utf-8')
 print('Finalized',len(rows))
if __name__=='__main__':main()
