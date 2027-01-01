"""Convert V3 GPU outputs plus explicitly identified editorial overlays.
No model execution. All geometry and reference matching use transferred actual artifacts.
Raw VLM drafts stay private; only screened display text and measured metadata are exported.
Reference crops are reconstructed pixel-exactly from independent original reference photos on installation.
"""
import argparse, hashlib, json, shutil, tempfile, zipfile
from pathlib import Path
from functools import lru_cache
import os
import numpy as np
import cv2
from PIL import Image
from dataset_lib import validate_manifest, FILES, require
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.app.core.v3_policy import *
from v3_curation import apply_override

CN={'urban':'城市','rural':'乡村','architecture':'建筑','mountain':'山地','coastal':'沿海',
    'sky':'天空','building':'建筑','house':'房屋','building house':'房屋／建筑','road':'道路','tree':'树木','car':'汽车','person':'行人','ship':'船舶','sea':'海面','water':'水体','mountain':'山体','rock':'岩石','grass':'草地','field':'田地','wall':'墙体','window':'窗户','roof':'屋顶','door':'门','fence':'围栏','earth':'裸土','sidewalk':'人行道','bus':'公交车','boat':'船只','railway':'铁路','power line':'电线','utility pole':'电杆','mountain hill':'山体／山丘'}
def rd(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def wr(p,v):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf-8')
def credit(r):return {'author':r['author'],'license':r['license'],'license_url':r['license_url']}
def source(r):return {**credit(r),'source_url':r['source_page'],'processing':r.get('image_processing','WebP derivative; original license retained.'),'source_title':r['file_title'],'sha256':r['sha256']}
def img(r,path):return {'path':path,'width':r['width'],'height':r['height']}
def name(label):return CN.get(label,label or '未识别区域')
def conflict(a):
 l=(a.get('label') or '').lower().strip();sem=(a.get('semantic_majority') or '').lower().strip()
 if a.get('label_source')!='Grounding DINO box overlap' or a.get('semantic_purity',0)<.95:return False
 return ((sem=='sky' and l!='sky') or (sem in ('sea','water','road','earth','grass','field') and sem not in l.split() and a.get('area_fraction',0)>=.03))
def geom(mask,box):
 x,y,x2,y2=map(int,box);crop=np.asarray(mask[y:y2,x:x2],np.uint8);flat=crop.ravel();changes=np.flatnonzero(np.diff(np.r_[0,flat,0])!=0)
 runs=np.column_stack((changes[::2],changes[1::2]-changes[::2])).ravel().astype(int).tolist()
 contours,_=cv2.findContours(crop,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
 polys=[]
 for c in sorted(contours,key=cv2.contourArea,reverse=True)[:24]:
  poly=cv2.approxPolyDP(c,.9,True).reshape(-1,2)
  if len(poly)>=3 and cv2.contourArea(poly.astype(np.float32))>0:
   polys.append((poly+np.array([x,y])).tolist())
 return {'geometry_type':'bbox','bbox':[x,y,x2,y2],'mask_runs':runs,'polygons':polys,'area_pixels':int(crop.sum())}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def checked_image(src,r):
 p=(src/'data'/r['image_path']).resolve()
 require(p.is_relative_to((src/'data').resolve()) and p.is_file() and sha(p)==r['sha256'],'source image path/hash mismatch')
 with Image.open(p) as im:require(im.size==(r['width'],r['height']) and not im.getexif(),'source image dimensions/EXIF mismatch')
 return p
def prepare(src,out,mode='all',expected=None,editorial_root=None,terrain_root=None,only=None,curation_overrides=None):
 rows=list(map(json.loads,(src/'data'/('manifest.jsonl' if mode=='all' else 'pilot25.jsonl')).read_text().splitlines()))
 refs=list(map(json.loads,(src/'data/reference_manifest.jsonl').read_text().splitlines()))
 require(len(rows)==(expected if expected is not None else 200 if mode=='all' else 25),'unexpected question count')
 require(len(refs)==242 or expected is not None,'unexpected reference count')
 require(all(r['role']=='question_candidate' for r in rows) and all(r['role']=='reference_candidate' and r.get('question_import','never')=='never' for r in refs),'invalid question/reference role')
 if only:rows=[r for r in rows if r['group_id'] in only];require(len(rows)==len(only),'requested QA subset contains unknown IDs')
 allrows=rows+refs
 require(len({r['group_id'] for r in allrows})==len(allrows) and len({r['sha256'] for r in allrows})==len(allrows),'duplicate question/reference')
 by={r['group_id']:r for r in rows};rb={r['group_id']:r for r in refs}
 root=src/'results'/('v3_all' if mode=='all' else 'v3_pilot');refroot=src/'results/v3_references'
 for r in allrows:checked_image(src,r)
 features={k:{a['instance_id']:a for a in rd(root/k/'features.json')['regions']} for k in by}
 ref_features={}
 for k,r in rb.items():
  f=rd(refroot/k/'features.json')
  require(f['source_sha256']==r['sha256'] and f['feature_scope']=='references' and f['region_schema_version']==3,'invalid reference features')
  ref_features[k]={a['instance_id']:a for a in f['regions']}
 overrides=rd(curation_overrides) if curation_overrides else {};require(set(overrides)<=set(by) or only,'unknown curation question')
 markers=rd(src/'prompts/verified_unique_markers.json')['entries'];terms=rd(src/'prompts/country_name_review_terms.json')['terms']
 require(sha(src/'prompts/GeoLens-V3.0.md')==PROMPT_SHA256,'prompt hash mismatch')
 out.mkdir(parents=True,exist_ok=False);(out/'questions').mkdir();(out/'reference_sources/images').mkdir(parents=True)
 for r in refs:shutil.copyfile(checked_image(src,r),out/'reference_sources/images'/f"{r['group_id']}.webp")
 (out/'reference_sources/manifest.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in refs),encoding='utf-8')
 archives=[];crop_index={};text_totals=__import__('collections').Counter()
 palette=lambda i: '#%06x'%((i*2654435761)&0xffffff)
 all_conflicts=0
 with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
  crop_cache=Path(tmp)/'cache';crop_cache.mkdir()
  @lru_cache(maxsize=32)
  def ref_image(ref):
   with Image.open(checked_image(src,rb[ref])) as im:return im.convert('RGB')
  @lru_cache(maxsize=24)
  def ref_masks(ref):
   with np.load(refroot/ref/'sam_masks.npz',allow_pickle=False) as obj:return obj['masks']
  @lru_cache(maxsize=24)
  def ref_sem(ref):
   with Image.open(refroot/ref/'semantic_fallback.png') as im:return np.asarray(im).copy()
  for r in rows:
   q=r['group_id'];qid='v3_'+q[4:];d=root/q;td=terrain_root/q if terrain_root else d;p=Path(tmp)/qid;p.mkdir()
   editorial=not (d/'explanations.json').is_file()
   text_dir=editorial_root/q if editorial and editorial_root else d
   w,h=r['width'],r['height'];image_path=src/'data'/r['image_path'];assert hashlib.sha256(image_path.read_bytes()).hexdigest()==r['sha256']
   shutil.copyfile(image_path,p/'image.webp')
   for folder in ('annotations','knowledge','matching/references','terrain'):(p/folder).mkdir(parents=True)
   sam=rd(d/'sam_instances.json');seg=rd(d/'semantic.json');det=rd(d/'detections.json');ocr=rd(d/'ocr.json');sems=rd(d/'semantic_fallback.json')
   masks=np.unpackbits(np.load(d/'sam_masks.npz')['masks'],axis=-1,count=w).astype(bool)
   semids=np.asarray(Image.open(d/'semantic_fallback.png'))
   exp=rd(text_dir/'explanations.json');match=rd(d/'matching.json');mby={x['source_instance_id']:x for x in match['matches']}
   if editorial:
    require(q in {f'raw_{i:04d}' for i in range(255,263)} and bool(editorial_root) and exp.get('text_status')=='editorial_complete','unexpected missing GPU text or unapproved editorial overlay')
    require(exp['counts']['vlm_valid']==0 and exp['counts']['template_only']==len(exp['features']) and len(exp['missing_vlm_ids'])==exp['counts']['vlm_expected'] and all(x['text_source'] in {'curated_evidence','deterministic_evidence_template'} and not x.get('unique_marker_verified') for x in exp['features']),'editorial provenance inconsistent')
   else:
    require(exp.get('text_status')=='complete_drafts' and not exp.get('missing_vlm_ids'),'incomplete VLM draft batch')
    require(exp['counts']['vlm_valid']==sum(x['text_source']=='vlm_visual_draft' for x in exp['features']) and all(x['text_source'] in {'vlm_visual_draft','deterministic_evidence_template'} for x in exp['features']),'GPU text provenance mismatch')
   text_totals.update(vlm_expected=exp['counts']['vlm_expected'],vlm_valid=exp['counts']['vlm_valid'],editorial_questions=int(editorial),gpu_questions=int(not editorial))
   text_totals.update(x['text_source'] for x in exp['features'])
   require(exp['prompt_sha256']==PROMPT_SHA256 and exp['prompt_version']==PROMPT_VERSION,'explanation prompt mismatch')
   require(rd(d/'features.json')['source_sha256']==r['sha256'] and rd(d/'features.json')['feature_scope']=='questions','question feature image hash/scope mismatch')
   require(set(mby)==set(features[q]) and {x['id'] for x in exp['features']}==set(features[q]),'incomplete V3 feature coverage')
   targets=[];knowledge=[];instances=[];semregions=[];matches=[];referenced={};detlinks={};conflicts=0
   for x in exp['features']:
    ev=x['evidence'];tid=x['id'];typ=ev['type'];is_inst=typ=='instance_proposal'
    f=features[q][tid]
    mask=masks[f['mask_index']] if is_inst else semids==int(f['region_id'])
    g=geom(mask,ev['bbox']);require(g['area_pixels']==ev['area_pixels']==f['area_pixels'] and ev['bbox']==f['bbox'] and g['mask_runs'],'actual target geometry/evidence mismatch')
    actual=ev.get('label') or ev.get('semantic_majority') or '未识别区域'
    bad=conflict(ev);conflicts+=int(bad)
    label=ev.get('semantic_majority') if bad and ev.get('area_fraction',0)>=.03 else '待核验区域' if bad else actual
    label=name(label)
    if lexical_flags(label,terms):label='待核验区域'
    kid='clue_'+tid
    attrs={'区域面积':f"{ev['area_pixels']:,} px · {ev['area_fraction']*100:.2f}%"}
    if ev.get('predicted_iou') is not None: attrs['SAM2 预测 IoU']=round(ev['predicted_iou'],3)
    if ev.get('semantic_majority'):attrs['语义多数类']=name(ev['semantic_majority']);attrs['语义一致比例']=f"{ev['semantic_purity']*100:.1f}%"
    if ev.get('recognition_score') is not None:attrs['Grounding DINO 框分数']=round(ev['recognition_score'],3)
    if bad:attrs['候选冲突']=f"检测框：{name(actual)}；语义区域：{name(ev['semantic_majority'])}"
    methods=['SAM2.1','SegFormer'] if is_inst else ['SegFormer','连通区域']
    if ev.get('recognition_score') is not None:methods.append('Grounding DINO')
    category=str(x['category_id']).zfill(2)
    proof=next((a for a in markers if marker_valid(a,group_id=q,image_sha256=r['sha256'],target_id=tid,category_id=category)),None)
    game_hint=safe_game_text(x.get('game_hint'),category_id=category,country_terms=terms,extra_flags=x.get('text_quality_flags',[]),direct_terms=[a['recognized_text'] for a in ocr['items'] if len(a.get('recognized_text','').strip())>=3])
    if bad:game_hint=NO_INFORMATION
    target={'target_id':tid,**g,'inspect_available':True,'match_available':False,'knowledge_id':kid,'priority':80 if is_inst else 10,'region_type':f['region_type'],'match_status':mby[tid].get('status','unavailable')}
    methods=methods+(['Qwen3-VL 4B'] if x['text_source']=='vlm_visual_draft' and not bad else [])
    analysis=[str(v) for v in x.get('technical_analysis',[]) if isinstance(v,str)] or [f"{k}：{v}" for k,v in attrs.items() if k!='候选冲突']
    clue={'knowledge_id':kid,'category':'landform','category_id':category,'label':label,'title':label,'description':game_hint,'game_hint':game_hint,'professional_attributes':attrs,'uncertainty':'视觉模型输出，不能独立确定地点。','methods':methods,'related_methods':methods,'knowledge_source':'Qwen3-VL 真实草稿经保守筛查' if x['text_source']=='vlm_visual_draft' else '视觉证据整理（非VLM）','review_status':'待人工逐项核验','score':ev.get('predicted_iou'),'score_type':'SAM2 预测 IoU（非真实标注精度）' if is_inst else '语义连通区域（无独立实例分数）','technical_analysis':analysis,'region_type':f['region_type'],'prompt_version':PROMPT_VERSION,'prompt_sha256':PROMPT_SHA256,'unique_marker_verified':bool(proof and not bad),'text_source':x['text_source'],'status':x['status'],'review_only':{'verified_marker_record':proof} if proof else {}}
    if clue['unique_marker_verified']:clue['reward_text']=REWARD
    knowledge.append(clue)
    if is_inst:
     instances.append({'instance_id':tid,'target_id':tid,'class_name':label,'bbox':g['bbox'],'mask_runs':g['mask_runs'],'area_pixels':g['area_pixels'],'polygons':g['polygons'],'mask_format':'rle','image_width':w,'image_height':h,'score':ev['predicted_iou'],'model_name':sam['model'],'model_version':sam['revision']})
     detid=features[q][tid].get('detection_id')
     if detid and not bad:detlinks.setdefault(detid,tid)
    else:semregions.append({'target_id':tid,'class_id':int(next(z["semantic_class_id"] for z in sems["regions"] if z["region_id"]==f["region_id"]))})
    mm=mby[tid];ref=mm.get('reference_group_id');rf=ref_features.get(ref,{}).get(mm.get('reference_instance_id'))
    if ref in rb and rf and not bad and not conflict(rf) and mm.get('similarity_score') is not None:
     rr=rb[ref];rdest=refroot/ref
     box=rf['crop_bbox'];x0,y0,x1,y1=map(int,box);require(0<=x0<x1<=rr['width'] and 0<=y0<y1<=rr['height'],'invalid reference crop')
     cropid='ref_'+hashlib.sha256((rr['sha256']+str(box)).encode()).hexdigest()[:24]
     rp=f'matching/references/{cropid}.webp'
     cached=crop_cache/f'{cropid}.webp'
     if not cached.exists():
      crop=ref_image(ref).crop(tuple(box));pixel_sha=hashlib.sha256(crop.tobytes()).hexdigest();crop.save(cached,format='WEBP',lossless=True,method=0)
      with Image.open(cached) as im:require(hashlib.sha256(im.convert('RGB').tobytes()).hexdigest()==pixel_sha,'lossless crop decode mismatch')
      crop_index[cropid]={'pixel_sha256':pixel_sha,'width':x1-x0,'height':y1-y0,'source_group_id':ref,'bbox':box}
     if not (p/rp).exists():os.link(cached,p/rp)
     referenced[ref]=rp;rt=rf['region_type']
     if rt=='sam_instance':
      rm=np.unpackbits(ref_masks(ref)[rf['mask_index']],axis=-1,count=rr['width']).astype(bool)
     elif rt=='semantic_connected_component_not_instance':
      rm=ref_sem(ref)==int(rf['region_id'])
     else:
      rm=np.zeros((rr['height'],rr['width']),bool);a,b,c,d2=rf['bbox'];rm[b:d2,a:c]=True
     a,b,c,d2=rf['bbox'];rg=geom(rm[y0:y1,x0:x1],[a-x0,b-y0,c-x0,d2-y0])
     require(rg['area_pixels']==int(rm.sum()),'reference mask lost in crop')
     verified=mm.get('geometric_verification') is True
     require(mm.get('source_bbox',f['bbox'])==f['bbox'] and mm.get('reference_bbox',rf['bbox'])==rf['bbox'],'matching geometry source metadata mismatch')
     if verified:require(mm['inlier_count']>=8 and mm['inlier_ratio']>=.35 and mm['source_hull_fraction']>=.035 and mm['reference_hull_fraction']>=.035 and mm['reprojection_median_px']<=3,'claimed geometric verification failed V3 thresholds')
     rk=[[a-x0,b-y0] for a,b in mm.get('reference_keypoints',[])] if verified else []
     mid='match_'+tid;target.update(match_available=True,match_id=mid)
     explanation=safe_game_text(x.get('match_explanation'),category_id=category,country_terms=terms,extra_flags=x.get('text_quality_flags',[]))
     matches.append({'match_id':mid,'source_target_id':tid,'reference_image_id':cropid,'reference_image':{'path':rp,'width':x1-x0,'height':y1-y0,'image_credit':credit(rr)},'source_target_geometry':g,'reference_target_geometry':rg,'source_keypoints':mm.get('source_keypoints',[]) if verified else [],'reference_keypoints':rk,'matches':mm.get('matches',[]) if verified else [],'similarity_score':mm['similarity_score'],'similarity_metric':'DINOv2 实测余弦相似度','local_match_count':mm.get('local_match_count',0),'inlier_count':mm.get('inlier_count',0),'inlier_ratio':mm.get('inlier_ratio',0),'geometric_verification':verified,'matching_method':'DINOv2 + SIFT / RANSAC','model_name':'DINOv2-small','model_version':match['feature_revision'],'data_mode':'model_inference','match_explanation':explanation,'matching_status':mm['status'],'source_region_type':f['region_type'],'reference_region_type':rt,'reference_feature_category':mm.get('reference_feature_category'),'reference_is_crop':True,'geometry_caveat':MATCH_CAVEAT,'source_hull_fraction':mm.get('source_hull_fraction'),'reference_hull_fraction':mm.get('reference_hull_fraction'),'reprojection_median_px':mm.get('reprojection_median_px'),'review_only':{'reference_source':source(rr),'crop_bbox':box}})
    elif ref:target['match_status']='withheld_candidate_conflict'
    targets.append(target)
   group_overrides=overrides.get(q,{})
   require(set(group_overrides)<=set(features[q]),'unknown curation target')
   clue_by={v['knowledge_id'][5:]:v for v in knowledge};match_by={v['source_target_id']:v for v in matches}
   ocr_terms=[a['recognized_text'] for a in ocr['items'] if len(a.get('recognized_text','').strip())>=3]
   for tid,override in group_overrides.items():
    apply_override(clue_by[tid],match_by.get(tid),override,terms,ocr_terms)
   text_totals.update(curated_display_overrides=len(group_overrides))
   # Keep real raw box annotations even when not linked to an instance.
   detection_rows=[{'detection_id':a['detection_id'],'target_id':detlinks.get(a['detection_id']),'class_id':0,'class_name':name(a['label']),'bbox':a['bbox'],'score':a['score'],'score_type':'Grounding DINO text-box score','model_name':det['model'],'model_version':det['revision'],'interactive':bool(detlinks.get(a['detection_id']))} for a in det['detections']]
   orows=[]
   for a in ocr['items']:
    poly=[[float(min(w-1,max(0,x))),float(min(h-1,max(0,y)))] for x,y in a['polygon']]
    if len(poly)<3 or cv2.contourArea(np.asarray(poly,dtype=np.float32))<=0 or not a['recognized_text'].strip():continue
    orows.append({'ocr_id':a['ocr_id'],'target_id':None,'polygon':poly,'recognized_text':a['recognized_text'],'language':'未独立识别','translation':'仅复盘原始 OCR，未经翻译核验','detection_score':None,'recognition_score':a['score'],'language_score':None,'model_name':'RapidOCR','model_version':'1.4.4'})
   semarr=np.asarray(Image.open(d/'semantic.png'));shutil.copyfile(d/'semantic.png',p/FILES['semantic'])
   classes=[{'class_id':int(k),'class_name':name(v.strip()),'color':palette(int(k))} for k,v in seg['mapping'].items()]
   classes.insert(0,{'class_id':0,'class_name':'未标注','color':'#000000'})
   col=np.zeros((256,4),np.uint8)
   for c in classes:
    k=c['class_id'];rgb=bytes.fromhex(c['color'][1:]);col[k]=[*rgb,95 if k else 0]
   Image.fromarray(col[semarr],mode='RGBA').save(p/'annotations/semantic_overlay.png')
   wr(p/FILES['semantic_classes'],{'segmentation_id':'semantic','mask':FILES['semantic'],'mask_format':'indexed_png','image_width':w,'image_height':h,'classes':classes,'interactive_regions':semregions,'model_name':seg['model'],'model_version':seg['revision'],'overlay_path':'annotations/semantic_overlay.png'})
   for key,obj in [('detections',detection_rows),('instances',instances),('ocr',orows),('classification',[]),('knowledge',knowledge),('matching',matches)]:wr(p/FILES[key],obj)
   scales=[]
   for scale,meta,arr in [('regional','terrain_15km.json','terrain_15km.npz'),('local','terrain.json','terrain_local.npz')]:
    m=rd(td/meta);z=np.load(td/arr);height=z['height_m'].astype('<f4');height[~z['valid']]=np.nan;path=f'terrain/{scale}.f32';height.tofile(p/path)
    scales.append({'terrain_id':'terrain_'+scale,'scale_id':scale,'width':m['width'],'height':m['height'],'extent_width_m':m['extent_m'],'extent_height_m':m['extent_m'],'resolution_m':m['grid_spacing_m'],'elevation_min':float(np.nanmin(height)),'elevation_max':float(np.nanmax(height)),'elevation_unit':'m','heightmap_format':'float32_le','heightmap_resource':path,'nodata_value':None,'mesh_parameters':{'valid_fraction':m['valid_fraction']},'color_mapping':{},'vertical_exaggeration':1,'local_coordinate_system':'local_xyz','source_resolution_m':m['horizontal_source_res_m']})
   depth=rd(d/'photo_depth.json');shutil.copyfile(d/'photo_scene.glb',p/'terrain/photo.glb')
   wr(p/FILES['terrain'],{'scales':scales,'photo_mesh':{'resource':'terrain/photo.glb','vertices':depth['vertices'],'triangles':depth['triangles'],'note':'单目相对深度，可见面近似网格；不能重建背面或测量实际尺寸。'}})
   review=rd(text_dir/'answer_review.json');actual=review['actual_summary'];actual_matches=len(matches)
   tech=[{'tech':'SAM2.1 实例分割','effect':f"{len(instances)} 个候选掩膜，覆盖 {sems['instance_union_fraction']*100:.1f}% 画面"},{'tech':'SegFormer 语义分割','effect':f"{len(seg['observed_classes'])} 类，语义补充后可选覆盖 {sems['selectable_union_fraction']*100:.1f}%"},{'tech':'Grounding DINO 目标检测','effect':f"{len(detection_rows)} 个真实候选框；{conflicts} 个候选冲突保守处理"},{'tech':'RapidOCR','effect':f"{len(orows)} 个识别文本区域"},{'tech':'DINOv2 + SIFT/RANSAC','effect':f"{actual_matches} 个可展示视觉相似候选，{sum(x['geometric_verification'] for x in matches)} 个通过几何验证；不构造连线"},{'tech':'Qwen3-VL','effect':f"{exp['counts']['vlm_valid']}/{exp['counts']['vlm_expected']} 条真实草稿解析成功；自动筛除部分冲突"},{'tech':'Depth Anything V2','effect':f"{depth['vertices']:,} 顶点、{depth['triangles']:,} 三角面，仅相对深度"},{'tech':'Copernicus DSM','effect':f"15 × 15 km，约90 m 网格，{scales[0]['mesh_parameters']['valid_fraction']*100:.1f}% 有效覆盖"}]
   # Raw model answers remain private; published review uses actual source text
   # plus measured effects. Editorial answer text is explicitly curated evidence.
   source_caption=(r.get('source_description') or r['file_title'])
   caption=review['review_variants']['short'] if editorial else '公开图片来源：'+source_caption
   published_review=review['review_variants'] if editorial else {'short':caption+'。图像线索只能支持候选，不能独立核实地理位置。','detailed':'；'.join(x['tech']+'：'+x['effect'] for x in tech)+'。'+caption}
   if editorial:require(review.get('variant_source')=='curated_evidence' and review.get('visibility')=='after_answer_only','editorial review provenance mismatch')
   wr(p/FILES['answer'],{'latitude':r['latitude'],'longitude':r['longitude'],'label':(r['source_description'] or r['file_title'])[:130],'explanation':caption+'（公开来源标注，未现场核验。）','location_provenance':r['coordinate_reliability'],'technical_effects':tech,'review_variants':published_review})
   wr(p/FILES['sources'],{'data_provenance':'model_inference','image':source(r),'references':[source(rb[k]) for k in referenced],'dem':{'source':'Copernicus DEM GLO-30/90','license':'Copernicus DEM licence / see source terms','generation':'公开真实 DSM 裁剪、重采样；带有效掩膜','details':[rd(td/'terrain_15km.json'),rd(td/'terrain.json')]},'maps':{'source':'See map configuration','license':'See linked source terms','generation':'browser map layers'},'models':[{'model':x,'status':'real_model_inference'} for x in ('SAM2.1-tiny','Grounding DINO tiny','SegFormer B0','RapidOCR','DINOv2-small','Depth Anything V2 small')]+([{'model':'Qwen3-VL-4B-Instruct','status':'real_model_inference'}] if not editorial else [{'model':'Qwen3-VL-4B-Instruct','status':'not_run_editorial_evidence_used'}]),'review_status':'真实离线模型视觉证据；文本来源有区分，语义/地理未现场核验。','text_provenance':{'status':exp['text_status'],'counts':exp['counts'],'review_variant_source':'curated_evidence' if editorial else 'source_caption_and_measured_effects','curated_display_overrides':len(group_overrides),'curated_audit':[{'target_id':tid,'reason':v['reason']} for tid,v in sorted(group_overrides.items())]}})
   wr(p/'manifest.json',{'schema_version':'1.0','dataset_revision':'v3','v3_source_group_id':q,'v3_source_sha256':r['sha256'],'match_status_counts':dict(__import__('collections').Counter(t['match_status'] for t in targets)),'question_id':qid,'is_tutorial':False,'question_type':r['category'],'data_type':'model_inference','data_mode':'model_inference','image':img(r,'image.webp'),'image_credit':credit(r),'interactive_targets':targets,'terrain_available':True,'files':FILES})
   validate_manifest(p)
   archive=out/'questions'/(qid+'.zip')
   with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for f in sorted(p.rglob('*')):
     if f.is_file() and "matching/references/" not in f.relative_to(p).as_posix():z.write(f,str(f.relative_to(p.parent)))
   archives.append({'question_id':qid,'path':str(archive.relative_to(out)),'sha256':sha(archive),'source_sha256':r['sha256']})
   shutil.rmtree(p)
   all_conflicts+=conflicts;print(qid,len(targets),len(matches),conflicts,archive.stat().st_size,flush=True)
 wr(out/'bundle.json',{'dataset_revision':'v3','mode':mode,'question_count':len(rows),'reference_count':len(refs),'prompt_sha256':PROMPT_SHA256,'reference_crop_encoding':'source_pixel_derivative_v1','text_totals':dict(text_totals),'archives':archives,'reference_crops':crop_index,'reference_manifest_sha256':sha(out/'reference_sources/manifest.jsonl')})
 print('converted',len(rows),'conflict guarded',all_conflicts)
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--source',required=True,type=Path);a.add_argument('--output',type=Path,default=Path('datasets/v3'));a.add_argument('--mode',choices=['all','pilot'],default='all');a.add_argument('--editorial-root',type=Path);a.add_argument('--terrain-root',type=Path);a.add_argument('--only',nargs='+',help='QA-only subset, not installable as full bundle');a.add_argument('--curation-overrides',type=Path);v=a.parse_args();prepare(v.source,v.output,v.mode,editorial_root=v.editorial_root,terrain_root=v.terrain_root,only=v.only,curation_overrides=v.curation_overrides)
