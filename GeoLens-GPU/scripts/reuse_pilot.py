"""Reuse immutable visual outputs for identical images and SAM settings (not matching).
No rerun of GPU models for the same pilot photos."""
import os,json,shutil
from pathlib import Path
P=Path(__file__).resolve().parents[1];src=P/'results/pilot';dst=P/'results/all'
pilot={r['group_id']:r for r in map(json.loads,(P/'data/pilot25.jsonl').read_text().splitlines())}
allrows={r['group_id']:r for r in map(json.loads,(P/'data/manifest.jsonl').read_text().splitlines())}
config={'points_per_crop':int(os.environ.get('SAM_GRID','32')),'predicted_iou_threshold':float(os.environ.get('SAM_IOU','0.78')),'stability_score_threshold':float(os.environ.get('SAM_STABILITY','0.88'))}
files=['sam_instances.json','sam_masks.npz','detections.json','semantic.png','semantic.json','ocr.json','features.npz','features.json','photo_depth.json','photo_depth.npz','photo_scene.glb','timings.json','terrain.json','terrain_local.npz','terrain_15km.json','terrain_15km.npz','semantic_fallback.json','semantic_fallback.png','answer_review_vlm_raw.json']
count=0
for k,r in pilot.items():
 if allrows[k]['sha256']!=r['sha256']:continue
 a=src/k;b=dst/k;b.mkdir(parents=True,exist_ok=True)
 if not (a/'sam_instances.json').exists():continue
 s=json.loads((a/'sam_instances.json').read_text())
 if any(s.get(key)!=value for key,value in config.items()):
  print('Skip reuse, segmentation config differs:',k);continue
 if (b/'sam_instances.json').exists():
  x=json.loads((b/'sam_instances.json').read_text())
  if any(x.get(key)!=value for key,value in config.items()):continue
 for name in files:
  if (a/name).is_file() and not (b/name).exists():shutil.copy2(a/name,b/name)
 if (a/'vlm_batches').is_dir():shutil.copytree(a/'vlm_batches',b/'vlm_batches',dirs_exist_ok=True)
 count+=1
print('Pilot same-configuration visual data reused:',count)
