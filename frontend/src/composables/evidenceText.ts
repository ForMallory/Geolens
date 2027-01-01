import type {Clue,Match} from '../types'
export const UNIQUE_REWARD='看图真准，你找到了该地特有的地理标志！'
export function cleanReward(value:string|undefined){return (value??'').replaceAll(UNIQUE_REWARD,'').replaceAll(UNIQUE_REWARD.slice(0,-1),'').trim()}
export function clueText(clue:Clue){return cleanReward(clue.game_hint??clue.description)}
export function uniqueReward(clue:Clue){return clue.unique_marker_verified===true?UNIQUE_REWARD:''}
export function matchState(match:Match){
 if(!match.reference_image||!Number.isFinite(match.similarity_score))return 'none'
 if(match.geometric_verification===true&&match.matches?.length)return 'geometry'
 return 'visual'
}
export function matchStatusText(match:Match){
 if(matchState(match)==='geometry')return '实际二维几何验证通过；不等于同一地点。'
 if(matchState(match)==='visual')return '仅视觉相似候选；几何验证未通过，不绘制连线。'
 return unavailableMatchText(match.matching_status??match.status)
}
export function unavailableMatchText(status:string|undefined){
 if(status==='too_small_for_feature_crop')return '该区域过小，无法提取可靠的匹配特征。'
 if(status==='unassigned_or_not_meaningful_category')return '该区域缺少可用于比较的可靠类别。'
 return '未找到可靠的独立参考图。'
}
export function formatMetric(v:unknown,digits=3){return typeof v==='number'&&Number.isFinite(v)?v.toFixed(digits):'—'}

export function clueProvenance(clue:Clue){
 const hint=clueText(clue)
 if(!clue.text_source)return ''
 if(/^(该特征缺乏可靠的地理辨识信息|该区域暂时无法可靠识别|无法可靠判断)[。！]?$/.test(hint))return '保守提示 · 暂无可靠地理线索'
 if(clue.text_source==='curated_evidence')return '证据编辑补充 · 非模型生成文本'
 if(clue.text_source==='vlm_visual_draft')return '模型生成文本 · 已作保守筛查'
 if(clue.text_source==='deterministic_evidence_template')return '基于计算证据的保守模板'
 return '证据文本 · 来源待核验'
}
