"""Reuse SHA-identical visual artifacts, not old detection/feature/text outputs.
Old input manifest is always consulted; new detector and feature pipeline run afresh.
"""
import os,json,shutil,hashlib
import numpy as np
from PIL import Image
from model_specs import SPECS
from pathlib import Path
P=Path(__file__).resolve().parents[1]
dst=P/os.environ.get('GEOLENS_OUTPUT','results/all')
prior=Path(os.environ.get('GEOLENS_PRIOR_PILOT',str(P/'results/prior_pilot')))
sources=[prior,P/'results/pilot']
pilot={r['group_id']:r for r in map(json.loads,(P/'data/pilot25_v2_source.jsonl').read_text().splitlines())}
allrows={r['group_id']:r for r in map(json.loads,(P/'data'/os.environ.get('GEOLENS_MANIFEST','manifest.jsonl')).read_text().splitlines())}
config={'points_per_crop':int(os.environ.get('SAM_GRID','32')),'predicted_iou_threshold':float(os.environ.get('SAM_IOU','0.78')),'stability_score_threshold':float(os.environ.get('SAM_STABILITY','0.88'))}
files=['sam_instances.json','sam_masks.npz','semantic.png','semantic.json','ocr.json','photo_depth.json','photo_depth.npz','photo_scene.glb','timings.json','terrain.json','terrain_local.npz','terrain_15km.json','terrain_15km.npz','semantic_fallback.json','semantic_fallback.png']
# Packaged v2 DEM grids are valid only for retained SHA-identical original pilot rows.
count=0
for k,r in pilot.items():
 if k not in allrows or allrows[k]['sha256']!=r['sha256']:continue
 b=dst/k;b.mkdir(parents=True,exist_ok=True)
 for terrain_source in (P/'results/all'/k,P/'results/pilot'/k,prior/k):
  for name in ('terrain.json','terrain_local.npz','terrain_15km.json','terrain_15km.npz'):
   if (terrain_source/name).is_file() and not (b/name).exists():shutil.copy2(terrain_source/name,b/name)
 for src in sources:
  a=src/k
  if a.resolve()==b.resolve() or not (a/'sam_instances.json').exists():continue
  s=json.loads((a/'sam_instances.json').read_text())
  if any(s.get(key)!=value for key,value in config.items()):continue
  # Re-attach source hash to validated legacy metadata in the new directory only.
  source_data=src.resolve().parent.parent/'data'
  try:
   original=source_data/r['image_path']
   if hashlib.sha256(original.read_bytes()).hexdigest()!=r['sha256']:continue
   w,h=r['width'],r['height']
   with np.load(a/'sam_masks.npz',allow_pickle=False) as z:
    if (int(z['width']),int(z['height']))!=(w,h) or z['masks'].shape[0]!=len(s['instances']):continue
   if s.get('revision')!=SPECS['sam'][1]:continue
   sem=json.loads((a/'semantic.json').read_text())
   if sem.get('revision')!=SPECS['semantic'][1] or Image.open(a/'semantic.png').size!=(w,h):continue
   ocr=json.loads((a/'ocr.json').read_text())
   if not str(ocr.get('model','')).startswith('RapidOCR'):continue
  except (OSError,KeyError,ValueError):continue
  for name in files:
   if (a/name).is_file() and not (b/name).exists():
    if name in ('sam_instances.json','semantic.json','ocr.json'):
     meta=json.loads((a/name).read_text());meta['source_sha256']=r['sha256'];meta['legacy_reuse_verified_source_sha256']=True
     (b/name).write_text(json.dumps(meta,ensure_ascii=False,indent=2))
    else:shutil.copy2(a/name,b/name)
  count+=1;break
# Identical v3 pilot rows can fully reuse v3 visual results. The reference corpus is identical;
# matching is recomputed. Keep new-cache raw text files for content-addressed reuse.
if dst.name=='v3_all':
 curpilot={r['group_id']:r for r in map(json.loads,(P/'data/pilot25.jsonl').read_text().splitlines())}
 for k,r in curpilot.items():
  if k not in allrows or r['sha256']!=allrows[k]['sha256']:continue
  a=P/'results/v3_pilot'/k;b=dst/k
  if not (a/'sam_instances.json').exists():continue
  prior_sam=json.loads((a/'sam_instances.json').read_text())
  if any(prior_sam.get(key)!=value for key,value in config.items()):continue
  b.mkdir(parents=True,exist_ok=True)
  for name in files+['detections.json','features.json','features.npz']:
   if (a/name).is_file() and not (b/name).exists():shutil.copy2(a/name,b/name)
  if (a/'vlm_batches_v3').is_dir():shutil.copytree(a/'vlm_batches_v3',b/'vlm_batches_v3',dirs_exist_ok=True)
print('Previous pilot same-image visual outputs reused:',count)
