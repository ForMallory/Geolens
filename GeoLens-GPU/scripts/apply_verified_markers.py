"""Apply approved exclusive regional markers without rerunning any neural model.
Reviewers must fill prompts/verified_unique_markers.json. This script cannot prove exclusivity.
"""
import os,json
from pathlib import Path
from prompt_v3 import PROMPT_VERSION,FINGERPRINT,REWARD,verified_reward,load_markers,clean_hint
from explanation_logic import read,write
P=Path(__file__).resolve().parents[1]
OUT=P/os.environ.get('GEOLENS_OUTPUT','results/v3_all')
rows=[json.loads(s) for s in (P/'data'/os.environ.get('GEOLENS_MANIFEST','manifest.jsonl')).read_text().splitlines()]
markers=load_markers();n=0;candidate=[];quality=[]
for row in rows:
 d=OUT/row['group_id'];f=d/'explanations.json'
 if not f.exists():continue
 exp=read(f)
 if exp.get('prompt_sha256')!=FINGERPRINT:raise ValueError(f'Outdated prompt: {row["group_id"]}')
 for x in exp['features']:
  if x.get('text_quality_flags'):
   quality.append({'group_id':row['group_id'],'target_id':x['id'],'flags':x['text_quality_flags'],'hint':x['game_hint'],'match_explanation':x.get('match_explanation',''),'review_only':True})
  if x.get('unique_marker_candidate'):
   candidate.append({'group_id':row['group_id'],'target_id':x['id'],'image_sha256':row['sha256'],'prompt_version':PROMPT_VERSION,'prompt_sha256':FINGERPRINT,'category_id':x['category_id'],'bbox':x['evidence']['bbox'],'proposed_reason':x.get('unique_marker_candidate_reason'),'source_page':row['source_page'],'visibility':'reviewer_only'})
  verified=verified_reward(row,x['id'],markers) and x.get('category_id') not in ('39','40','23')
  hint=clean_hint(x.get('game_hint',''))
  if verified:hint+=' '+REWARD;n+=1
  x['unique_marker_verified']=verified;x['game_hint']=hint
  for key in ('hint_visual','reason_visual'):x['draft_variants'][key]=hint
 exp['counts']['unique_markers_verified']=sum(x['unique_marker_verified'] for x in exp['features'])
 write(f,exp)
qa=OUT/'qa';qa.mkdir(parents=True,exist_ok=True)
write(qa/'unique_candidates_review_only.json',candidate)
write(qa/'text_quality_review_only.json',quality)
print('Verified exclusive markers:',n,'candidate records needing review:',len(candidate))
