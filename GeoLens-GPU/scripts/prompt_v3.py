"""Versioned prompt and conservative region-exclusive reward gate."""
import json, re, hashlib
from pathlib import Path
P=Path(__file__).resolve().parents[1]
PROMPT_VERSION='3.0'
PROMPT_PATH=P/'prompts/GeoLens-V3.0.md'
PROMPT=PROMPT_PATH.read_text(encoding='utf-8')
FINGERPRINT=hashlib.sha256(PROMPT.encode()).hexdigest()
REWARD='看图真准，你找到了该地特有的地理标志！'
RULES={m.group(1):(m.group(2),m.group(3)) for m in re.finditer(r'^(\d{2})｜([^｜\n]+)｜(.+)$',PROMPT,re.M)}
assert set(RULES)=={f'{i:02d}' for i in range(1,41)}
def hint_prompt(labels):
    # Keep full rules available even if detector misclassifies a target.
    return PROMPT.split('## 复盘（答案提交后）',1)[0]+'\n'+PROMPT.split('## 机器输出契约',1)[1]+'\n严格输出一个合法 JSON 对象，顶层必须是 {"items":[...]}。每个目标 ID 一项，category_id 必须是双引号中的两位字符串（例如 "03"），不能写成数字 03。每项包含上述所有字段。禁止输出 Markdown、解释性正文或重复 ID。\n编号与实际观察输入（仅候选，不是事实）：'+json.dumps(labels,ensure_ascii=False,separators=(',',':'))
def verified_reward(row,target_id,records):
    for e in records:
        if not isinstance(e,dict): continue
        if (e.get('group_id')==row['group_id'] and e.get('image_sha256')==row['sha256'] and
            e.get('target_id')==target_id and e.get('prompt_version')==PROMPT_VERSION and
            e.get('prompt_sha256')==FINGERPRINT and e.get('review_status')=='verified' and
            e.get('target_identification_verified') is True and e.get('region_exclusive_verified') is True and
            e.get('answer_region_verified') is True and e.get('shared_system') is False and
            e.get('sources') and isinstance(e['sources'],list) and
            all(isinstance(s,dict) and str(s.get('url','')).startswith('https://') and s.get('evidence') for s in e['sources']) and
            e.get('review_note')):
            return True
    return False
def load_markers():
    return json.loads((P/'prompts/verified_unique_markers.json').read_text())['entries']
def clean_hint(text):
    # Model is never allowed to append the prize. Reviewer gate is the only producer.
    return text.replace(REWARD,'').replace(REWARD.rstrip('！'),'').strip()
def _decode_items(raw):
    # Recover only syntactically complete objects, preserving all field validation.
    # Repair only the category_id leading-zero number outside JSON strings.
    token=re.compile(r'"(?:\\.|[^"\\])*"')
    chunks=[]; pos=0
    key=re.compile(r'\s*:\s*0([1-9])(?=\s*[,}])')
    for m in token.finditer(raw):
        if m.start()<pos: continue
        chunks.append(raw[pos:m.start()]); chunks.append(m.group())
        pos=m.end()
        if m.group()=='"category_id"':
            k=key.match(raw,pos)
            if k:
                chunks.append(': "0'+k.group(1)+'"'); pos=k.end()
    chunks.append(raw[pos:]); raw=''.join(chunks)
    decoder=json.JSONDecoder()
    def flatten(obj):
        if isinstance(obj,list): return [a for a in obj if isinstance(a,dict)]
        if isinstance(obj,dict):
            if isinstance(obj.get('items'),list): return [a for a in obj['items'] if isinstance(a,dict)]
            if 'id' in obj: return [obj]
        return []
    # Prefer complete valid top-level JSON, then recover complete individual items
    # from concatenated/array/truncated responses. Never repair missing fields.
    for a,b in [(raw.find('{'),raw.rfind('}')), (raw.find('['),raw.rfind(']'))]:
        if a>=0 and b>=a:
            try:
                result=flatten(json.loads(raw[a:b+1]))
                if result: return result
            except (ValueError,TypeError): pass
    items=[];i=0
    while i<len(raw):
        if raw[i]=='"':
            try: _,i=decoder.raw_decode(raw,i);continue
            except ValueError: break
        if raw[i] in '{[':
            try:
                obj,end=decoder.raw_decode(raw,i);items.extend(flatten(obj));i=end;continue
            except ValueError: pass
        i+=1
    return items
def validate_output(raw,expected):
    items=_decode_items(raw)
    out={}; duplicates=set()
    for a in items:
        if not isinstance(a,dict):continue
        id=a.get('id')
        if not isinstance(id,str) or id not in expected:continue
        if id in out:duplicates.add(id);continue
        category=str(a.get('category_id','')).zfill(2)
        if category not in RULES:continue
        if not all(isinstance(a.get(k),str) for k in ['label','hint','match_explanation','uncertainty','unique_reason']):continue
        if not isinstance(a.get('unique_candidate'),bool):continue
        if not 1<=len(a['label'].strip())<=50 or not 1<=len(a['hint'].strip())<=180 or any(len(a[k])>240 for k in ['match_explanation','uncertainty','unique_reason']):continue
        hint=clean_hint(a['hint'])
        if not hint:continue
        if category=='23':
            hint=hint.strip('。.!！ ')
            if hint not in ('左侧行驶','右侧行驶','无法可靠判断'):continue
        if category=='40':hint='该区域暂时无法可靠识别' if '无法' in hint or '识别' in hint else '该特征缺乏可靠的地理辨识信息'
        out[id]={'category_id':category,'label':a['label'].strip(),'hint':hint,'match_explanation':clean_hint(a['match_explanation']),'uncertainty':clean_hint(a['uncertainty']),'unique_candidate':a['unique_candidate'] and category not in ('39','40','23'),'unique_reason':clean_hint(a['unique_reason']) if a['unique_candidate'] else ''}
    return {k:v for k,v in out.items() if k not in duplicates}

_COUNTRY_TERMS=json.loads((P/'prompts/country_name_review_terms.json').read_text(encoding='utf-8'))['terms']
def text_quality_flags(hint,match=''):
    # Reviewer-only conservative lexical check. Country words in legitimate species/language names may be false positives.
    txt=clean_hint(str(hint)+' '+str(match))
    flags=[]
    if any(v in txt for v in _COUNTRY_TERMS):flags.append('country_or_region_name_needs_review')
    if re.search(r'https?://|www\.|\b[a-zA-Z0-9.-]+\.(?:com|net|org|cn|gov)\b',txt,re.I):flags.append('url_or_domain')
    if re.search(r'(?:建议|可以尝试|下一步|去搜索|前往)',txt):flags.append('suggestion')
    if re.search(r'(?:独有|唯一|特有|仅见于|仅存在于)',txt):flags.append('exclusivity_language_needs_review')
    return flags
