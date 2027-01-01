"""Pure packaging logic. VLM drafts never overwrite actual measured parameters."""
import json,re
from pathlib import Path
def read(p):return json.loads(Path(p).read_text())
def write(p,data):
 p=Path(p);t=p.with_suffix('.tmp');t.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8');t.replace(p)
def parse_response(raw,expected):
 """Validate IDs and text fields; never interpret text as code."""
 s=raw.strip()
 s=re.sub(r'^\s*```(?:json)?\s*|\s*```\s*$','',s,flags=re.I)
 # Some chat models surround JSON with prose.
 first=s.find('{');last=s.rfind('}')
 if first<0 or last<first:return {}
 try:items=json.loads(s[first:last+1]).get('items',[])
 except (ValueError,AttributeError):return {}
 out={}
 for a in items if isinstance(items,list) else []:
  if not isinstance(a,dict):continue
  id=a.get('id')
  if id not in expected or id in out:continue
  if not all(isinstance(a.get(k),str) and 1<=len(a[k].strip())<=360 for k in ['hint_visual','hint_context','reason_visual','reason_context','uncertainty']):continue
  out[id]={k:a[k].strip() for k in ['hint_visual','hint_context','reason_visual','reason_context','uncertainty']}
 return out
def build_evidence(d):
 f=read(d/'features.json');m=read(d/'matching.json');m={x['source_instance_id']:x for x in m['matches']}
 sem=read(d/'semantic_fallback.json');regions=sem['regions'];out=[]
 for a in f['instances']:
  match=m.get(a['instance_id'],{})
  out.append({'id':a['instance_id'],'type':'instance_proposal','bbox':a['bbox'],'label':a.get('label'),'area_pixels':a['area_pixels'],'area_fraction':a['area_fraction'],'predicted_iou':a.get('predicted_iou'),'recognition_score':a.get('recognition_score'),'label_source':a.get('label_source'),'semantic_majority':a.get('semantic_majority'),'semantic_purity':a.get('semantic_purity'),'similarity_score':match.get('similarity_score'),'matching_status':match.get('status'),'local_match_count':match.get('local_match_count'),'inlier_count':match.get('inlier_count'),'inlier_ratio':match.get('inlier_ratio'),'geometric_verification':match.get('geometric_verification',False),'reference_group_id':match.get('reference_group_id')})
 for a in regions:
  out.append({'id':'sem_'+str(a['region_id']),'type':'semantic_region_not_instance','bbox':a['bbox'],'label':a['label'],'area_pixels':a['area_pixels'],'area_fraction':a['area_pixels']/(sem['width']*sem['height']),'label_source':'SegFormer semantic connected component'})
 return out
def technical(a):
 """Measured model parameters as data and human-readable templates, never VLM inventions."""
 t=[]
 if a['label']:t.append('候选类别：'+str(a['label'])+'（'+str(a['label_source'])+'）')
 t.append(f"区域面积：{a['area_pixels']} px，占原图 {100*a['area_fraction']:.2f}%")
 if a.get('predicted_iou') is not None:t.append(f"SAM2 预测 IoU：{a['predicted_iou']:.3f}（非真实标注IoU）")
 if a.get('recognition_score') is not None:t.append(f"Grounding DINO 文本框分数：{a['recognition_score']:.3f}（非地点概率）")
 if a.get('semantic_purity') is not None:t.append(f"语义多数类占比：{100*a['semantic_purity']:.1f}%")
 if a.get('similarity_score') is not None:t.append(f"DINOv2 余弦相似度：{a['similarity_score']:.3f}（非同地点概率）")
 if a.get('local_match_count') is not None:t.append(f"SIFT候选匹配 {a['local_match_count']} 对；RANSAC内点 {a.get('inlier_count',0)} 对")
 if a.get('similarity_score') is not None:t.append('几何验证通过（仍不能证明同地点）' if a.get('geometric_verification') else '几何验证未通过，不绘制虚假连线')
 if a['type']=='semantic_region_not_instance':t.append('语义备选区域，不是独立物体实例。')
 return t
def fallback(a):
 label=a.get('label') or a.get('semantic_majority') or '未识别区域'
 return {'hint_visual':f'观察这个{label}候选区域的外观。','hint_context':'比较它与周围场景的关系。','reason_visual':'模型识别类别仅作候选，需结合原图检查。','reason_context':'该线索不足以独立判断国家或地区。','uncertainty':'未经人工复核，不应视作确定分类或地点事实。'}
def item(a,draft=None):
 # This is a candidate, not automatically safe; all language requires editorial review.
 return {'id':a['id'],'evidence':a,'draft_variants':draft or fallback(a),'technical_analysis':technical(a),'text_source':'vlm_visual_draft' if draft else 'deterministic_evidence_template','status':'pending_manual_review','publish_before_answer':False}
def answer_review(row,evidence,terrain=None,depth=None,regional=None):
 o={'status':'pending_manual_review','source_page':row['source_page'],'source_credit':row['author'],'source_caption':row.get('source_description',''),'source_geotag':[row['latitude'],row['longitude']],'coordinate_reliability':row['coordinate_reliability'],'technical_effects':[],'geographic_summary':'图片来源中的公开地点标注可作为答案候选；地理因果和独特性须另核实，不依据模型输出编造。'}
 for key,model in [('sam','SAM2'),('det','Grounding DINO'),('semantic','SegFormer'),('ocr','RapidOCR'),('features','DINOv2'),('matching','SIFT/RANSAC')]:
  o['technical_effects'].append({'tech':model,'result_file':{'sam':'sam_instances.json','det':'detections.json','semantic':'semantic.json','ocr':'ocr.json','features':'features.json','matching':'matching.json'}[key]})
 o['actual_summary']={'instance_proposals':sum(a['type']=='instance_proposal' for a in evidence),
  'semantic_fallback_regions':sum(a['type']=='semantic_region_not_instance' for a in evidence),
  'recognition_labels':sorted({a['label'] for a in evidence if a.get('label')}),
  'visual_reference_candidates':sum(a.get('similarity_score') is not None for a in evidence),
  'geometrically_verified_candidates':sum(bool(a.get('geometric_verification')) for a in evidence)}
 o['technical_effects'].append({'tech':'Depth Anything V2','status':(depth or {}).get('status','not_generated'),'note':'可见面相对深度，不是测量尺寸。'})
 for info in [terrain,regional]:
  o['technical_effects'].append({'tech':'Copernicus DSM','status':(info or {}).get('status','not_generated'),'extent_m':(info or {}).get('extent_m'),'source_resolution_m':(info or {}).get('horizontal_source_res_m'),'valid_fraction':(info or {}).get('valid_fraction')})
 return o
