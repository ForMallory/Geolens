"""Conservative public V3 text projection; reward requires independent proof."""
import re
from urllib.parse import urlsplit
PROMPT_VERSION="3.0"
PROMPT_SHA256="a5727ebf9ef46b18ec46d8f1a1fc22fe11aa075355ee4858a6f4687732f5401d"
REWARD="看图真准，你找到了该地特有的地理标志！"
NO_INFORMATION="该特征缺乏可靠的地理辨识信息"
NOT_RECOGNIZED="该区域暂时无法可靠识别"
MATCH_CAVEAT="真实参考仅用于外观比较，视觉相似和局部几何一致不证明同一地点或国家。"
def clean_reward(text):
    return text.replace(REWARD,"").replace(REWARD.rstrip("！"),"").strip() if isinstance(text,str) else ""
def marker_valid(record,*,group_id,image_sha256,target_id,category_id):
    if not isinstance(record,dict) or str(category_id) in {"23","39","40"}:return False
    return bool(record.get("group_id")==group_id and record.get("image_sha256")==image_sha256 and record.get("target_id")==target_id and record.get("prompt_version")==PROMPT_VERSION and record.get("prompt_sha256")==PROMPT_SHA256 and record.get("review_status")=="verified" and record.get("target_identification_verified") is True and record.get("region_exclusive_verified") is True and record.get("answer_region_verified") is True and record.get("shared_system") is False and record.get("review_note") and record.get("sources") and isinstance(record["sources"],list) and all(isinstance(s,dict) and str(s.get("url","")).startswith("https://") and urlsplit(s["url"]).netloc and s.get("evidence") for s in record["sources"]))
def marker_reward(clue,manifest,target_id):
    return manifest.get("dataset_revision")=="v3" and clue.get("unique_marker_verified") is True and clue.get("prompt_version")==PROMPT_VERSION and clue.get("prompt_sha256")==PROMPT_SHA256 and marker_valid((clue.get("review_only") or {}).get("verified_marker_record"),group_id=manifest.get("v3_source_group_id"),image_sha256=manifest.get("v3_source_sha256"),target_id=target_id,category_id=clue.get("category_id"))
def license_credit(credit,*,review=False):
    out={k:v for k,v in credit.items() if k in ("author","license","license_url") and isinstance(v,str)} if isinstance(credit,dict) else {}
    if not review and "license_url" in out and (urlsplit(out["license_url"]).hostname or "") not in {"creativecommons.org","www.creativecommons.org","opensource.org","www.opensource.org","spdx.org","www.spdx.org"}:out.pop("license_url")
    return out
LANGUAGE_NAMES=("西班牙语","葡萄牙语","印度尼西亚语","马来西亚语","菲律宾语","荷兰语","瑞典语","挪威语","丹麦语","芬兰语","冰岛语","罗马尼亚语","保加利亚语","匈牙利语","波兰语","捷克语","斯洛伐克语","斯洛文尼亚语","克罗地亚语","塞尔维亚语","乌克兰语","俄罗斯语","越南语","泰国语","缅甸语","柬埔寨语","哈萨克斯坦语","蒙古语","土耳其语","希腊语","意大利语","法国语","德国语","日本语","韩国语")
def lexical_flags(text,country_terms=(),category_id=None):
    t=clean_reward(text);f=[]
    country_check=t
    if category_id in {"35","36"}:
        # Exact language labels are allowed; any remaining country name still
        # triggers review. This is not a general exception for geography.
        for label in sorted(LANGUAGE_NAMES,key=len,reverse=True):
            country_check=country_check.replace(label,"[language]")
    if any(s and s.casefold() in country_check.casefold() for s in country_terms):f.append("country_or_region")
    if re.search(r"https?://|www\.|(?:建议|可以尝试|下一步|去搜索|前往|独有|唯一|特有|仅见于|仅存在于|坐标|经度|纬度|GPS)|[-+]?\d{1,3}\.\d{2,}\s*[,，/]\s*[-+]?\d{1,3}\.\d{2,}",t,re.I):f.append("direct_locator_or_suggestion")
    return f
def safe_game_text(text,*,category_id,country_terms=(),extra_flags=(),direct_terms=()):
    t=clean_reward(text)
    if not t:return NOT_RECOGNIZED
    if category_id=="23":return t.strip("。.!！ ") if t.strip("。.!！ ") in {"左侧行驶","右侧行驶","无法可靠判断"} else "无法可靠判断"
    if category_id=="40":return NOT_RECOGNIZED if "无法" in t or "识别" in t else NO_INFORMATION
    flags=lexical_flags(t,country_terms,category_id)
    extras=list(extra_flags or [])
    if category_id in {"35","36"} and "country_or_region" not in flags:
        extras=[f for f in extras if f not in {"country_or_region","country_or_region_name_needs_review"}]
    if extras or flags or any(s and s.casefold() in t.casefold() for s in direct_terms):return NO_INFORMATION
    if category_id in {"35","36"} and re.search(r"(?<!\d)\d{3,}(?!\d)",t):return NO_INFORMATION
    if category_id=="22" and re.search(r"\b[A-Z0-9]{2,}[\s-]?[A-Z0-9]{3,}\b",t,re.I):return NO_INFORMATION
    return t[:360]
