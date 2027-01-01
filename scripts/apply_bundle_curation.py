"""Apply explicit display-only corrections to an already validated V3 bundle.

Original bundle is untouched. Unchanged files are hardlinked when possible;
only JSON display text and text provenance change. Geometry/resource bytes
are audited identical and every changed archive receives a fresh SHA.
"""
import argparse,hashlib,json,os,shutil,zipfile,copy
from pathlib import Path
from v3_curation import apply_override
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def encode(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def require(ok,msg):
    if not ok:raise ValueError(msg)
def hardlink(src,dst):
    try:os.link(src,dst)
    except OSError:shutil.copyfile(src,dst)
def apply(source,out,overrides,terms):
    b=read(source/'bundle.json');cur=read(overrides);terms=read(terms)['terms']
    require(b['dataset_revision']=='v3' and b['mode']=='all' and b['question_count']==len(b['archives']),'invalid V3 bundle')
    require(set(cur)<={'raw_'+a['question_id'][3:] for a in b['archives']},'unknown curation question')
    require(not out.exists(),'output already exists')
    shutil.copytree(source,out,copy_function=hardlink)
    # Do not write through hardlinked originals. Atomic replace of changed files.
    edited=0
    try:
      for a in b['archives']:
        qid=a['question_id'];raw='raw_'+qid[3:];group=cur.get(raw,{})
        src=source/a['path'];dst=out/a['path'];require(sha(src)==a['sha256'],'archive hash mismatch: '+qid)
        if not group:continue
        with zipfile.ZipFile(src) as z:
          old={n:z.read(n) for n in z.namelist()};new=dict(old)
        k=f'{qid}/knowledge/clues.json';m=f'{qid}/matching/matches.json';o=f'{qid}/annotations/ocr.json';s=f'{qid}/sources.json'
        knowledge=json.loads(old[k]);matches=json.loads(old[m]);source_info=json.loads(old[s])
        kb={x['knowledge_id'][5:]:x for x in knowledge};mb={x['source_target_id']:x for x in matches};ocr=[x['recognized_text'] for x in json.loads(old[o]) if len(x.get('recognized_text','').strip())>=3]
        require(set(group)<=set(kb),'unknown curation target: '+qid)
        orig_k=copy.deepcopy(knowledge);orig_m=copy.deepcopy(matches)
        for tid,override in group.items():apply_override(kb[tid],mb.get(tid),override,terms,ocr)
        clue_editable={'category_id','title','label','game_hint','description','text_source','knowledge_source','curated_display','unique_marker_verified','reward_text','review_only'}
        for aa,bb in zip(orig_k,knowledge):
          require({k:v for k,v in aa.items() if k not in clue_editable}=={k:v for k,v in bb.items() if k not in clue_editable},'nontext clue changed')
        for aa,bb in zip(orig_m,matches):
          require({k:v for k,v in aa.items() if k!='match_explanation'}=={k:v for k,v in bb.items() if k!='match_explanation'},'match geometry/metrics changed')
        source_info.setdefault('text_provenance',{})['curated_display_overrides']=len(group)
        source_info['text_provenance']['curated_audit']=[{'target_id':tid,'reason':override['reason']} for tid,override in sorted(group.items())]
        new[k]=encode(knowledge);new[m]=encode(matches);new[s]=encode(source_info)
        require(all(old[n]==new[n] for n in old if n not in {k,m,s}),'geometry or resource changed')
        temp=dst.with_suffix('.zip.tmp')
        with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
          for n,v in new.items():z.writestr(n,v)
        with zipfile.ZipFile(temp) as z:
          require(z.testzip() is None and all(z.read(n)==new[n] for n in new),'curated archive integrity failed')
        os.replace(temp,dst);a['sha256']=sha(dst);edited+=len(group)
      b.setdefault('text_totals',{})['curated_display_overrides']=edited
      temp=out/'bundle.json.tmp';temp.write_bytes(encode(b));os.replace(temp,out/'bundle.json')
    except Exception:
      shutil.rmtree(out);raise
    print(f'Applied {edited} display-only curation records; source bundle unchanged')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--source',required=True,type=Path);p.add_argument('--output',required=True,type=Path);p.add_argument('--overrides',required=True,type=Path);p.add_argument('--terms',required=True,type=Path);a=p.parse_args();apply(a.source,a.output,a.overrides,a.terms)
