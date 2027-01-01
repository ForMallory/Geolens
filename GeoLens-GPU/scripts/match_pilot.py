"""Actual DINOv2 mask-crop retrieval plus SIFT/RANSAC. No geographic predictions."""
import json,time,collections,hashlib,os
from pathlib import Path
import numpy as np
import cv2
from PIL import Image
P=Path(__file__).resolve().parents[1];ROOT=P/'data';OUT=P/os.environ.get('GEOLENS_OUTPUT','results')
ROWS=[json.loads(s) for s in (P/'data'/os.environ.get('GEOLENS_MANIFEST','pilot25.jsonl')).read_text().splitlines()]
cv2.setNumThreads(3)
def write(p,val):
 tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(val,ensure_ascii=False,allow_nan=False,indent=2));tmp.replace(p)
def wrapper():
 begin=time.perf_counter();records=[];vectors=[];by_group={};all_meta={}
 for r in ROWS:
  q=r['group_id'];d=OUT/q
  if not (d/'features.npz').exists() or not (d/'features.json').exists():continue
  m=json.loads((d/'features.json').read_text());z=np.load(d/'features.npz')
  all_meta[q]=m
  for i,x in zip(z['instance_indices'],z['descriptors']):
   rec=m['instances'][int(i)]
   records.append((q,int(i),rec));vectors.append(x)
 if not records:raise RuntimeError('no real DINOv2 descriptors')
 X=np.stack(vectors).astype(np.float32);groups=np.array([q for q,_,_ in records]);labels=np.array([(r.get('label') or '').casefold().strip() for _,_,r in records])
 semantics=np.array([(r.get('semantic_majority') or '').casefold().strip() if r.get('semantic_purity',0)>=.65 else '' for _,_,r in records])
 qrows={r['group_id']:r for r in ROWS};cache={}
 reference_only=np.array([qrows[q].get('role')=='reference_candidate' for q,_,_ in records]);has_reference=bool(reference_only.any())
 def sift(q,i,r):
  key=(q,i)
  if key in cache:return cache[key]
  if len(cache)>=512:cache.pop(next(iter(cache)))
  row=qrows[q];d=OUT/q;z=np.load(d/'sam_masks.npz');mask=np.unpackbits(z['masks'][i],axis=-1,count=int(z['width'])).astype(np.uint8)*255
  im=np.asarray(Image.open(ROOT/row['image_path']).convert('RGB'));x1,y1,x2,y2=r['crop_bbox']
  gray=cv2.cvtColor(im[y1:y2,x1:x2],cv2.COLOR_RGB2GRAY)
  mm=mask[y1:y2,x1:x2];s=cv2.SIFT_create(nfeatures=500)
  kp,des=s.detectAndCompute(gray,mm);pts=np.array([[p.pt[0]+x1,p.pt[1]+y1] for p in kp],np.float32).reshape(-1,2)
  result=(pts,des,(x2-x1)*(y2-y1));cache[key]=result;return result
 def verify(i,j):
  q,a,r=records[i];ref,b,s=records[j]
  p,da,area1=sift(q,a,r);k,db,area2=sift(ref,b,s)
  base={'local_method':'OpenCV SIFT + Lowe ratio 0.75 + homography RANSAC 3 px','source_keypoint_count':len(p),'reference_keypoint_count':len(k),'local_match_count':0,'inlier_count':0,'inlier_ratio':0.0,'geometric_verification':False,'source_keypoints':[],'reference_keypoints':[],'matches':[]}
  if da is None or db is None or len(da)<4 or len(db)<2:return base
  raw=cv2.BFMatcher(cv2.NORM_L2).knnMatch(da,db,k=2);good=[x for pair in raw if len(pair)==2 for x,y in [pair] if x.distance<.75*y.distance]
  base['local_match_count']=len(good)
  if len(good)<4:return base
  p1=np.array([p[x.queryIdx] for x in good],np.float32);p2=np.array([k[x.trainIdx] for x in good],np.float32)
  H,valid=cv2.findHomography(p1,p2,cv2.RANSAC,3.0,maxIters=2000,confidence=.995)
  if H is None or valid is None:return base
  ix=np.flatnonzero(valid.ravel());n=len(ix);ratio=n/len(good)
  coverage1=float(cv2.contourArea(cv2.convexHull(p1[ix]))) if n>=3 else 0
  coverage2=float(cv2.contourArea(cv2.convexHull(p2[ix]))) if n>=3 else 0
  verified=n>=8 and ratio>=.35 and coverage1/max(1,area1)>=.035 and coverage2/max(1,area2)>=.035
  base.update(inlier_count=n,inlier_ratio=ratio,geometric_verification=verified,source_hull_fraction=coverage1/max(1,area1),reference_hull_fraction=coverage2/max(1,area2))
  if verified:
   #Only genuine RANSAC inliers appear as correspondence lines.
   base.update(source_keypoints=p1[ix].tolist(),reference_keypoints=p2[ix].tolist(),matches=[[l,l] for l in range(n)])
  return base
 for i,(q,idx,rec) in enumerate(records):
  if i%128==0:sim_block=X[i:i+128]@X.T
  if q not in by_group:by_group[q]=[]
  others=groups!=q
  if has_reference and qrows[q].get('role')!='reference_candidate':others &= reference_only
  label=labels[i];sem=semantics[i]
  eligible=(labels==label)&others if label else np.zeros(len(records),bool)
  basis='same_assigned_label'
  if not eligible.any() and sem:
   eligible=(semantics==sem)&others;basis='same_dominant_semantic_class'
  if not eligible.any():
   by_group[q].append({'source_instance_id':rec['instance_id'],'status':'no_label_compatible_reference','similarity_score':None,'matches':[]});continue
  sim=sim_block[i%128].copy();sim[~eligible]=-np.inf;j=int(sim.argmax());ref,ix,other=records[j]
  geo=verify(i,j)
  by_group[q].append({'source_instance_id':rec['instance_id'],'reference_group_id':ref,'reference_instance_id':other['instance_id'],'source_bbox':rec['bbox'],'reference_bbox':other['bbox'],'reference_label':other.get('label'),'candidate_basis':basis,'similarity_metric':'L2-normalized DINOv2 CLS cosine similarity','similarity_score':float(np.clip(sim[j],-1,1)),'status':'geometrically_verified_candidate' if geo['geometric_verification'] else 'visual_similarity_candidate_not_geometry_verified','note':'Not a verified same place or country. Candidate requires human visual review.',**geo})
 for q,meta in all_meta.items():
  rows=by_group.get(q,[]);done={x['source_instance_id'] for x in rows}
  rows.extend({'source_instance_id':r['instance_id'],'status':'too_small_for_feature_crop','similarity_score':None,'matches':[]} for r in meta['instances'] if r['instance_id'] not in done)
  write(OUT/q/'matching.json',{'feature_model':'facebook/dinov2-small','feature_revision':'ed25f3a31f01632728cabb09d1542f84ab7b0056','pool':'different pictures; question candidates retrieve only the dedicated reference pool when present; pilot retrieves other pilot pictures; label compatible','threshold_policy':'no location probability; cosine candidate is not an accepted geographic clue without review','matches':rows})
  log={'group_id':q,'instances':len(rows),'retrieval_candidates':sum(x.get('reference_group_id') is not None for x in rows),'geometry_verified':sum(x.get('geometric_verification',False) for x in rows)}
  print(json.dumps(log,ensure_ascii=False),flush=True)
 print(json.dumps({'elapsed_s':time.perf_counter()-begin,'image_count':len(all_meta),'embeddings':len(records),'cached_sift_instances':len(cache)}),flush=True)
if __name__=='__main__':wrapper()
