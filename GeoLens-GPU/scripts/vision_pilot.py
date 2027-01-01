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
ROWS=[json.loads(x) for x in (P/'data'/os.environ.get('GEOLENS_MANIFEST','pilot25.jsonl')).read_text().splitlines()]
MODELS={
 'sam':('facebook/sam2.1-hiera-tiny','de431c4043854a71d8101e17995dfe596bf101a5'),
 'det':('IDEA-Research/grounding-dino-tiny','a2bb814dd30d776dcf7e30523b00659f4f141c71'),
 'semantic':('nvidia/segformer-b0-finetuned-ade-512-512','489d5cd81a0b59fab9b7ea758d3548ebe99677da'),
 'features':('facebook/dinov2-small','ed25f3a31f01632728cabb09d1542f84ab7b0056')
}
LABELS=['tree','conifer tree','palm tree','building','house','roof','window','door','street sign','traffic sign','utility pole','power line','car','bus','truck','bicycle','person','mountain','hill','cliff','sea','lake','river','grass','field','fence','bridge','street light','road','sidewalk','railway','rock','beach','boat','stairs','road marking']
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
def im(row):return Image.open(ROOT/row['image_path']).convert('RGB')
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
def write_sam(d,ms,scores,w,h,secs,reuse=False):
 ms=np.asarray(ms,bool)
 if len(ms)==0:ms=np.empty((0,h,w),bool)
 if ms.shape[1:]!=(h,w):raise ValueError(f'mask dimensions {ms.shape}, {(h,w)}')
 if len(scores)!=len(ms):raise ValueError('score count')
 rec=[]
 for i,(m,s) in enumerate(zip(ms,scores)):
  rec.append({'instance_id':f'mask_{i:03d}','bbox':bbox(m),'area_pixels':int(m.sum()),'area_fraction':float(m.mean()),'predicted_iou':float(s),'score_type':'SAM2 predicted IoU; not measured ground-truth IoU','mask_index':i})
 np.savez_compressed(d/'sam_masks.npz',masks=np.packbits(ms,axis=-1),width=w,height=h,scores=np.asarray(scores,dtype=np.float32))
 write(d/'sam_instances.json',{**stamp('sam'),'points_per_crop':GRID,'points_per_batch':BATCH,'predicted_iou_threshold':IOU,'stability_score_threshold':STABILITY,'width':w,'height':h,'instances':rec,'note':'Class-agnostic proposals; not exhaustive and not human-verified.'})
 timing(d,'sam',secs,count=len(rec),benchmark_reused=reuse)
 return len(rec)
def sam(rows):
 for r in rows:
  f=loc(r)/'sam_instances.json'
  if f.exists():
   previous=json.loads(f.read_text())
   params={'points_per_crop':GRID,'points_per_batch':BATCH,'predicted_iou_threshold':IOU,'stability_score_threshold':STABILITY}
   # Batch size is computational only; allow OOM fallback without changing other settings.
   params.pop('points_per_batch')
   if any(previous.get(k)!=v for k,v in params.items()):raise RuntimeError('Existing SAM output config differs; use a clean results directory for a new grid/threshold experiment.')
 wanted=[r for r in rows if not (loc(r)/'sam_instances.json').exists() or not (loc(r)/'sam_masks.npz').exists()]
 if not wanted:return
 m,rev=MODELS['sam'];t=now();g=pipeline('mask-generation',model=m,revision=rev,device=0 if DEVICE=='cuda' else -1);log(phase='sam',model_load_s=now()-t)
 for r in wanted:
  d=loc(r);image=im(r);t=now()
  try:
   with torch.inference_mode():a=g(image,points_per_crop=GRID,points_per_batch=BATCH,pred_iou_thresh=IOU,stability_score_thresh=STABILITY,crops_n_layers=0)
   if DEVICE=='cuda':torch.cuda.synchronize()
   sec=now()-t;ms=np.stack(a['masks']) if len(a['masks']) else np.empty((0,image.height,image.width),bool)
   n=write_sam(d,ms,a['scores'],image.width,image.height,sec)
   log(phase='sam',group_id=r['group_id'],seconds=sec,count=n,peak_rss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1));del a,ms;gc.collect()
  except Exception as e:log(phase='sam',group_id=r['group_id'],error=repr(e));traceback.print_exc()
 del g;gc.collect()
def det(rows):
 wanted=[r for r in rows if not (loc(r)/'detections.json').exists()]
 if not wanted:return
 m,rev=MODELS['det'];t=now()
 processor=AutoProcessor.from_pretrained(m,revision=rev)
 model=AutoModelForZeroShotObjectDetection.from_pretrained(m,revision=rev,use_safetensors=True).to(DEVICE).eval()
 log(phase='det',model_load_s=now()-t)
 for r in wanted:
  d=loc(r);image=im(r);t=now()
  try:
   inputs=processor(images=image,text=[LABELS],return_tensors='pt').to(DEVICE)
   with torch.inference_mode():out=model(**inputs)
   res=processor.post_process_grounded_object_detection(out,input_ids=inputs.input_ids,threshold=.25,text_threshold=.25,target_sizes=[(image.height,image.width)])[0]
   dets=[]
   labels=res.get('text_labels',res.get('labels',[]))
   for i,(b,s,l) in enumerate(zip(res['boxes'],res['scores'],labels)):
    bb=[float(b[0]),float(b[1]),float(b[2]),float(b[3])]
    bb=[max(0,min(image.width,bb[0])),max(0,min(image.height,bb[1])),max(0,min(image.width,bb[2])),max(0,min(image.height,bb[3]))]
    if bb[2]>bb[0] and bb[3]>bb[1]:dets.append({'detection_id':f'det_{i:04d}','label':str(l),'bbox':bb,'score':float(s),'score_type':'Grounding DINO text-box score; not geography probability'})
   if DEVICE=='cuda':torch.cuda.synchronize()
   sec=now()-t;write(d/'detections.json',{**stamp('det'),'prompt_labels':LABELS,'box_threshold':.25,'text_threshold':.25,'detections':dets})
   timing(d,'det',sec,count=len(dets));log(phase='det',group_id=r['group_id'],seconds=sec,count=len(dets))
   del out,res,inputs;gc.collect()
  except Exception as e:log(phase='det',group_id=r['group_id'],error=repr(e));traceback.print_exc()
 del model,processor;gc.collect()
def semantic(rows):
 wanted=[r for r in rows if not (loc(r)/'semantic.json').exists()]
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
   Image.fromarray(res.astype(np.uint8)).save(d/'semantic.png')
   counts=collections.Counter(res.ravel().tolist());classes=[{'class_id':k,'class_name':labels.get(k,str(k)),'pixels':int(v),'fraction':float(v/res.size)} for k,v in counts.most_common()]
   if DEVICE=='cuda':torch.cuda.synchronize()
   sec=now()-t;write(d/'semantic.json',{**stamp('semantic'),'preprocess':preprocess,'mapping':labels,'observed_classes':classes,'note':'ADE20K semantic classes, shifted by +1 (0 reserved for unlabelled); not instances.'})
   timing(d,'semantic',sec,classes=len(classes));log(phase='semantic',group_id=r['group_id'],seconds=sec,count=len(classes))
   del a,res,inputs;gc.collect()
  except Exception as e:log(phase='semantic',group_id=r['group_id'],error=repr(e));traceback.print_exc()
 del model,proc;gc.collect()
def ocr(rows):
 wanted=[r for r in rows if not (loc(r)/'ocr.json').exists()]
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
   sec=now()-t;write(d/'ocr.json',{'model':'RapidOCR ONNXRuntime 1.4.4 bundled detection / recognition models','language_scope':'default Chinese/English-oriented, other scripts not guaranteed','items':items,'note':'Actual output; do not expose location-bearing words before answer.'})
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
   if iou>=.32 and (best is None or iou*d0['score']>best[0]*best[1]['score']):best=(iou,d0)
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
 image=Image.fromarray(crop);image.thumbnail((224,224),Image.Resampling.BICUBIC)
 canvas=Image.new('RGB',(224,224),(124,116,104));canvas.paste(image,((224-image.width)//2,(224-image.height)//2))
 a=np.asarray(canvas,dtype=np.float32)/255
 a=(a-np.array([.485,.456,.406],np.float32))/np.array([.229,.224,.225],np.float32)
 return np.moveaxis(a,-1,0)
def read_masks(d):
 z=np.load(d/'sam_masks.npz');return np.unpackbits(z['masks'],axis=-1,count=int(z['width'])).astype(bool)
def features(rows):
 wanted=[r for r in rows if (loc(r)/'sam_masks.npz').exists() and not (loc(r)/'features.json').exists()]
 if not wanted:return
 m,rev=MODELS['features'];t=now();model=AutoModel.from_pretrained(m,revision=rev,use_safetensors=True).to(DEVICE).eval();log(phase='features',model_load_s=now()-t)
 for r in wanted:
  d=loc(r);t=now()
  try:
   ms=read_masks(d);rgb=np.asarray(im(r));records=merged(r,ms)
   eligible=[];inputs=[]
   for i,(rec,mask) in enumerate(zip(records,ms)):
    x1,y1,x2,y2=rec['bbox'];rec['feature_status']='too_small'
    if min(x2-x1,y2-y1)<9 or rec['area_pixels']<64:continue
    box=cropbox(mask,rec['bbox']);rec['crop_bbox']=box;rec['feature_status']='embedded';eligible.append(i);inputs.append(masked_input(rgb,mask,box))
   embeds=[]
   for i in range(0,len(inputs),8):
    x=torch.from_numpy(np.stack(inputs[i:i+8])).to(DEVICE)
    with torch.inference_mode():v=model(pixel_values=x).last_hidden_state[:,0,:];v=torch.nn.functional.normalize(v,p=2,dim=1)
    embeds.append(v.cpu().numpy().astype(np.float32))
   a=np.concatenate(embeds,axis=0) if embeds else np.empty((0,model.config.hidden_size),np.float32)
   np.savez_compressed(d/'features.npz',descriptors=a,instance_indices=np.array(eligible,np.int32))
   sec=now()-t;write(d/'features.json',{**stamp('features'),'preprocess':'masked instance RGB crop with neutral gray background, proportional 224x224 letterbox, ImageNet mean/std; CLS token L2-normalized','dimension':int(model.config.hidden_size),'instances':records})
   timing(d,'features',sec,count=len(eligible));log(phase='features',group_id=r['group_id'],seconds=sec,count=len(eligible));del ms,inputs,a,embeds;gc.collect()
  except Exception as e:log(phase='features',group_id=r['group_id'],error=repr(e));traceback.print_exc()
 del model;gc.collect()
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--phase',choices=['sam','det','semantic','ocr','features','all'],required=True);a.add_argument('--limit',type=int);args=a.parse_args()
 rows=ROWS[:args.limit] if args.limit else ROWS
 failed=False
 for phase in (['sam','det','semantic','ocr','features'] if args.phase=='all' else [args.phase]):
  log(event='phase_start',phase=phase,count=len(rows))
  try:globals()[phase](rows)
  except Exception as e:failed=True;log(phase=phase,event='phase_failed',error=repr(e));traceback.print_exc()
  gc.collect();log(event='phase_end',phase=phase)

 required={'sam':['sam_instances.json','sam_masks.npz'],'det':['detections.json'],'semantic':['semantic.json','semantic.png'],'ocr':['ocr.json'],'features':['features.json','features.npz']}
 for phase in (required if args.phase=='all' else [args.phase]):
  missing=[r['group_id'] for r in rows if not all((loc(r)/n).is_file() for n in required[phase])]
  if missing:failed=True;log(phase=phase,missing=missing)
 raise SystemExit(1 if failed else 0)
