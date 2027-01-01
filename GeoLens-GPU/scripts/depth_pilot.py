"""Actual pretrained relative depth inferred only on question photos."""
import os,json,time,traceback
from pathlib import Path
import numpy as np
from PIL import Image
import torch
from transformers import AutoImageProcessor,AutoModelForDepthEstimation
from model_specs import SPECS
from depth_geometry import geometry,glb
P=Path(__file__).resolve().parents[1];OUT=P/os.environ.get('GEOLENS_OUTPUT','results/pilot')
ROWS=[json.loads(s) for s in (P/'data'/os.environ.get('GEOLENS_MANIFEST','pilot25.jsonl')).read_text().splitlines()]
ROWS=[r for r in ROWS if r.get('role')!='reference_candidate']
repo,rev=SPECS['depth']
assert torch.cuda.is_available(),'Run depth on CUDA GPU'
todo=[r for r in ROWS if not all((OUT/r['group_id']/n).is_file() for n in ['photo_depth.npz','photo_scene.glb','photo_depth.json'])]
if todo:
 processor=AutoImageProcessor.from_pretrained(repo,revision=rev)
 model=AutoModelForDepthEstimation.from_pretrained(repo,revision=rev,use_safetensors=True).to('cuda').eval()
for r in todo:
 d=OUT/r['group_id'];d.mkdir(parents=True,exist_ok=True);t=time.perf_counter()
 try:
  im=Image.open(P/'data'/r['image_path']).convert('RGB')
  inputs=processor(images=im,return_tensors='pt').to('cuda')
  with torch.inference_mode():
   pred=model(**inputs).predicted_depth
   dep=torch.nn.functional.interpolate(pred.unsqueeze(1),size=(im.height,im.width),mode='bicubic',align_corners=False).squeeze().float().cpu().numpy()
  if not np.isfinite(dep).all():raise ValueError('nonfinite model depth')
  sem=np.asarray(Image.open(d/'semantic.png'));mapping=json.loads((d/'semantic.json').read_text())['mapping']
  sky=[int(k) for k,v in mapping.items() if v.lower().strip()=='sky']
  verts,colors,faces,meta=geometry(np.asarray(im),dep,np.isin(sem,sky))
  np.savez_compressed(d/'photo_depth.npz',relative_depth=dep.astype(np.float32),meaning='relative inverse-depth-like score; larger is nearer; no metric truth')
  glb(d/'photo_scene.glb',verts,colors,faces)
  info={'model':repo,'revision':rev,'device':torch.cuda.get_device_name(0),'model_elapsed_s':time.perf_counter()-t,'width':im.width,'height':im.height,**meta,'view_limit':'near source viewpoint only; no true hidden back surfaces; use small orbit e.g. ±15 degrees','status':'predicted_relative_depth_mesh','manual_review_required':True}
  path=d/'photo_depth.json';tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(info,ensure_ascii=False,indent=2));tmp.replace(path)
  print(r['group_id'],info['vertices'],info['triangles'],info['model_elapsed_s'],flush=True)
 except Exception:traceback.print_exc()
missing=[r['group_id'] for r in ROWS if not all((OUT/r['group_id']/n).is_file() for n in ['photo_depth.npz','photo_scene.glb','photo_depth.json'])]
print('Missing photo depth:',missing,flush=True)
raise SystemExit(bool(missing))
