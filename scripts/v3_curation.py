"""Display-only curated evidence overrides; no alteration of actual geometry or inference counts."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.app.core.v3_policy import safe_game_text,lexical_flags,NO_INFORMATION,NOT_RECOGNIZED
def apply_override(clue,match,override,terms,ocr_terms=()):
    if not isinstance(override,dict) or not isinstance(override.get('reason'),str) or not override['reason'].strip():
        raise ValueError('curation override requires explicit reason')
    allowed={'game_hint','category_id','match_explanation','recognized_label','reason'}
    if set(override)-allowed:raise ValueError('unrecognized curation override field')
    cid=str(override.get('category_id',clue.get('category_id','40'))).zfill(2)
    if cid not in {f'{i:02d}' for i in range(1,41)}:raise ValueError('invalid category_id')
    if 'game_hint' in override:
        if not isinstance(override['game_hint'],str):raise ValueError('invalid game_hint')
        clue['game_hint']=safe_game_text(override['game_hint'],category_id=cid,country_terms=terms,direct_terms=ocr_terms)
        clue['description']=clue['game_hint']
    clue['category_id']=cid
    if 'recognized_label' in override:
        label=override['recognized_label']
        if not isinstance(label,str):raise ValueError('invalid recognized_label')
        label=label.strip()[:50]
        if label and not lexical_flags(label,terms,cid) and not any(t and t.casefold() in label.casefold() for t in ocr_terms):
            clue['title']=clue['label']=label
        else:clue['title']=clue['label']='待核验区域'
    if match is not None and 'match_explanation' in override:
        if not isinstance(override['match_explanation'],str):raise ValueError('invalid match_explanation')
        match['match_explanation']=safe_game_text(override['match_explanation'],category_id=cid,country_terms=terms,direct_terms=ocr_terms)
    # A display edit cannot create independent unique-marker proof.
    clue['text_source']='curated_evidence'
    clue['knowledge_source']='视觉证据整理（非VLM）'
    clue['curated_display']=True
    clue['unique_marker_verified']=False
    clue.pop('reward_text',None)
    clue.pop('review_only',None)
