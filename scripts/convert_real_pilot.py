"""Convert real GPU outputs into protected preview question packages; no inference.
Usage: python scripts/convert_real_pilot.py --source <extracted results archive>.
Raw model outputs remain distinct from the derived, cautiously worded display.
"""
import argparse, hashlib, json, shutil, tempfile, zipfile
from pathlib import Path
import numpy as np
import cv2
from PIL import Image
from dataset_lib import validate_manifest, FILES

CN={'urban':'城市','rural':'乡村','architecture':'建筑','mountain':'山地','coastal':'沿海',
    'sky':'天空','building':'建筑','house':'房屋','building house':'房屋／建筑','road':'道路','tree':'树木','car':'汽车','person':'行人','ship':'船舶','sea':'海面','water':'水体','mountain':'山体','rock':'岩石','grass':'草地','field':'田地','wall':'墙体','window':'窗户','roof':'屋顶','door':'门','fence':'围栏','earth':'裸土','sidewalk':'人行道','bus':'公交车','boat':'船只','railway':'铁路','power line':'电线','utility pole':'电杆','mountain hill':'山体／山丘'}
def rd(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def wr(p,v):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf-8')
def credit(r):return {'author':r['author'],'license':r['license'],'license_url':r['license_url']}
def source(r):return {**credit(r),'source_url':r['source_page'],'processing':r['image_processing'],'source_title':r['file_title'],'sha256':r['sha256']}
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
def prepare(src,out):
 rows=list(map(json.loads,(src/'data/pilot25.jsonl').read_text().splitlines()));by={r['group_id']:r for r in rows}
 root=src/'results/pilot';out.mkdir(parents=True,exist_ok=True)
 features={k:{a['instance_id']:a for a in rd(root/k/'features.json')['instances']} for k in by}
 palette=lambda i: '#%06x'%((i*2654435761)&0xffffff)
 all_conflicts=0
 with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
  for r in rows:
   q=r['group_id'];qid='pilot_'+q[4:];d=root/q;p=Path(tmp)/qid;p.mkdir()
   w,h=r['width'],r['height'];image_path=src/'data'/r['image_path'];assert hashlib.sha256(image_path.read_bytes()).hexdigest()==r['sha256']
   shutil.copyfile(image_path,p/'image.webp')
   for folder in ('annotations','knowledge','matching/references','terrain'):(p/folder).mkdir(parents=True)
   sam=rd(d/'sam_instances.json');seg=rd(d/'semantic.json');det=rd(d/'detections.json');ocr=rd(d/'ocr.json');sems=rd(d/'semantic_fallback.json')
   masks=np.unpackbits(np.load(d/'sam_masks.npz')['masks'],axis=-1,count=w).astype(bool)
   semids=np.asarray(Image.open(d/'semantic_fallback.png'))
   exp=rd(d/'explanations.json');match=rd(d/'matching.json');mby={x['source_instance_id']:x for x in match['matches']}
   targets=[];knowledge=[];instances=[];semregions=[];matches=[];referenced={};detlinks={};conflicts=0
   for x in exp['features']:
    ev=x['evidence'];tid=x['id'];typ=ev['type'];is_inst=typ=='instance_proposal'
    mask=masks[int(tid.split('_')[1])] if is_inst else semids==int(tid.split('_')[1])
    g=geom(mask,ev['bbox']);assert g['area_pixels']==ev['area_pixels'] and g['mask_runs']
    actual=ev.get('label') or ev.get('semantic_majority') or '未识别区域'
    bad=conflict(ev);conflicts+=int(bad)
    label=ev.get('semantic_majority') if bad and ev.get('area_fraction',0)>=.03 else '待核验区域' if bad else actual
    label=name(label)
    kid='clue_'+tid
    attrs={'区域面积':f"{ev['area_pixels']:,} px · {ev['area_fraction']*100:.2f}%"}
    if ev.get('predicted_iou') is not None: attrs['SAM2 预测 IoU']=round(ev['predicted_iou'],3)
    if ev.get('semantic_majority'):attrs['语义多数类']=name(ev['semantic_majority']);attrs['语义一致比例']=f"{ev['semantic_purity']*100:.1f}%"
    if ev.get('recognition_score') is not None:attrs['Grounding DINO 框分数']=round(ev['recognition_score'],3)
    if bad:attrs['候选冲突']=f"检测框：{name(actual)}；语义区域：{name(ev['semantic_majority'])}"
    methods=['SAM2.1','SegFormer'] if is_inst else ['SegFormer','连通区域']
    if ev.get('recognition_score') is not None:methods.append('Grounding DINO')
    variants=dict(x['draft_variants'])
    if bad or label=='天空':
     variants={'hint_visual':'观察选区中的天空或背景纹理。','hint_context':'与周围地物比较，不据此独立定位。','reason_visual':'区域的语义与检测候选可能不一致，应以原图选区核对。','reason_context':'该类背景线索不能单独确定地点。','uncertainty':'候选标签未经人工逐项核验。'} if bad else {'hint_visual':'观察天空的范围和云层。','hint_context':'比较与地平线的关系。','reason_visual':'语义模型将该选区判为天空。','reason_context':'天空本身不能可靠确定具体地理位置。','uncertainty':'这是视觉候选而非地理事实。'}
    else:
     # Avoid premature region reveal in pre-answer text; preserve separate source-bounded review.
     for key,val in variants.items():
      if any(k in val for k in ('北欧','东欧','西欧','南欧','日本','中国','美国','澳大利亚','英国','德国','法国','印度','瑞士','挪威','越南','悉尼','东京','巴黎')):
       variants[key]='该视觉特征可用于比较环境，但不足以确定具体地区。'
    desc=variants['reason_visual']+' '+variants['reason_context']
    target={'target_id':tid,**g,'inspect_available':True,'match_available':False,'knowledge_id':kid,'priority':80 if is_inst else 10}
    methods=methods+(['Qwen3-VL 4B'] if x['text_source']=='vlm_visual_draft' and not (bad or label=='天空') else [])
    knowledge.append({'knowledge_id':kid,'category': 'landform' if label in ('天空','水体','海面','山体') else 'building' if any(k in actual for k in ('building','house','roof','wall')) else 'plant' if actual in ('tree','grass','plant') else 'transport' if actual in ('road','car','bus','railway','ship','boat') else 'landform',
       'label':label,'title':label,'description':desc,'professional_attributes':attrs,'uncertainty':variants['uncertainty'],'methods':methods,'related_methods':methods,'knowledge_source':'真实离线推理；自动筛除候选冲突','review_status':'预览／待人工核验','score':ev.get('predicted_iou'),'score_type':'SAM2 预测 IoU（非真实标注精度）' if is_inst else '语义连通区域（无独立实例分数）','draft_variants':variants})
    if is_inst:
     instances.append({'instance_id':tid,'target_id':tid,'class_name':label,'bbox':g['bbox'],'mask_runs':g['mask_runs'],'area_pixels':g['area_pixels'],'polygons':g['polygons'],'mask_format':'rle','image_width':w,'image_height':h,'score':ev['predicted_iou'],'model_name':sam['model'],'model_version':sam['revision']})
     detid=features[q][tid].get('detection_id')
     if detid and not bad:detlinks.setdefault(detid,tid)
     mm=mby.get(tid,{})
     ref=mm.get('reference_group_id')
     rf=features.get(ref,{}).get(mm.get('reference_instance_id'))
     if ref in by and ref!=q and rf and not bad and not conflict(rf) and mm.get('similarity_score') is not None:
      rr=by[ref]
      if ref not in referenced:
       rp='matching/references/ref_'+str(len(referenced)+1).zfill(2)+'.webp'
       shutil.copyfile(src/'data'/rr['image_path'],p/rp);referenced[ref]=rp
      mid='match_'+tid;target.update(match_available=True,match_id=mid)
      verified=bool(mm.get('geometric_verification'))
      matches.append({'match_id':mid,'source_target_id':tid,'reference_image_id':'ref_'+ref[4:],'reference_image':{**img(rr,referenced[ref]),'image_credit':credit(rr)},'source_target_geometry':{'geometry_type':'bbox','bbox':g['bbox'],'polygons':g['polygons']},'reference_target_geometry':{'geometry_type':'bbox','bbox':mm['reference_bbox']},'source_keypoints':mm.get('source_keypoints',[]) if verified else [],'reference_keypoints':mm.get('reference_keypoints',[]) if verified else [],'matches':mm.get('matches',[]) if verified else [],'similarity_score':mm['similarity_score'],'similarity_metric':'DINOv2 实测余弦相似度','local_match_count':mm.get('local_match_count',0),'inlier_count':mm.get('inlier_count',0),'inlier_ratio':mm.get('inlier_ratio',0),'geometric_verification':verified,'matching_method':'DINOv2 + SIFT / RANSAC','model_name':'DINOv2-small','model_version':match['feature_revision'],'data_mode':'model_inference'})
    else:semregions.append({'target_id':tid,'class_id':int(sems['regions'][int(tid[4:])-1]['semantic_class_id'])})
    targets.append(target)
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
    m=rd(d/meta);z=np.load(d/arr);height=z['height_m'].astype('<f4');height[~z['valid']]=np.nan;path=f'terrain/{scale}.f32';height.tofile(p/path)
    scales.append({'terrain_id':'terrain_'+scale,'scale_id':scale,'width':m['width'],'height':m['height'],'extent_width_m':m['extent_m'],'extent_height_m':m['extent_m'],'resolution_m':m['grid_spacing_m'],'elevation_min':float(np.nanmin(height)),'elevation_max':float(np.nanmax(height)),'elevation_unit':'m','heightmap_format':'float32_le','heightmap_resource':path,'nodata_value':None,'mesh_parameters':{'valid_fraction':m['valid_fraction']},'color_mapping':{},'vertical_exaggeration':1,'local_coordinate_system':'local_xyz','source_resolution_m':m['horizontal_source_res_m']})
   depth=rd(d/'photo_depth.json');shutil.copyfile(d/'photo_scene.glb',p/'terrain/photo.glb')
   wr(p/FILES['terrain'],{'scales':scales,'photo_mesh':{'resource':'terrain/photo.glb','vertices':depth['vertices'],'triangles':depth['triangles'],'note':'单目相对深度，可见面近似网格；不能重建背面或测量实际尺寸。'}})
   review=rd(d/'answer_review.json');actual=review['actual_summary'];actual_matches=len(matches)
   tech=[{'tech':'SAM2.1 实例分割','effect':f"{len(instances)} 个候选掩膜，覆盖 {sems['instance_union_fraction']*100:.1f}% 画面"},{'tech':'SegFormer 语义分割','effect':f"{len(seg['observed_classes'])} 类，语义补充后可选覆盖 {sems['selectable_union_fraction']*100:.1f}%"},{'tech':'Grounding DINO 目标检测','effect':f"{len(detection_rows)} 个真实候选框；{conflicts} 个候选冲突保守处理"},{'tech':'RapidOCR','effect':f"{len(orows)} 个识别文本区域"},{'tech':'DINOv2 + SIFT/RANSAC','effect':f"{actual_matches} 个可展示视觉相似候选，{sum(x['geometric_verification'] for x in matches)} 个通过几何验证；不构造连线"},{'tech':'Qwen3-VL','effect':f"{exp['counts']['vlm_valid']}/{exp['counts']['vlm_expected']} 条真实草稿解析成功；自动筛除部分冲突"},{'tech':'Depth Anything V2','effect':f"{depth['vertices']:,} 顶点、{depth['triangles']:,} 三角面，仅相对深度"},{'tech':'Copernicus DSM','effect':f"15 × 15 km，约90 m 网格，{scales[0]['mesh_parameters']['valid_fraction']*100:.1f}% 有效覆盖"}]
   caption=review.get('review_variants',{}).get('short','') or r['source_description'] or r['file_title']
   wr(p/FILES['answer'],{'latitude':r['latitude'],'longitude':r['longitude'],'label':(r['source_description'] or r['file_title'])[:130],'explanation':caption+'（公开来源标注，未现场核验。）','location_provenance':r['coordinate_reliability'],'technical_effects':tech})
   wr(p/FILES['sources'],{'data_provenance':'model_inference','image':source(r),'references':[source(by[k]) for k in referenced],'dem':{'source':'Copernicus DEM GLO-30/90','license':'Copernicus DEM licence / see source terms','generation':'公开真实 DSM 裁剪、重采样；带有效掩膜','details':[rd(d/'terrain_15km.json'),rd(d/'terrain.json')]},'maps':{'source':'See map configuration','license':'See linked source terms','generation':'browser map layers'},'models':[{'model':x,'status':'real_model_inference'} for x in ('SAM2.1-tiny','Grounding DINO tiny','SegFormer B0','RapidOCR','DINOv2-small','Depth Anything V2 small','Qwen3-VL-4B-Instruct')],'review_status':'真实 GPU 预览数据；结构检查通过，语义/地理未逐项人工核验。'})
   wr(p/'manifest.json',{'schema_version':'1.0','question_id':qid,'is_tutorial':False,'question_type':r['category'],'data_type':'model_inference','data_mode':'model_inference','image':img(r,'image.webp'),'image_credit':credit(r),'interactive_targets':targets,'terrain_available':True,'files':FILES})
   validate_manifest(p)
   archive=out/(qid+'.zip')
   with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for f in sorted(p.rglob('*')):
     if f.is_file() and "matching/references/" not in f.relative_to(p).as_posix():z.write(f,str(f.relative_to(p.parent)))
   all_conflicts+=conflicts;print(qid,len(targets),len(matches),conflicts,archive.stat().st_size,flush=True)
 print('converted',len(rows),'conflict guarded',all_conflicts)
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--source',required=True,type=Path);a.add_argument('--output',type=Path,default=Path('datasets/pilot'));v=a.parse_args();prepare(v.source,v.output)
