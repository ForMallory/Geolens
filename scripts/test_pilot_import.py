"""Validate actual pilot data through authorized API, without GPU or network."""
from pathlib import Path
import argparse,sys,struct,uuid
from fastapi.testclient import TestClient
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.app.main import create_app
from backend.app.core.config import Settings
p=argparse.ArgumentParser();p.add_argument('--storage',required=True,type=Path);a=p.parse_args()
with TestClient(create_app(Settings(storage=a.storage,rate_limit=0))) as c:
 s=c.post('/api/v1/sessions',json={'question_count':25});assert s.status_code==201;s=s.json()
 assert s['total_questions']==25
 h={'Authorization':'Bearer '+s['token']};base='/api/v1/sessions/'+s['session_id'];seen=set()
 for i in range(25):
  q=c.get(base+'/question',headers=h).json();qid=q['question_id'];assert q['data_mode']=='model_inference' and qid not in seen
  seen.add(qid);assert all(t['mask_runs'] for t in q['interactive_targets']);assert 'knowledge_id' not in str(q)
  assert c.get(base+'/review',headers=h).status_code==403
  assert c.get(base+'/assets/'+qid+'/terrain/photo.glb',headers=h).status_code==404
  def post(action,**kw):
   r=c.post(base+'/'+action,headers=h,json={'question_id':qid,'request_id':uuid.uuid4().hex,**kw})
   assert r.status_code==200,(action,qid,r.text[:200]);return r.json()
  t=next(x for x in q['interactive_targets'] if x['inspect_available']);m=next(x for x in q['interactive_targets'] if x['match_available'])
  assert post('inspect',target_id=t['target_id'])['charged_ep']==10
  mr=post('match',target_id=m['target_id'])['unlocked'];assert mr['data_mode']=='model_inference';assert not mr['matches'] or mr['geometric_verification']
  assert c.get(mr['reference_image']['url'],headers=h).status_code==200
  tr=post('terrain')['unlocked'];glb=c.get(tr['photo_mesh']['resource'],headers=h);assert glb.status_code==200 and struct.unpack_from('<4sII',glb.content)==(b'glTF',2,len(glb.content))
  for scale in tr['scales']:
   dem=c.get(scale['heightmap_resource'],headers=h);assert dem.status_code==200 and len(dem.content)==4*scale['width']*scale['height']
  post('submit',latitude=0,longitude=0);rev=c.get(base+'/review',headers=h).json();assert len(rev['technical_effects'])==8 and len(rev['inspections'])==len(q['interactive_targets'])
  assert c.get(rev['annotations']['semantic_classes']['overlay_path'],headers=h).status_code==200
  nxt=post('next');assert nxt['status']==('finished' if i==24 else 'playing')
  print(qid,len(q['interactive_targets']),'OK',flush=True)
 summary=c.get(base+'/summary',headers=h).json();assert len(summary['results'])==25;print('REAL PILOT PASS',len(seen),summary['tool_stats'])
