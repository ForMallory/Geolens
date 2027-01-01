"""CPU editorial evidence overlays; no VLM invocation, no model data changed."""
import argparse,json,sys,collections,hashlib
from pathlib import Path
ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--source',type=Path,required=True);ap.add_argument('--terrain-root',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);args=ap.parse_args();KIT=args.source
RESULT=KIT/'results/v3_all'
TERRAIN=args.terrain_root
OUT=args.output;OUT.mkdir(parents=True,exist_ok=True)
sys.path.insert(0,str(KIT/'scripts'))
from explanation_logic import build_evidence,item,answer_review,read,write
from prompt_v3 import PROMPT_VERSION,FINGERPRINT,text_quality_flags
# Each group's photograph was visually inspected. Rules below restrict label-based
# evidence to visually corresponding coordinate bands; doubtful detections stay fallback.
D={
255:{
 'review':('开阔低矮植被、裸露山脊及局部白色积雪符合寒凉山地环境。','照片来源指向冰岛山地。当地自然科学机构指出冰川活动、火山地貌和气候共同塑造自然景观；本图可见山峰、草地及土路，但单凭外观不能确定岩性、成冰川时期或具体山脉。'),
 'sources':[('https://www.natt.is/en/geology/geomorphology','冰岛地貌由包括冰川与火山在内多种地质过程塑造。'),('https://www.natt.is/en/flora-funga/previous-vegetation-classification','区域低矮植被与环境条件相关，但不证明本图具体植物种类。')],
 'rules':{
 'mountain':('06','山地起伏','远处山脊起伏明显，山坡局部浅白覆盖；寒凉环境或较高海拔均可能出现积雪，无法确认山体成因。',.22,.73),
 'field grass earth':('03','低矮植被与裸地','近景开阔、植被低矮且少高树，可能受温度、风和土壤条件限制；不能单凭颜色认定干旱或具体气候。',.55,1),
 'road path':('25','非铺装车辙','地面有平行车辙与裸露土石，属于低密度山地环境可见的通行路径，不能判定国家。',.55,1),
 'sky cloud shadow':('39','天空','可见云层间仍有蓝天，画面为晴间多云。',0,.6)}},
256:{
 'review':('贴陡坡的弯曲车道、碎石崖面、挡边和山林构成山区交通景观。','公开坐标位于喜马偕尔邦山区；该邦官方地貌介绍支持山地起伏及交通受坡面约束的环境解释。弯道、护栏及山坡并非当地专属，车辆停车或单帧视角不足以锁定行驶方向。'),
 'sources':[('https://himachaltourism.gov.in/topography/','官方地貌概况明确该地区多山且植被、地形多样。'),('https://mausam.imd.gov.in/shimla/mcdata/cli_shimla.pdf','地区官方气象材料介绍该区域山脊与坡地交通。')],
 'rules':{
 'mountain cliff':('06','山坡与岩壁','陡峭岩壁紧邻道路、远处山坡多重起伏，这类地形会限制道路宽度与走向；岩石类型未确认。',0,.77),
 'road path':('25','山区弯道','铺装道路沿山坡转弯，窄路与岩壁反映地形约束，并不独属于某地区。',.38,1),
 'wall fence':('32','道路边缘构筑物','沿坡面一侧的低矮边缘构筑物具有界定通行空间和边坡防护作用；具体规范未知。',.42,1),
 'earth rock':('09','裸露岩土','道路边缘裸露岩土及坡面，可能与切坡施工和自然侵蚀有关，未能识别岩性。',.08,1),
 'tree conifer tree plant grass':('02','山地植被','山坡可见木本植被和地面草灌，呈局部植被覆盖；没有足够细节确认树种或降水带。',.12,.98),
 'pole utility pole power line':('30','架空供电设施','可见沿道路布设的杆件和横担，山区走廊常承载交通和供电线路；电网制式无法确认。',0,.65),
 'car bus truck':('24','道路车辆','多种机动车在山路通行，反映山区道路运输；车型与这一张照片不足以可靠确定地域或行驶方向。',.20,.8),
 'sign':('27','弯道路侧标志候选','路旁可见提示性小牌，可能与弯道安全有关；符号与文字细节不足，不能认定交通标准。',.18,.78),
 'sky cloud shadow':('39','天空','远处天空偏亮且有云或薄雾；无法判断具体气候。',0,.5)}},
257:{
 'review':('低矮码头、并排船只及密集树冠说明水岸渔业环境。','来源标为喀拉拉邦 Chettuva 渔港。官方旅游资料说明周围为河口、湖泊相连的回水环境，并有棕榈与红树林。图上可见港用建筑、船与大片树冠，但不能凭水色确定盐度或精确树种。'),
 'sources':[('https://www.keralatourism.org/kerala-article/2022/chettuva-backwaters-thrissur/1168','官方介绍当地回水、河口与植被环境。'),('https://keri.kerala.gov.in/wp-content/uploads/2026/02/Annual-Report-2023-24-final.pdf','政府工程报告记录 Chettuva 渔港码头及拍卖厅设施。')],
 'rules':{
 'boat ship':('28','停靠船只','岸边可见多艘有色船体的作业船，集中停泊体现水上运输及渔港活动；船型非一地专属。',.30,.72),
 'water sea river lake river':('11','港湾水面','较开阔平静的水域紧接码头与岸线，可能是避风内水或河口；无法仅凭绿色水面判断盐度。',.42,1),
 'pier bridge bridge dock':('29','码头候选','岸边连续平台和船只停靠区体现装卸、上下船等水岸作业功能，难以单独定位。',.35,.68),
 'building roof house':('18','港用低层建筑','岸边低矮长条建筑与斜屋面形成作业空间，可能与港口使用和遮雨有关；具体功能尚未确认。',.34,.63),
 'tree plant conifer tree':('03','密集木本植被','岸后大片密集树冠提示适宜木本植被的温暖或湿润环境；远景不足以鉴定物种。',.25,.56),
 'sky cloud shadow':('39','天空','可见亮色天空与远处薄雾，不能据此判断气候带。',0,.42)}},
258:{
 'review':('平静小港水面、并排停泊船和岸上渔网体现沿岸船舶活动。','照片来源为瓜德罗普 Goyave 渔港，市政府公开资料确认这里有岸边码头及泊船设施。图像中的渔业装备、港湾和船只相符，但不提供足够证据判断海域水深、当地船舶标准或精确位置。'),
 'sources':[('https://villedegoyave.fr/fr/port-de-peche-de-goyave','Goyave 市政府公布的渔港信息。')],
 'rules':{
 'boat ship':('28','港内船舶','港内有不同大小船舶停泊，说明受到岸线保护的水域便于船舶作业；船型不能可靠定位。',.42,.79),
 'sea water river lake river':('13','港湾水面','平静开阔水面与集中泊船区共存，符合有遮蔽的沿岸小港环境；水色非地理指纹。',.5,.96),
 'pier bridge':('29','船舶靠泊设施','岸边设施与成排船只相邻，可能服务靠泊和作业；缺少构造细节，不能判定地区标准。',.43,.82),
 'rock earth':('34','水岸作业地面候选','前景岸边有网具和铺装作业地面，反映港口日常活动；不能仅凭堆放物推定地理位置。',.72,1),
 'tree plant conifer tree':('02','岸边植被','岸边局部低矮植被，无法识别具体植物或确认当地气候。',.50,.97),
 'sky cloud shadow':('39','天空','天空大部呈蓝色，仅少量白云，可确认晴朗天气。',0,.55)}},
259:{
 'review':('港口船只、岸边网具与远处干燥开阔起伏地形是主要可见线索。','来源标题记录1969年的佩尼斯科拉渔港。当地官方旅游资料确认港内有渔船与休闲船泊区，地形为沿海丘陵。老照片体现当时港口布局，不能把现今设施、船型或地貌变化作为历史现场的实测事实。'),
 'sources':[('https://www.comunitatvalenciana.com/en/castello-castellon/peniscola-peniscola/water-sports/puerto-de-peniscola','官方港口资料确认渔船及休闲船泊区与滨海地形。')],
 'rules':{
 'mountain hill':('06','沿岸丘陵','港湾背后为起伏较缓的丘陵和稀疏地表植被，反映海岸与近海山地共同塑造视野；远景无法判定岩性。',.1,.49),
 'boat ship':('28','港口渔船候选','岸边多艘带桅架的作业船并排停靠，表现传统渔港活动；船具不能独立锁定海域或年代。',.35,.76),
 'sea water river':('13','港湾水面','水岸与遮蔽性岸线相邻，有泊船作业条件；水色不能确认海域。',.25,.64),
 'path earth rock sand land':('34','港边作业地面','近景裸露地面和成排网具构成港边作业场景；未确认局部颗粒是砂土还是人工铺设。',.55,1),
 'tree palm palm tree plant grass shrub':('02','滨海植被','岸边有树木与灌木，部分枝叶呈针状或细长；局部枝叶不足以确认物种及气候类型。',0,1),
 'building house church house building':('18','岸边建筑候选','远岸及坡地有低层建筑，空间布局与坡度和岸线相关；不能可靠识别建筑用途或地名。',.14,.54),
 'sky cloud shadow':('39','天空','天空偏灰，有云或薄雾，照片年代和色彩也影响观感。',0,.24)}},
260:{
 'review':('密集船只、港岸与后方城市高层形成河口型城市水岸景观。','来源记载贝伦的渔港与 Ver-o-Peso 市场；市政资料确认市场与本地渔商、贸易及城市历史有关。图上船只、岸边集市建筑以及远处高楼与之相符。模型将部分尖顶误识为灯塔或宗教建筑，照片不足以支持这一分类。'),
 'sources':[('https://agencia.belem.pa.gov.br/reforma-do-ver-o-peso-e-festejada-em-meio-a-aniversario-da-feira/','贝伦市政府说明该市场为渔商、文化和贸易场所。'),('https://www.gov.br/portos-e-aeroportos/pt-br/assuntos/transporte-aquaviario/planejamento-portuario/plano-de-desenvolvimento-e-zoneamento-pdz/arquivos-pdz/PMBelmeViladoConde.pdf','官方港区规划提供市场与城市水岸关系的背景。')],
 'rules':{
 'boat ship':('28','港内作业船','水面有多艘长短不一的作业船，船只与岸边贸易设施相邻，体现城市水上运输或渔业。',.30,1),
 'sea water river lake river':('11','城市港湾水面','港湾水面、船只和岸边市区相接，属于水运活动丰富的城市滨水环境；河口、湖泊或海湾需来源区分。',.28,.98),
 'building':('18','港岸及城市建筑','岸前长排建筑与后方高层形成鲜明尺度对比，体现历史商业设施与现代城市滨水空间共存；建筑名称不由模型判定。',.06,.65),
 'roof':('20','建筑屋顶候选','岸边建筑有连续斜屋面与重复结构，可能便于遮雨及组织内部空间；材料未确认。',.15,.52),
 'pier bridge':('29','港岸靠泊设施','船只紧邻岸边平台，港岸设施承担靠泊或装卸功能；具体用途不能精确识别。',.30,.95),
 'sky cloud shadow':('39','天空','可见浅蓝天空及薄云，不能由此确定气候带。',0,.35)}},
261:{
 'review':('积雪、落叶枝条、规则多层住宅和围合街区是寒冷城市环境线索。','来源记录2016年1月摩尔曼斯克城市街景，地区政府资料确认当地位于北极圈范围并受海洋影响。积雪和防寒需求与来源时间吻合；相似城市形态在多个寒冷地区可见，不能单独定位。OCR仅识别数字编号，不作为地名。'),
 'sources':[('https://eng.gov-murman.ru/files/about_region/Passport_of_the_Murmansk_region.pdf','地区政府概况提供纬度区域、气候及自然环境。'),('https://murmansk.travel/en/memo','当地官方旅游信息描述长雪期；不据单图推断年平均温度。')],
 'rules':{
 'building window':('16','多层住宅或公共建筑','矩形多层建筑、规则重复窗户与紧凑街区布局适合较高密度城市使用；多个区域均有相似结构传统。',0,.88),
 'wall':('20','外墙与建筑结构','外墙为大块规则平面，墙窗组合与建筑空间组织相关；照片不足以判定保温材料或厚度。',.02,.88),
 'road sidewalk':('15','积雪覆盖道路','街巷和地面有连续白色积雪，反映拍摄时低温或近期降雪环境；高纬与高海拔等多处均可能出现。',.40,1),
 'tree plant conifer tree':('02','冬季木本植被候选','街区树木呈裸枝或少叶状，和地面积雪相符，提示寒冷季节；无法可靠鉴定树种。',.22,.83),
 'fence':('32','街区围栏候选','可见街区边缘细杆或栅栏结构，用于划分活动空间；单一构件不能推断国家。',.28,.95),
 'car truck bus':('24','普通车辆','车辆部分被积雪环境包围，体现冬季道路使用；车型不能作为可靠地理证据。',.35,.95),
 'sky cloud shadow':('39','天空','天空灰白，地面有雪；本图不足以判断拍摄时是否正在降雪。',0,.30)}},
262:{
 'review':('浅蓝外墙、白色线脚、拱形顶缘和规则窗列体现城市历史街道建筑语言。','照片来源为莫斯科一处城市建筑立面，市政府文件中的街道立面资料可对应这一色彩和装饰结构。装饰线脚与对称窗列是广泛出现的建筑形式，不足以单凭样式确认具体历史流派或年代。照片没有可靠识别的唯一地理标志。'),
 'sources':[('https://www.mos.ru/upload/content/files/dmitrovka_mal.pdf#page=19','市政府沿街立面档案含该地址照片和立面装饰资料。')],
 'rules':{
 'building':('17','装饰性城市建筑立面','建筑立面可见浅蓝/白色装饰、规则窗列及线脚。类似历史街区装饰在多地出现，无法仅凭颜色确定建筑流派。',.10,.93),
 'window':('20','重复窗户构造','重复矩形窗格、白色窗套及墙体线脚共同形成有秩序的立面，主要反映采光和装饰形式。',.15,.83),
 'streetlight street light':('32','街道照明设施候选','人行空间旁可见细长杆件与灯具类构造；仅凭局部外形不足以判定地区标准。',.08,1),
 'sidewalk':('25','人行铺装','建筑前有平整人行铺装和路缘，反映城市步行空间；铺装形式不是地理专属特征。',.80,1),
 'sky cloud shadow':('39','天空','蓝色天空表明画面较晴朗，不能判断具体气候或季节。',0,.28)}}
}
# Label strings with multiword combinations must match exact known aliases; aliases
# use a separate mapping rather than token-based accidental matches.
alias={'conifer tree':'tree','lake river':'river','bridge dock':'pier','palm tree':'palm','utility pole':'pole','power line':'pole','street light':'streetlight','building house church':'building','tree conifer tree':'tree'}
bad={'billboard','beach','mosque','lighthouse','waterfall','mailbox','temple','cliff','house church','bicycle','minibike','fountain','bathtub','ashcan','traffic sign street sign road sign','utility pole line telephone pole'}
def normalized(l):return alias.get(l,l)
def rule_for(a,num,W,H):
 l=a.get('label');s=a.get('semantic_majority');l=normalized(l);s=normalized(s)
 # BBox-centre, size, and agreement checks prevent false model label from becoming text.
 x1,y1,x2,y2=a['bbox'];cx=(x1+x2)/2/W;cy=(y1+y2)/2/H
 area=a['area_fraction'];label=l or (s if a.get('semantic_purity',0)>=.8 else None)
 if l in bad and not (num==256 and l=='cliff'):return None
 if not label or area<.0018:return None
 if l and s and s!=l and a.get('semantic_purity',0)>.75 and not ({l,s}<={'boat','ship'} or {l,s}<={'mountain','cliff'} or {l,s}<={'water','sea','river'} or {l,s}<={'car','truck','bus'} or {l,s}<={'building','window','wall','roof'} or {l,s}<={'tree','plant','grass','field','palm'} or {l,s}<={'road','path','sidewalk','earth','rock','sand','land'}):return None
 # Individual image-specific rule keyed to actual label and observed vertical region.
 for labels,r in D[num]['rules'].items():
  if label in labels.split() and r[3]<=cy<=r[4]:
   # 0262 central upper and middle facade: neighboring facades are not necessarily blue.
   if num==262 and label=='building' and not (.15<cx<.81):
    return ('17','相邻城市建筑立面','相邻建筑立面有装饰线脚、窗格或不同墙面材料，共同构成连续城市街区；不据局部确定历史年代。')
   # 0259 foliage inferred from different regions; avoid broad species claims.
   return r[:3]
 return None
def build():
 all_summary=[]
 for num in range(255,263):
  gid=f'raw_{num:04d}';row=next(x for x in rows if x['group_id']==gid);d=RESULT/gid;out=OUT/gid;out.mkdir(exist_ok=True);evid=build_evidence(d)
  W,H=row['width'],row['height'];matches={m['source_instance_id']:m for m in read(d/'matching.json')['matches']};ocr=read(d/'ocr.json')['items'];features=[]
  img_sha=hashlib.sha256((KIT/'data'/row['image_path']).read_bytes()).hexdigest();assert img_sha==row['sha256']
  expected={a['id'] for a in evid if a['type']=='instance_proposal' or a.get('area_fraction',0)>=.002 or a.get('reference_group_id')}
  for a in evid:
   f=item(a);rule=rule_for(a,num,W,H)
   if rule:
    cat,label,hint=rule
    # OCR screenshot only supplies a numeric marker for 0261; no answer-bearing text.
    matched_ocr=[]
    for o in ocr:
     p=o.get('polygon') or []
     if not p or o.get('score',0)<.5:continue
     x=sum(t[0] for t in p)/len(p);y=sum(t[1] for t in p)/len(p);x1,y1,x2,y2=a['bbox']
     if x1<=x<x2 and y1<=y<y2:matched_ocr.append(o)
    if matched_ocr and num==261 and cat in ('16','20'):
     hint+=' 文字识别仅有数字编号，不构成地名证据。'
    f.update(category_id=cat,recognized_label=label,game_hint=hint,text_source='curated_evidence',status='editorial_reviewed',publish_before_answer=False)
    f['draft_variants']={'hint_visual':hint,'hint_context':'','reason_visual':hint,'reason_context':'','uncertainty':'由人工视觉审核整图与实际区域候选标签/位置，未独立逐像素确认；不证明地理唯一性。'}
    f['editorial_evidence']={'bbox':a['bbox'],'region_alignment':'候选标签、区域重心落在经目视检查的场景范围内','photo_sha256':img_sha,'ocr_count':len(matched_ocr),'confidence_limit':'不对模型错标、物种、地理位置概率或材料做未经验证推断'}
   else:
    # Exact category 40 fallback. Sky outside verified region also fallback.
    f.update(category_id='40',recognized_label='未可靠识别' if not a.get('label') else '低信息候选',game_hint='该区域暂时无法可靠识别' if not a.get('label') else '该特征缺乏可靠的地理辨识信息',status='editorial_reviewed')
    f['draft_variants']={'hint_visual':f['game_hint'],'hint_context':'','reason_visual':f['game_hint'],'reason_context':'','uncertainty':'区域太小、语义冲突、位置不符或无可靠地理线索。'}
   if a.get('reference_group_id') and a.get('similarity_score') is not None:
    f['match_explanation']='向量检索存在视觉候选；实际局部几何验证未通过，因此相似度不能证明物体、地理类型或拍摄地点相同。' if not a.get('geometric_verification') else '局部几何验证通过，仅说明局部图像结构一致，不能证明同一地点。'
   f['text_quality_flags']=text_quality_flags(f['game_hint'],f.get('match_explanation',''))
   assert not f['text_quality_flags'],(gid,a['id'],f['text_quality_flags'],f['game_hint'])
   assert not f['unique_marker_verified'] and not f['unique_marker_candidate']
   features.append(f)
  cnt={'selectable':len(evid),'vlm_expected':len(expected),'vlm_valid':0,'template_only':len(evid),'editorial_curated':sum(f['text_source']=='curated_evidence' for f in features),'editorial_fallback':sum(f['text_source']!='curated_evidence' for f in features),'batches':0,'tokens':0,'generation_seconds':0,'unique_candidates':0,'unique_markers_verified':0}
  write(out/'explanations.json',{'model':None,'revision':None,'prompt_version':PROMPT_VERSION,'prompt_sha256':FINGERPRINT,'text_status':'editorial_complete','text_source':'curated_evidence','publish_policy':'CPU editorial coverage using actual evidence; no VLM ran for these questions. Before-answer text excludes answers and source metadata; runtime publication uses approved text only.','counts':cnt,'missing_vlm_ids':sorted(expected),'features':features})
  terrain=read(TERRAIN/gid/'terrain.json');regional=read(TERRAIN/gid/'terrain_15km.json')
  rev=answer_review(row,evid,terrain,read(d/'photo_depth.json'),regional)
  short,detailed=D[num]['review']
  rev.update(status='editorial_reviewed',text_status='editorial_complete',variant_source='curated_evidence',text_source='curated_evidence',visibility='after_answer_only',review_variants={'short':short,'detailed':detailed},geographic_summary=detailed,geographic_sources=[{'url':row['source_page'],'evidence':'原图公开来源标题、署名和坐标；未实地测量。'}]+[{'url':u,'evidence':s} for u,s in D[num]['sources']],unsupported_claims=['具体物种、岩性、建筑年代、交通法制、盐度和地理唯一性不能仅凭照片或模型确认','匹配无可靠几何验证，不据参考图位置推断问题地点','来源坐标是公开地理标注，未做实地验证'],editorial_notes='来源链接及地点名称限答题后；实际视觉和数值结果未经修改。')
  rev['actual_summary'].update(detections=len(read(d/'detections.json')['detections']),semantic_classes=len(read(d/'semantic.json')['observed_classes']),ocr_items=len(ocr))
  write(out/'answer_review.json',rev)
  assert len(features)==len({f['id'] for f in features})==len(evid)
  assert set(f['id'] for f in features)==set(a['id'] for a in evid)
  all_summary.append({'group_id':gid,**cnt,'ocr_items':len(ocr),'geometrically_verified_candidates':rev['actual_summary']['geometrically_verified_candidates']})
 write(OUT/'summary.json',{'groups':all_summary,'totals':dict(collections.Counter({k:sum(g[k] for g in all_summary) for k in all_summary[0] if k!='group_id'})),'provenance':'Manual photo review + deterministic scene-position rules and actual GPU features/matching/OCR; zero VLM for these eight.'})
 print(json.dumps(all_summary,ensure_ascii=False))
rows=[json.loads(l) for l in (KIT/'data/manifest.jsonl').read_text().splitlines()]
if __name__=='__main__':build()
