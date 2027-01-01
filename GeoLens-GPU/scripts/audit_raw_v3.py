"""CPU-only: report exact usable cached drafts without changing any artifacts."""
import json
from pathlib import Path
from prompt_v3 import FINGERPRINT,validate_output
from explanation_logic import build_evidence
P=Path(__file__).resolve().parents[1]
rows=[json.loads(s) for s in (P/'data/manifest.jsonl').read_text().splitlines()]
total=valid_n=0;by_group=[]
for row in rows:
 d=P/'results/v3_all'/row['group_id']
 try:evid=build_evidence(d)
 except (OSError,ValueError,KeyError):continue
 expected={a['id'] for a in evid if a['type']=='instance_proposal' or a.get('area_fraction',0)>=.002 or a.get('reference_group_id')}
 drafts={}
 for f in sorted((d/'vlm_batches_v3').glob('*.json')):
  try:
   a=json.loads(f.read_text());ids=set(a.get('ids',[]))
   if a.get('prompt_sha256')!=FINGERPRINT or not ids or not ids<=expected:continue
   for k,v in validate_output(a.get('raw',''),ids).items():drafts.setdefault(k,v)
  except (OSError,ValueError,TypeError):continue
 total+=len(expected);valid_n+=len(drafts)
 by_group.append({'group_id':row['group_id'],'expected':len(expected),'recovered':len(drafts)})
print(json.dumps({'vision_groups':len(by_group),'all_features_expected':total,'cached_features_recovered':valid_n,'remaining':total-valid_n,'groups_complete':sum(x['expected']==x['recovered'] for x in by_group),'groups_with_cached_output':sum(x['recovered']>0 for x in by_group)},ensure_ascii=False,indent=2))
