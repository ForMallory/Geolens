"""Semantic fallback: for pixels not covered by instance proposals, generate
selectable connected components from the actual semantic map. These are not
individual objects, and no predicted IoU or fake detection probability is set."""
import json,os
from pathlib import Path
import numpy as np
from PIL import Image
import cv2
P=Path(__file__).resolve().parents[1]
R=P/os.environ.get('GEOLENS_OUTPUT','results/pilot')
rows=[json.loads(s) for s in (P/'data'/os.environ.get('GEOLENS_MANIFEST','pilot25.jsonl')).read_text().splitlines()]
for r in rows:
 d=R/r['group_id'];z=np.load(d/'sam_masks.npz')
 w,h=int(z['width']),int(z['height'])
 masks=np.unpackbits(z['masks'],axis=-1,count=w).astype(bool)
 covered=masks.any(axis=0) if len(masks) else np.zeros((h,w),bool)
 sem=np.asarray(Image.open(d/'semantic.png'))
 labels=json.loads((d/'semantic.json').read_text())['mapping']
 ids=np.zeros((h,w),dtype=np.uint16);records=[]
 for cl in np.unique(sem):
  if int(cl)==0:continue
  binary=((sem==cl)&~covered).astype(np.uint8)
  n,parts,stats,_=cv2.connectedComponentsWithStats(binary,connectivity=8)
  for i in range(1,n):
   x,y,ww,hh,area=map(int,stats[i])
   if area<64 or len(records)>=65534:continue
   k=len(records)+1;ids[parts==i]=k
   records.append({'region_id':k,'semantic_class_id':int(cl),'label':labels.get(str(int(cl)),str(cl)),'bbox':[x,y,x+ww,y+hh],'area_pixels':area,'type':'semantic_connected_component_not_instance'})
 Image.fromarray(ids).save(d/'semantic_fallback.png')
 data={'width':w,'height':h,'instance_union_fraction':float(covered.mean()),'selectable_union_fraction':float((covered|(ids>0)).mean()),'regions':records,'note':'Instance proposals and semantic regions are different; tiny residual areas may not be selectable; no claim of exhaustive instance segmentation.'}
 (d/'semantic_fallback.json').write_text(json.dumps(data,ensure_ascii=False,indent=2))
 print(r['group_id'],len(masks),len(records),data['selectable_union_fraction'],flush=True)
