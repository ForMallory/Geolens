"""Validate pilot intermediate data and render manual-review contact sheets.
A pass means package consistency only, not segmentation or geolocation accuracy."""
from __future__ import annotations
import collections,json,math,hashlib,statistics,zipfile,os
from pathlib import Path
import numpy as np
from explanation_logic import write
from PIL import Image,ImageDraw,ImageFont
P=Path(__file__).resolve().parents[1];ROOT=P/'data';OUT=P/os.environ.get('GEOLENS_OUTPUT','results')
ROWS=[json.loads(x) for x in (P/'data'/os.environ.get('GEOLENS_MANIFEST','pilot25.jsonl')).read_text().splitlines()]
QA=OUT/'qa';QA.mkdir(exist_ok=True,parents=True)
def read(p):return json.loads(p.read_text())
def image_for(q):return Image.open(ROOT/next(r['image_path'] for r in ROWS if r['group_id']==q)).convert('RGB')
def validate(r):
 q=r['group_id'];d=OUT/q;m={'group_id':q,'category':r['category'],'errors':[]}
 is_ref=r.get('role')=='reference_candidate'
 required=['sam_masks.npz','sam_instances.json','detections.json','semantic.png','semantic.json','ocr.json','features.npz','features.json','matching.json','semantic_fallback.json','semantic_fallback.png','timings.json']
 if not is_ref:required+=['terrain.json','terrain_local.npz']
 for p in required:
  if not (d/p).is_file():m['errors'].append('missing '+p)
 if m['errors']:return m
 try:
  im=image_for(q);w,h=im.size;z=np.load(d/'sam_masks.npz')
  masks=np.unpackbits(z['masks'],axis=-1,count=w).astype(bool)
  s=read(d/'sam_instances.json')['instances'];f=read(d/'features.json')['instances'];det=read(d/'detections.json')['detections'];sem=read(d/'semantic.json');ocr=read(d/'ocr.json')['items'];match=read(d/'matching.json')['matches']
  assert z['width']==w and z['height']==h and masks.shape==(len(s),h,w)
  assert len(masks)==len(f)
  sem_regions=read(d/'semantic_fallback.json')['regions']
  assert len(match)==len(s)+len(sem_regions)
  assert np.isfinite(z['scores']).all()
  assert np.array_equal(masks.sum(axis=(1,2)),np.asarray([x['area_pixels'] for x in s]))
  for x in s:
   a,b,c,e=x['bbox'];assert 0<=a<=c<=w and 0<=b<=e<=h
  semim=np.array(Image.open(d/'semantic.png'));assert semim.shape==(h,w)
  feat=np.load(d/'features.npz');assert feat['descriptors'].shape[0]==len(feat['instance_indices'])
  assert np.isfinite(feat['descriptors']).all()
  if len(feat['descriptors']):assert np.allclose(np.linalg.norm(feat['descriptors'],axis=1),1,atol=1e-4)
  if not is_ref:
   dem=read(d/'terrain.json');dz=np.load(d/'terrain_local.npz')
   assert dz['height_m'].shape==dz['valid'].shape==(dem['height'],dem['width'])
   assert np.isfinite(dz['height_m'][dz['valid']]).all()
   assert dem['extent_m']<=5000
  else:dem={}
  assert {x['source_instance_id'] for x in match}==({x['instance_id'] for x in s}|{'sem_'+str(x['region_id']) for x in sem_regions})
  for x in match:
   if x.get('reference_group_id'):assert x['reference_group_id']!=q
   if not x.get('geometric_verification',False):assert not x.get('matches')
  m.update(mask_count=len(s),union_mask_fraction=float(np.any(masks,axis=0).mean()) if len(s) else 0,predicted_iou_mean=float(np.mean(z['scores'])) if len(s) else None,
   detected_count=len(det),sem_class_count=len(sem['observed_classes']),assigned_labels=sum(x['label'] is not None for x in f),ocr_count=len(ocr),features=len(feat['descriptors']),
   visual_reference_candidates=sum(x.get('reference_group_id') is not None for x in match),geometry_verified=sum(x.get('geometric_verification',False) for x in match),
   dem_source_res=dem.get('horizontal_source_res_m'),dem_grid=[dem.get('height'),dem.get('width')],dem_extent_m=dem.get('extent_m'),dem_valid=dem.get('valid_fraction'),dem_min_m=dem.get('min_m'),dem_max_m=dem.get('max_m'),timings=read(d/'timings.json'))
 except Exception as e:m['errors'].append(repr(e))
 return m
def panel(r,metric):
 q=r['group_id'];orig=image_for(q).resize((380,250));d=OUT/q
 w,h=380,250
 try:
  z=np.load(d/'sam_masks.npz');mw=int(z['width']);ms=np.unpackbits(z['masks'],axis=-1,count=mw).astype(bool)
  rgb=np.array(image_for(q),dtype=np.float32);rng=np.random.default_rng(20270101)
  # draw large first, smaller proposals on top; overlapping masks remain in raw NPZ.
  for i in sorted(range(len(ms)),key=lambda x:int(ms[x].sum()),reverse=True):
   color=rng.integers(65,255,3);rgb[ms[i]]=rgb[ms[i]]*.55+color*.45
  overlay=Image.fromarray(np.uint8(rgb)).resize((w,h))
 except Exception:overlay=Image.new('RGB',(w,h),'#555555')
 sheet=Image.new('RGB',(2*w,294),'#f5f5f5');sheet.paste(orig,(0,25));sheet.paste(overlay,(w,25));draw=ImageDraw.Draw(sheet)
 line=f"{q} {r['category']} | masks={metric.get('mask_count','?')} labels={metric.get('assigned_labels','?')} det={metric.get('detected_count','?')}"
 draw.text((8,5),line,fill='black');draw.text((8,276),f"raw photo / actual SAM2 proposal overlay | reference candidates={metric.get('visual_reference_candidates','?')} | QA only",fill='black')
 return sheet
def run():
 metrics=[validate(r) for r in ROWS];write(QA/'metrics.json',metrics)
 for cat in ['urban','rural','architecture','mountain','coastal']:
  a=[(r,m) for r,m in zip(ROWS,metrics) if r['category']==cat];
  for k in range(0,len(a),12):
   part=a[k:k+12];sheet=Image.new('RGB',(760,294*len(part)),'white')
   for i,(r,m) in enumerate(part):sheet.paste(panel(r,m),(0,294*i))
   sheet.save(QA/f'{cat}_{k//12:02}_review.jpg',quality=88,optimize=True)
 good=[x for x in metrics if not x['errors']]
 summary={'status':'automated_outputs_complete' if len(good)==len(ROWS) else 'incomplete','count':len(ROWS),'complete_packages':len(good),'errors':[{'group_id':x['group_id'],'errors':x['errors']} for x in metrics if x['errors']],
          'metrics':{},'phase_seconds':{},'manual_review_status':'pending; contact sheets generated; no accuracy claim'}
 for key in ['mask_count','detected_count','sem_class_count','assigned_labels','ocr_count','features','visual_reference_candidates','geometry_verified']:
  nums=[x[key] for x in good];summary['metrics'][key]={'total':sum(nums),'median':statistics.median(nums) if nums else None,'min':min(nums) if nums else None,'max':max(nums) if nums else None}
 for phase in ['sam','det','semantic','ocr','features']:
  vals=[x['timings'][phase]['elapsed_s'] for x in good if phase in x['timings']]
  summary['phase_seconds'][phase]={'count':len(vals),'sum':sum(vals),'median':statistics.median(vals) if vals else None}
 summary['dem_resolution_distribution']=dict(collections.Counter(x.get('dem_source_res') for x in good if x.get('dem_source_res') is not None))
 write(QA/'summary.json',summary)
 print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':
 run()
 raise SystemExit(0 if read(QA/'summary.json')['status']=='automated_outputs_complete' else 1)
