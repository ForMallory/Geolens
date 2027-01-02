"""Validate and atomically install a complete V3 display bundle."""
import argparse,hashlib,json,re,shutil,sqlite3,stat,tempfile,zipfile,os
from pathlib import Path
from PIL import Image
from collections import Counter
from functools import lru_cache
from dataset_lib import import_dataset,validate_manifest,require
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def reference_manifest_sha(p):
 # Git on Windows may check out tracked JSONL with CRLF. Normalize only
 # line endings of this UTF-8 text manifest; binary hashes remain byte-exact.
 return hashlib.sha256(p.read_bytes().replace(b'\r\n',b'\n')).hexdigest()
def load(p):return json.loads(p.read_text(encoding='utf-8'))
def install(source,storage,dry_run=False,expected=200,expected_refs=242):
 b=load(source/'bundle.json')
 require(b['dataset_revision']=='v3' and b['mode']=='all' and b['question_count']==expected and len(b['archives'])==expected and b['reference_count']==expected_refs,'full V3 bundle required')
 rp=source/'reference_sources/manifest.jsonl';require(reference_manifest_sha(rp)==b['reference_manifest_sha256'],'reference manifest digest mismatch')
 refs=[json.loads(x) for x in rp.read_text(encoding='utf-8').splitlines()]
 require(len(refs)==expected_refs and len({x['group_id'] for x in refs})==expected_refs and len({x['sha256'] for x in refs})==expected_refs,'bad reference manifest')
 ref_by={r['group_id']:r for r in refs}
 for r in refs:
  require(re.fullmatch(r'(?:ref|tref)_[A-Za-z0-9_-]+',r['group_id']) and r.get('role')=='reference_candidate' and sha(source/'reference_sources/images'/f"{r['group_id']}.webp")==r['sha256'],'reference source hash mismatch')
  with Image.open(source/'reference_sources/images'/f"{r['group_id']}.webp") as im:require(im.size==(r['width'],r['height']) and not im.getexif(),'reference dimensions or EXIF mismatch')
 require(b.get('reference_crop_encoding')=='source_pixel_derivative_v1','unsupported crop encoding')
 crops=b['reference_crops'];db=storage/'geolens.sqlite3';existing={}
 if db.is_file():
  with sqlite3.connect(db) as c:
   if c.execute("select 1 from sqlite_master where type='table' and name='dataset_questions'").fetchone():existing={x[0]:json.loads(x[1]) for x in c.execute("select question_id,manifest_json from dataset_questions")}
 require(len({a['question_id'] for a in b['archives']})==expected and len({a['source_sha256'] for a in b['archives']})==expected and not ({a['source_sha256'] for a in b['archives']}&{r['sha256'] for r in refs}),'duplicate question/reference')
 for cid,crop in crops.items():
  require(re.fullmatch(r'ref_[a-f0-9]{24}',cid) and crop['source_group_id'] in ref_by,'unknown reference crop')
  rr=ref_by[crop['source_group_id']];box=crop['bbox']
  require(isinstance(box,list) and len(box)==4 and all(type(v) is int for v in box) and 0<=box[0]<box[2]<=rr['width'] and 0<=box[1]<box[3]<=rr['height'] and (crop['width'],crop['height'])==(box[2]-box[0],box[3]-box[1]),'crop geometry mismatch')
  require(cid=='ref_'+hashlib.sha256((rr['sha256']+str(box)).encode()).hexdigest()[:24] and re.fullmatch(r'[a-f0-9]{64}',crop['pixel_sha256']),'crop identity mismatch')
 with tempfile.TemporaryDirectory(prefix='geolens-v3-') as tmp:
  incoming=Path(tmp)/"incoming";incoming.mkdir();cache=Path(tmp)/"reference-crops";cache.mkdir();n=0;totals=Counter()
  @lru_cache(maxsize=32)
  def reference_image(rid):
   r=ref_by[rid]
   with Image.open(source/'reference_sources/images'/f"{rid}.webp") as im:return im.convert("RGB")
  for index,a in enumerate(b['archives'],1):
   if not dry_run and (index==1 or index%25==0):print(f'[V3] 正在处理题包 {index}/{expected}（已存在则仅复核）',flush=True)
   qid=a['question_id'];require(re.fullmatch(r'v3_\d+',qid) and a['path']==f'questions/{qid}.zip','invalid archive path')
   f=source/a['path'];require(sha(f)==a['sha256'],'archive digest mismatch')
   # Validate disclosure/provenance even on repeated starts with existing packages.
   with zipfile.ZipFile(f) as z:
    require(all(z.getinfo(f"{qid}/{n}").file_size<=32*1024*1024 for n in ("sources.json","knowledge/clues.json")),"oversized provenance archive member")
    info=json.loads(z.read(f'{qid}/sources.json'))['text_provenance'];counts=info['counts']
    clues=json.loads(z.read(f'{qid}/knowledge/clues.json'))
    editorial=info['status']=='editorial_complete'
    require(info['status'] in ('editorial_complete','complete_drafts') and counts['selectable']==len(clues) and 0<=counts['vlm_valid']<=counts['vlm_expected']<=len(clues),'invalid text provenance')
    require((editorial and counts['vlm_valid']==0 and qid in {f'v3_{i:04d}' for i in range(255,263)}) or (not editorial and counts['vlm_valid']==counts['vlm_expected']),'inconsistent text provenance')
    require(all('draft_variants' not in c and 'raw_explanation' not in c.get('review_only',{}) and c.get('text_source') in {'vlm_visual_draft','curated_evidence','deterministic_evidence_template'} for c in clues),'raw model drafts in public package')
    if editorial:require(all(c['text_source']!='vlm_visual_draft' and not c.get('unique_marker_verified') for c in clues),'editorial claims GPU generation or reward')
    totals.update(vlm_valid=counts['vlm_valid'],vlm_expected=counts['vlm_expected'],editorial_questions=int(editorial),gpu_questions=int(not editorial),curated_display_overrides=info.get('curated_display_overrides',0))
   if qid in existing:
    require(existing[qid].get('dataset_revision')=='v3' and existing[qid].get('v3_source_sha256')==a['source_sha256'],'existing V3 question conflict')
    continue
   with zipfile.ZipFile(f) as z:
    seen=set();total=0
    for info in z.infolist():
     path=Path(info.filename);total+=info.file_size
     require(path.parts and path.parts[0]==qid and all(re.fullmatch(r'[A-Za-z0-9_.-]+',s) and s not in ('..','.') for s in path.parts) and not path.is_absolute() and info.filename not in seen and not stat.S_ISLNK(info.external_attr>>16) and info.file_size<=32*1024*1024,'unsafe archive member')
     seen.add(info.filename)
    require(len(seen)<=1600 and total<=150*1024*1024,'archive limits exceeded');z.extractall(incoming)
   p=incoming/qid
   for m in load(p/'matching/matches.json'):
    cid=m['reference_image_id'];rp=m['reference_image']['path']
    require(cid in crops and rp==f'matching/references/{cid}.webp','unexpected reference crop')
    dest=p/rp;dest.parent.mkdir(parents=True,exist_ok=True)
    crop=crops[cid];r=ref_by[crop['source_group_id']]
    cached=cache/f'{cid}.webp'
    if not cached.exists():
     im=reference_image(r['group_id']).crop(tuple(crop['bbox']))
     require(hashlib.sha256(im.tobytes()).hexdigest()==crop['pixel_sha256'],'reference crop pixel digest mismatch')
     im.save(cached,format='WEBP',lossless=True,method=0)
     with Image.open(cached) as im:require(hashlib.sha256(im.convert('RGB').tobytes()).hexdigest()==crop['pixel_sha256'],'lossless crop decode mismatch')
    if not dest.exists():
     try:os.link(cached,dest)
     except OSError:shutil.copyfile(cached,dest)
   manifest,digest=validate_manifest(p)
   require(manifest.get('dataset_revision')=='v3' and digest==a['source_sha256']==manifest.get('v3_source_sha256'),'question provenance mismatch');n+=1
  require(all(totals[k]==b['text_totals'].get(k,0) for k in totals),'bundle text provenance totals mismatch')
  if n:
   if not dry_run:print(f'[V3] {n} 道新题已解包，进入最终验证和数据库事务，请勿中断。',flush=True)
   import_dataset(incoming,storage,dry_run=dry_run,allow_v3_upgrade=True,trusted_private_stage=True)
  print(f'V3: {n} new of {expected} complete questions; {expected_refs} independent reference photos; dry_run={dry_run}',flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--source',type=Path,default=Path('datasets/v3'));p.add_argument('--storage',type=Path,required=True);p.add_argument('--dry-run',action='store_true');a=p.parse_args();install(a.source,a.storage,a.dry_run)
