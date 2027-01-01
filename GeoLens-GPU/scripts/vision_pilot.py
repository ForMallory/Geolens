"""Offline real-model pilot. Intermediate artifacts only; no score simulation."""
from __future__ import annotations
import argparse,collections,gc,hashlib,json,math,os,resource,time,traceback
from pathlib import Path
import numpy as np
from PIL import Image
import cv2
import torch
from transformers import pipeline,AutoProcessor,AutoModelForZeroShotObjectDetection,AutoModel,AutoImageProcessor,AutoModelForSemanticSegmentation,SegformerImageProcessor
P=Path(__file__).resolve().parents[1]
ROOT=P/'data'
OUT=P/os.environ.get('GEOLENS_OUTPUT','results')
from region_features import (REGION_SCHEMA_VERSION, DETECTION_LABELS, read_manifest,
    validate_image_digest, collect_regions, region_mask, normalize_label, box_iou, category_for_label, dependency_fingerprint)
from selectable_regions import build_fallback
SCOPE="questions"
MODELS={
 'sam':('facebook/sam2.1-hiera-tiny','de431c4043854a71d8101e17995dfe596bf101a5'),
 'det':('IDEA-Research/grounding-dino-tiny','a2bb814dd30d776dcf7e30523b00659f4f141c71'),
 'semantic':('nvidia/segformer-b0-finetuned-ade-512-512','489d5cd81a0b59fab9b7ea758d3548ebe99677da'),
 'features':('facebook/dinov2-small','ed25f3a31f01632728cabb09d1542f84ab7b0056')
}
LABELS=DETECTION_LABELS
LABELS_VERSION=3
DEVICE=os.environ.get('GEOLENS_DEVICE','cuda')
if DEVICE=='cuda' and not torch.cuda.is_available():
 raise SystemExit('CUDA unavailable. Use a CUDA PyTorch image; CPU is not an automatic fallback.')
if DEVICE not in ('cuda','cpu'):raise SystemExit('GEOLENS_DEVICE must be cuda or cpu')
if DEVICE=='cuda':torch.set_float32_matmul_precision('high')
GRID=int(os.environ.get('SAM_GRID','32'))
BATCH=int(os.environ.get('SAM_BATCH','16'))
IOU=float(os.environ.get('SAM_IOU','0.78'))
STABILITY=float(os.environ.get('SAM_STABILITY','0.88'))
torch.set_num_threads(int(os.environ.get('PILOT_THREADS','4')));torch.set_num_interop_threads(2)
cv2.setNumThreads(2)
def now():return time.perf_counter()
def log(**kw):print(json.dumps(kw,ensure_ascii=False,default=str),flush=True)
def write(p,data):
 tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False));tmp.replace(p)
def loc(row):d=OUT/row['group_id'];d.mkdir(exist_ok=True,parents=True);return d
def im(row):return Image.open(validate_image_digest(row,ROOT)).convert('RGB')
def timing(d,phase,seconds,**more):
 p=d/'timings.json';j=json.loads(p.read_text()) if p.exists() else {};j[phase]={'elapsed_s':round(seconds,4),**more};write(p,j)
def stamp(phase):m,rev=MODELS[phase];return {'model':m,'revision':rev,'framework':f'transformers 4.57.3 / PyTorch {torch.__version__}', 'device':DEVICE}
def bench_start(phase):return now()
def cleanup(*objs):
 gc.collect()
def bbox(m):
 yy,xx=np.nonzero(m)
 if not len(xx):return [0,0,0,0]
 return [int(xx.min()),int(yy.min()),int(xx.max()+1),int(yy.max()+1)]
def write_sam(d,ms,scores,w,h,secs,reuse=False,source_sha256=None):
 ms=np.asarray(ms,bool)
 if len(ms)==0:ms=np.empty((0,h,w),bool)
 if ms.shape[1:]!=(h,w):raise ValueError(f'mask dimensions {ms.shape}, {(h,w)}')
 if len(scores)!=len(ms):raise ValueError('score count')
 rec=[]
 for i,(m,s) in enumerate(zip(ms,scores)):
  rec.append({'instance_id':f'mask_{i:03d}','bbox':bbox(m),'area_pixels':int(m.sum()),'area_fraction':float(m.mean()),'predicted_iou':float(s),'score_type':'SAM2 predicted IoU; not measured ground-truth IoU','mask_index':i})
 tmp=d/'sam_masks.tmp.npz'
 np.savez_compressed(tmp,masks=np.packbits(ms,axis=-1),width=w,height=h,scores=np.asarray(scores,dtype=np.float32));tmp.replace(d/'sam_masks.npz')
 write(d/'sam_instances.json',{**stamp('sam'),'source_sha256':source_sha256,'points_per_crop':GRID,'points_per_batch':BATCH,'predicted_iou_threshold':IOU,'stability_score_threshold':STABILITY,'width':w,'height':h,'instances':rec,'note':'Class-agnostic proposals; not exhaustive and not human-verified.'})
 timing(d,'sam',secs,count=len(rec),benchmark_reused=reuse)
 return len(rec)
def cached_visual(r,phase,paths):
 d=loc(r)
 try:
  meta=json.loads((d/paths[0]).read_text(encoding='utf-8'))
  if not all((d/path).is_file() for path in paths):return False
  if meta.get('source_sha256')!=r['sha256']:return False
  if phase in MODELS and meta.get('revision')!=MODELS[phase][1]:return False
  if phase=='sam':
   params={'points_per_crop':GRID,'predicted_iou_threshold':IOU,'stability_score_threshold':STABILITY}
   if any(meta.get(k)!=v for k,v in params.items()):
    raise RuntimeError('Existing SAM output config differs; use a clean results directory for a new grid/threshold experiment.')
  return True
 except (ValueError,OSError,KeyError):return False
def sam(rows):
 wanted=[r for r in rows if not cached_visual(r,'sam',['sam_instances.json','sam_masks.npz'])]
 if not wanted:return
 m,rev=MODELS['sam'];t=now();g=pipeline('mask-generation',model=m,revision=rev,device=0 if DEVICE=='cuda' else -1);log(phase='sam',model_load_s=now()-t)
 for r in wanted:
  d=loc(r);image=im(r);t=now()
  try:
   with torch.inference_mode():a=g(image,points_per_crop=GRID,points_per_batch=BATCH,pred_iou_thresh=IOU,stability_score_thresh=STABILITY,crops_n_layers=0)
   if DEVICE=='cuda':torch.cuda.synchronize()
   sec=now()-t;ms=np.stack(a['masks']) if len(a['masks']) else np.empty((0,image.height,image.width),bool)
   n=write_sam(d,ms,a['scores'],image.width,image.height,sec,source_sha256=r['sha256'])
   log(phase='sam',group_id=r['group_id'],seconds=sec,count=n,peak_rss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1));del a,ms;gc.collect()
  except Exception as e:log(phase='sam',group_id=r['group_id'],error=repr(e));traceback.print_exc()
 del g;gc.collect()
def det(rows):
 def current(r):
  p=loc(r)/'detections.json'
  if not p.is_file():return False
  try:
   old=json.loads(p.read_text(encoding='utf-8'))
   return old.get('prompt_version')==LABELS_VERSION and old.get('prompt_labels')==LABELS and old.get('source_sha256')==r['sha256'] and old.get('revision')==MODELS['det'][1]
  except (ValueError,OSError):return False
 wanted=[r for r in rows if not current(r)]
 if not wanted:return
 m,rev=MODELS['det'];t=now()
 processor=AutoProcessor.from_pretrained(m,revision=rev)
 model=AutoModelForZeroShotObjectDetection.from_pretrained(m,revision=rev,use_safetensors=True).to(DEVICE).eval()
 log(phase='det',model_load_s=now()-t)
 # Separate vocabulary into short prompts, avoid silent tokenizer truncation.
 prompt_groups=[LABELS[i:i+16] for i in range(0,len(LABELS),16)]
 for r in wanted:
  d=loc(r);image=im(r);t=now()
  try:
   raw=[]
   for labels_group in prompt_groups:
    inputs=processor(images=image,text=[labels_group],return_tensors='pt').to(DEVICE)
    with torch.inference_mode():out=model(**inputs)
    res=processor.post_process_grounded_object_detection(out,input_ids=inputs.input_ids,threshold=.25,text_threshold=.25,target_sizes=[(image.height,image.width)])[0]
    labels=res.get('text_labels',res.get('labels',[]))
    for b,score,label in zip(res['boxes'],res['scores'],labels):
     bb=[float(x) for x in b]
     bb=[max(0,min(image.width,bb[0])),max(0,min(image.height,bb[1])),max(0,min(image.width,bb[2])),max(0,min(image.height,bb[3]))]
     if bb[2]>bb[0] and bb[3]>bb[1]:
      raw.append({'label':str(label),'bbox':bb,'score':float(score),'score_type':'Grounding DINO text-box score; not geography probability'})
    del out,res,inputs
   # Suppress duplicate boxes only for the same normalized model phrase.
   dets=[]
   for rec in sorted(raw,key=lambda d:(-d['score'],normalize_label(d['label']),d['bbox'])):
    if any(normalize_label(x['label'])==normalize_label(rec['label']) and box_iou(x['bbox'],rec['bbox'])>=.7 for x in dets):continue
    dets.append({'detection_id':f'det_{len(dets):04d}',**rec})
   if DEVICE=='cuda':torch.cuda.synchronize()
   sec=now()-t;write(d/'detections.json',{**stamp('det'),'source_sha256':r['sha256'],'prompt_version':LABELS_VERSION,
       'prompt_labels':LABELS,'prompt_groups':prompt_groups,'box_threshold':.25,'text_threshold':.25,'detections':dets})
   timing(d,'det',sec,count=len(dets));log(phase='det',group_id=r['group_id'],seconds=sec,count=len(dets))
   gc.collect()
  except Exception as e:log(phase='det',group_id=r['group_id'],error=repr(e));traceback.print_exc()
 del model,processor;gc.collect()
def semantic(rows):
 wanted=[r for r in rows if not cached_visual(r,'semantic',['semantic.json','semantic.png'])]
 if not wanted:return
 m,rev=MODELS['semantic'];t=now()
 model=AutoModelForSemanticSegmentation.from_pretrained(m,revision=rev,use_safetensors=True).to(DEVICE).eval()
 try:proc=AutoImageProcessor.from_pretrained(m,revision=rev);preprocess='repository image processor'
 except Exception:
  proc=SegformerImageProcessor(do_resize=True,size={'height':512,'width':512});preprocess='512x512 ImageNet-normalized SegFormerImageProcessor'
 labels={int(k)+1:v for k,v in model.config.id2label.items()}
 log(phase='semantic',model_load_s=now()-t)
 for r in wanted:
  d=loc(r);image=im(r);t=now()
  try:
   inputs=proc(images=image,return_tensors='pt').to(DEVICE)
   with torch.inference_mode():a=model(**inputs);res=proc.post_process_semantic_segmentation(a,target_sizes=[(image.height,image.width)])[0].cpu().numpy()+1
   if res.max()>255:raise ValueError('too many classes for uint8')
   temp=d/'semantic.tmp.png';Image.fromarray(res.astype(np.uint8)).save(temp);temp.replace(d/'semantic.png')
   counts=collections.Counter(res.ravel().tolist());classes=[{'class_id':k,'class_name':labels.get(k,str(k)),'pixels':int(v),'fraction':float(v/res.size)} for k,v in counts.most_common()]
   if DEVICE=='cuda':torch.cuda.synchronize()
   sec=now()-t;write(d/'semantic.json',{**stamp('semantic'),'source_sha256':r['sha256'],'preprocess':preprocess,'mapping':labels,'observed_classes':classes,'note':'ADE20K semantic classes, shifted by +1 (0 reserved for unlabelled); not instances.'})
   timing(d,'semantic',sec,classes=len(classes));log(phase='semantic',group_id=r['group_id'],seconds=sec,count=len(classes))
   del a,res,inputs;gc.collect()
  except Exception as e:log(phase='semantic',group_id=r['group_id'],error=repr(e));traceback.print_exc()
 del model,proc;gc.collect()
def ocr(rows):
 wanted=[r for r in rows if not cached_visual(r,'ocr',['ocr.json'])]
 if not wanted:return
 from rapidocr_onnxruntime import RapidOCR
 t=now();engine=RapidOCR(intra_op_num_threads=2,inter_op_num_threads=1)
 log(phase='ocr',model_load_s=now()-t)
 for r in wanted:
  d=loc(r);image=np.asarray(im(r));t=now()
  try:
   raw,_=engine(image[:,:,::-1].copy());items=[]
   for i,(points,text,score) in enumerate(raw or []):
    items.append({'ocr_id':f'ocr_{i:04d}','polygon':[[float(x),float(y)] for x,y in points],'recognized_text':text,'score':float(score),'visibility':'private_until_review'})
   sec=now()-t;write(d/'ocr.json',{'source_sha256':r['sha256'],'model':'RapidOCR ONNXRuntime 1.4.4 bundled detection / recognition models','language_scope':'default Chinese/English-oriented, other scripts not guaranteed','items':items,'note':'Actual output; do not expose location-bearing words before answer.'})
   timing(d,'ocr',sec,count=len(items));log(phase='ocr',group_id=r['group_id'],seconds=sec,count=len(items))
  except Exception as e:log(phase='ocr',group_id=r['group_id'],error=repr(e));traceback.print_exc()
 del engine;gc.collect()
def merged(row,ms):
 d=loc(row);a=json.loads((d/'sam_instances.json').read_text())['instances']
 detections=json.loads((d/'detections.json').read_text())['detections'] if (d/'detections.json').exists() else []
 sem=None;mapping={}
 if (d/'semantic.png').exists() and (d/'semantic.json').exists():
  sem=np.asarray(Image.open(d/'semantic.png'));mapping=json.loads((d/'semantic.json').read_text())['mapping']
 out=[]
 for rec,m in zip(a,ms):
  area=int(m.sum());x1,y1,x2,y2=rec['bbox'];ba=max(1,(x2-x1)*(y2-y1));best=None
  for d0 in detections:
   a1,b1,a2,b2=d0['bbox'];inter=max(0,min(x2,a2)-max(x1,a1))*max(0,min(y2,b2)-max(y1,b1));union=ba+(a2-a1)*(b2-b1)-inter
   iou=inter/max(1,union)
   cat=category_for_label(d0.get('label'))
   rank=iou*d0['score']*(1.15 if cat in {'plate','road_marking','road_sign','text','fire_hydrant'} else 1.0)
   if iou>=.32 and (best is None or rank>best[2]):best=(iou,d0,rank)
  if sem is not None and area:
   ids,cnt=np.unique(sem[m],return_counts=True);ix=int(np.argmax(cnt));purity=float(cnt[ix]/area);semantic_label=mapping.get(str(int(ids[ix])))
  else:purity=0;semantic_label=None
  item={**rec,'label':None,'label_source':'unknown','semantic_majority':semantic_label,'semantic_purity':purity}
  if best:
   item.update(label=best[1]['label'],label_source='Grounding DINO box overlap',recognition_score=best[1]['score'],bbox_iou=best[0],detection_id=best[1]['detection_id'])
  elif semantic_label and purity>=.78:
   item.update(label=semantic_label,label_source='SegFormer semantic region majority (not independent instance classification)')
  item['geography_clue_status']='requires-human-review; no geographic uniqueness inferred'
  out.append(item)
 return out
def cropbox(m,bb):
 x1,y1,x2,y2=bb;h,w=m.shape
 pad=max(2,int(max(x2-x1,y2-y1)*.04))
 return [max(0,x1-pad),max(0,y1-pad),min(w,x2+pad),min(h,y2+pad)]
def masked_input(rgb,mask,box):
 x1,y1,x2,y2=box;crop=rgb[y1:y2,x1:x2].copy();m=mask[y1:y2,x1:x2]
 crop[~m]=np.array([124,116,104],np.uint8)
 image=Image.fromarray(crop);ratio=224/max(image.size);image=image.resize((max(1,round(image.width*ratio)),max(1,round(image.height*ratio))),Image.Resampling.BICUBIC)
 canvas=Image.new('RGB',(224,224),(124,116,104));canvas.paste(image,((224-image.width)//2,(224-image.height)//2))
 a=np.asarray(canvas,dtype=np.float32)/255
 a=(a-np.array([.485,.456,.406],np.float32))/np.array([.229,.224,.225],np.float32)
 return np.moveaxis(a,-1,0)
def read_masks(d):
 with np.load(d/'sam_masks.npz',allow_pickle=False) as z:return np.unpackbits(z['masks'],axis=-1,count=int(z['width'])).astype(bool)
def dependencies(r,d):
 for phase,names in [('sam',['sam_instances.json','sam_masks.npz']),('semantic',['semantic.json','semantic.png'])]:
  if not cached_visual(r,phase,names):raise ValueError(f"stale {phase}: rerun v3 with source hash")
 return {'region_schema_version':REGION_SCHEMA_VERSION,'source_sha256':r['sha256'],
         'feature_scope':SCOPE,'dependency_fingerprint':dependency_fingerprint(d),'model_revision':MODELS['features'][1]}
def features(rows):
 wanted=[]
 for r in rows:
  d=loc(r)
  try:
   signature=dependencies(r,d)
   old=json.loads((d/'features.json').read_text(encoding='utf-8'))
   if all(old.get(k)==v for k,v in signature.items()) and (d/'features.npz').is_file() and (d/'semantic_fallback.json').is_file() and (d/'semantic_fallback.png').is_file():
    with np.load(d/'features.npz',allow_pickle=False) as z:
     if 'region_descriptors' in z and 'region_indices' in z:continue
  except (ValueError,OSError,KeyError):pass
  wanted.append(r)
 if not wanted:return
 m,rev=MODELS['features'];t=now();model=AutoModel.from_pretrained(m,revision=rev,use_safetensors=True).to(DEVICE).eval();log(phase='features',model_load_s=now()-t)
 for r in wanted:
  d=loc(r);t=now()
  try:
   signature=dependencies(r,d)
   detect=json.loads((d/'detections.json').read_text(encoding='utf-8'))
   if detect.get('prompt_version')!=LABELS_VERSION or detect.get('source_sha256')!=r['sha256']:
    raise ValueError('stale detection results: run det phase v3 first')
   ms=read_masks(d);rgb=np.asarray(im(r))
   h,w=rgb.shape[:2]
   if ms.shape[1:]!=(h,w):raise ValueError('SAM/image dimensions mismatched')
   instances=merged(r,ms)
   fallback,ids=build_fallback(d)
   records=collect_regions(r,instances,detect['detections'],fallback['regions'],w,h,SCOPE=='references')
   eligible=[];inputs=[];embeds=[]
   batch_size=max(1,int(os.environ.get('FEATURE_BATCH','8')))
   def flush():
    if not inputs:return
    x=torch.from_numpy(np.stack(inputs)).to(DEVICE)
    with torch.inference_mode():v=model(pixel_values=x).last_hidden_state[:,0,:];v=torch.nn.functional.normalize(v,p=2,dim=1)
    embeds.append(v.cpu().numpy().astype(np.float32))
    inputs.clear()
   for i,rec in enumerate(records):
    x1,y1,x2,y2=rec['bbox'];rec['feature_status']='not_meaningful_category'
    if not rec.get('feature_category'):continue
    rec['feature_status']='too_small'
    if min(x2-x1,y2-y1)<6 or rec['area_pixels']<64:continue
    mask=region_mask(rec,ms,ids,w,h)
    if int(mask.sum())!=int(rec['area_pixels']):raise ValueError(f"{rec['instance_id']}: inconsistent region area")
    if not mask.any():continue
    box=cropbox(mask,rec['bbox']);rec['crop_bbox']=box;rec['feature_status']='embedded'
    eligible.append(i);inputs.append(masked_input(rgb,mask,box))
    if len(inputs)>=batch_size:flush()
   flush()
   a=np.concatenate(embeds,axis=0) if embeds else np.empty((0,model.config.hidden_size),np.float32)
   if len(a)!=len(eligible) or not np.isfinite(a).all():raise ValueError('descriptor count/state mismatch')
   # Maintain legacy SAM-only metadata and arrays for existing text/QA consumers.
   regular_count=len(instances);reg_rows=[j for j,i in enumerate(eligible) if i<regular_count]
   suffix=d/'features.tmp.npz'
   np.savez_compressed(suffix,descriptors=a[reg_rows],instance_indices=np.array([eligible[j] for j in reg_rows],np.int32),
                       region_descriptors=a,region_indices=np.array(eligible,np.int32))
   suffix.replace(d/'features.npz')
   sec=now()-t
   write(d/'features.json',{**stamp('features'),**signature,
      'preprocess':'region masked RGB crop (SAM or semantic residual; rectangular/whole reference fallback explicitly tagged), neutral gray background, proportional 224x224 letterbox, ImageNet mean/std; CLS token L2-normalized',
      'dimension':int(model.config.hidden_size),'instances':records[:regular_count],'regions':records,
      'region_geometry':'SAM mask_index, semantic ID map region_id, reference-only actual detector bbox or explicitly curated whole-image fallback; no invented mask or confidence',
      'reference_export_scope':SCOPE=='references'})
   timing(d,'features',sec,count=len(eligible),sam_count=len(reg_rows),semantic_count=sum(records[i]['region_type']=='semantic_connected_component_not_instance' for i in eligible))
   log(phase='features',group_id=r['group_id'],scope=SCOPE,seconds=sec,count=len(eligible),sam_count=len(reg_rows))
   del ms,ids,inputs,a,embeds;gc.collect()
  except Exception as e:log(phase='features',group_id=r['group_id'],error=repr(e));traceback.print_exc()
 del model;gc.collect()
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--phase',choices=['sam','det','semantic','ocr','features','all'],required=True);a.add_argument('--limit',type=int)
 a.add_argument('--scope',choices=['questions','references'],default='questions');args=a.parse_args()
 SCOPE=args.scope
 if SCOPE=='references':
  OUT=P/os.environ.get('GEOLENS_REFERENCE_OUTPUT','results/references')
  rows=read_manifest(ROOT/os.environ.get('GEOLENS_REFERENCE_MANIFEST','reference_manifest.jsonl'),ROOT,SCOPE)
  if args.phase=='ocr':raise SystemExit('reference preprocessing excludes OCR, depth, DEM, and VLM')
  phases=['sam','det','semantic','features'] if args.phase=='all' else [args.phase]
 else:
  OUT=P/os.environ.get('GEOLENS_OUTPUT','results/pilot')
  rows=read_manifest(ROOT/os.environ.get('GEOLENS_MANIFEST','pilot25.jsonl'),ROOT,SCOPE)
  phases=['sam','det','semantic','ocr','features'] if args.phase=='all' else [args.phase]
 rows=rows[:args.limit] if args.limit else rows
 failed=False
 for phase in phases:
  log(event='phase_start',phase=phase,scope=SCOPE,count=len(rows))
  try:globals()[phase](rows)
  except Exception as e:failed=True;log(phase=phase,event='phase_failed',error=repr(e));traceback.print_exc()
  gc.collect();log(event='phase_end',phase=phase,scope=SCOPE)
 required={'sam':['sam_instances.json','sam_masks.npz'],'det':['detections.json'],'semantic':['semantic.json','semantic.png'],'ocr':['ocr.json'],'features':['features.json','features.npz','semantic_fallback.json','semantic_fallback.png']}
 for phase in phases:
  missing=[]
  for r in rows:
   d=loc(r)
   ok=all((d/n).is_file() for n in required[phase])
   if ok and phase in ('sam','semantic','ocr'):
    ok=cached_visual(r,phase,required[phase])
   if ok and phase=='det':
    data=json.loads((d/'detections.json').read_text())
    ok=data.get('prompt_version')==LABELS_VERSION and data.get('source_sha256')==r['sha256']
   if ok and phase=='features':
    data=json.loads((d/'features.json').read_text())
    ok=all(data.get(k)==v for k,v in dependencies(r,d).items())
   if not ok:missing.append(r['group_id'])
  if missing:failed=True;log(phase=phase,scope=SCOPE,missing_or_stale=missing)
 raise SystemExit(1 if failed else 0)
