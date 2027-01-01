"""Validate real artifact consistency. Not model accuracy or factual certification."""
import json,os,struct,math,collections
from pathlib import Path
import numpy as np
from explanation_logic import read,write
from prompt_v3 import RULES, FINGERPRINT, REWARD
P=Path(__file__).resolve().parents[1];OUT=P/os.environ.get('GEOLENS_OUTPUT','results/pilot')
rows=[json.loads(s) for s in (P/'data'/os.environ.get('GEOLENS_MANIFEST','pilot25.jsonl')).read_text().splitlines()]
questions=[r for r in rows if r.get('role')!='reference_candidate'];qa=OUT/'qa';qa.mkdir(parents=True,exist_ok=True)
report=[]
for r in questions:
 d=OUT/r['group_id'];m={'group_id':r['group_id'],'errors':[],'warnings':[]}
 try:
  # Validate GLB header, exact relative depth shape, output bounded.
  dep=read(d/'photo_depth.json');z=np.load(d/'photo_depth.npz')
  assert z['relative_depth'].shape==(r['height'],r['width']) and np.isfinite(z['relative_depth']).all()
  b=(d/'photo_scene.glb').read_bytes();magic,version,size=struct.unpack_from('<4sII',b);assert magic==b'glTF' and version==2 and size==len(b)
  n,kind=struct.unpack_from('<I4s',b,12);assert kind==b'JSON'
  doc=json.loads(b[20:20+n]);assert doc['accessors'][0]['count']==dep['vertices'] and dep['vertices']>0
  m['depth_vertices']=dep['vertices'];m['depth_triangles']=dep['triangles'];m['depth_seconds']=dep['model_elapsed_s']
 except Exception as e:m['errors'].append('photo_depth: '+repr(e))
 for name,extent in [('local',None),('15km',15000)]:
  try:
   meta=read(d/('terrain.json' if name=='local' else 'terrain_15km.json'));namefile='terrain_local.npz' if name=='local' else 'terrain_15km.npz'
   if meta.get('status')!='modelled_from_public_dem':
    m['errors'].append(name+' terrain unavailable');continue
   z=np.load(d/namefile);h=z['height_m'];v=z['valid'];assert h.shape==v.shape==(meta['height'],meta['width'])
   assert np.isfinite(h[v]).all() and (not extent or meta['extent_m']==extent)
   if name=='15km':assert meta['grid_spacing_m']>=89 and meta['width']<=168
   else:assert meta['extent_m'] in (3000,5000)
   m[name+'_coverage']=meta['valid_fraction']
   if meta['valid_fraction']<.98:m['warnings'].append(name+' terrain partial; no invented heights')
  except Exception as e:m['errors'].append(name+' terrain: '+repr(e))
 try:
  e=read(d/'explanations.json');a=read(d/'answer_review.json')
  expected={x['instance_id'] for x in read(d/'sam_instances.json')['instances']}|{'sem_'+str(x['region_id']) for x in read(d/'semantic_fallback.json')['regions']}
  got={x['id'] for x in e['features']}
  assert expected==got and len(got)==len(e['features'])
  assert all(x['publish_before_answer'] is False and x['status']=='pending_manual_review' for x in e['features'])
  assert e.get('prompt_sha256')==FINGERPRINT and all(x.get('category_id') in RULES for x in e['features'])
  assert all((REWARD in x.get('game_hint',''))==x.get('unique_marker_verified',False) for x in e['features'])
  assert len(a['review_variants'])==2 and a['visibility']=='after_answer_only'
  m.update(e['counts']);m['review_source']=a['variant_source']
  if e['missing_vlm_ids']:m['errors'].append(f"{len(e['missing_vlm_ids'])} VLM draft IDs failed parsing; templates preserved")
  if a['variant_source']!='source_bounded_vlm_draft':m['errors'].append('answer-review VLM draft not validated')
 except Exception as ex:m['errors'].append('explanations: '+repr(ex))
 report.append(m)
write(qa/'v3_details.json',report)
base=read(qa/'summary.json') if (qa/'summary.json').exists() else {}
base_error=base.get('status')!='automated_outputs_complete'
done=sum(not m['errors'] for m in report)
summary={'question_count':len(questions),'reference_count':len((P/'data/reference_manifest.jsonl').read_text().splitlines()),'complete_depth_text_questions':done,'question_with_local_terrain':sum('local_coverage' in m for m in report),'question_with_15km_terrain':sum('15km_coverage' in m for m in report),'selectable_features_total':sum(m.get('selectable',0) for m in report),'vlm_features_expected':sum(m.get('vlm_expected',0) for m in report),'vlm_features_valid':sum(m.get('vlm_valid',0) for m in report),'vlm_generation_seconds':sum(m.get('generation_seconds',0) for m in report),'warnings':sum(len(m['warnings']) for m in report),'base_artifact_audit_status':base.get('status'),'assessment':'structure only; all geographic assertions and visual effects require manual review'}
write(qa/'v3_summary.json',summary);print(json.dumps(summary,ensure_ascii=False,indent=2))
raise SystemExit(base_error or done!=len(questions))
