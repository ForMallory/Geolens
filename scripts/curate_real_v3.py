"""Display-only quality curation of real GeoLens V3 model results.

Never alters masks, feature vectors, measured parameters, model outputs, or answer.
Explicit visual review records and prompt-copy detection. URLs in reasons are
audit-only, not shown in gameplay.
"""
import argparse,json,re,difflib,collections
from pathlib import Path
ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--source',required=True,type=Path);ap.add_argument('--output',required=True,type=Path);args=ap.parse_args();base=args.source
root=base/'results/v3_all'
rules={m.group(1):m.group(3) for m in re.finditer(r'^(\d{2})｜([^｜\n]+)｜(.+)$',(base/'prompts/GeoLens-V3.0.md').read_text(),re.M)}
N=lambda s:re.sub(r'[\s，、。；：”“（）／·,.;:/!！?？—-]','',str(s))
out={};stats=collections.Counter()
def edit(q,t,h,c,label,reason,match=None):
 d=root/q
 ids={x['id'] for x in json.loads((d/'explanations.json').read_text())['features']}
 assert t in ids,(q,t)
 a={'game_hint':h,'category_id':c,'reason':reason}
 if label:a['recognized_label']=label
 if match is not None:a['match_explanation']=match
 out.setdefault(q,{})[t]=a
def manual(q,ids,h,c,label,reason,match=None):
 for tid in ids:edit(q,tid,h,c,label,'实际照片与选区人工核对；'+reason,match)
# Detect prompt instructions accidentally echoed as evidence. Allow low-info already correct.
for d in sorted(root.iterdir()):
 f=d/'explanations.json'
 if not f.exists():continue
 for a in json.loads(f.read_text())['features']:
  if a.get('text_source')!='vlm_visual_draft':continue
  e=a['evidence'];tid=a['id'];c=str(a['category_id']).zfill(2);h=N(a['game_hint']);r=N(rules[c])
  if c!='40' and len(h)>=12 and (h in r or difflib.SequenceMatcher(None,h,r,autojunk=False).ratio()>=.68):
   if c=='39':edit(d.name,tid,'天气情况无法仅凭该区域可靠判断','39','天空／天气','检测到直接复述提示词的机器文本；不冒充观察结果。','')
   else:edit(d.name,tid,'该特征缺乏可靠的地理辨识信息','40',None,'检测到直接复述类别规则的机器文本；保留实际选区和技术参数。','')
   stats['prompt_copy']+=1
  # For nearly pure sky/semantic connector, suppress unrelated labels and claims.
  if e.get('semantic_majority')=='sky' and (e.get('semantic_purity') or 0)>=.97 and c!='39' and (e.get('area_fraction') or 0)>=.02:
   edit(d.name,tid,'天气情况无法仅凭该区域可靠判断','39','天空','SegFormer语义多数类天空且纯度≥97%，原类别不一致；禁止依据检测误识别作定位。','')
   stats['sky_conflict']+=1
  # User requires no deterministic country or network standards unless independently visible.
  if c in ('30','31') and re.search(r'(符合|反映|体现|属于).{0,20}(地区|区域|特定|当地|亚洲|欧洲|非洲|美洲).{0,15}(标准|规范|体系)',a['game_hint']) and not a.get('match_explanation'):
   if tid not in out.get(d.name,{}):
    edit(d.name,tid,'该选区为设施候选，缺少足以识别地理标准的可靠外观证据。',c,None,'检测到未提供实际标准或可靠匹配依据的区域泛推断。','')
    stats['unsupported_standard']+=1
  # User explicitly excludes flags/emblems; candidate only, no claim of actual flag.
  if (e.get('label') or '').lower()=='flag':
   edit(d.name,tid,'该区域暂时无法可靠识别','40','待核验区域','旗帜候选不可据此判地点；保留几何和技术指标，不生成旗帜国家提示。','')
   stats['flag_guard']+=1
# Concrete manually-reviewed examples and targeted corrections.
manual('raw_0050',['mask_020'],'招牌字面意为“水晶小屋”，使用西班牙语和拉丁字母，属于西语语言文化圈。','36','商业招牌','照片及OCR确认CABINAS CRISTAL字样；电话不显示、不作地理推断。')
manual('raw_0016',['mask_023'],'“已售”是房产交易状态；招牌以英语书写，使用拉丁字母。','36','房产招牌','照片可辨 SOLD，OCR一致。省略商业名称与电话号码。')
manual('raw_0016',['mask_050'],'招牌的英文词义与装裱业务有关，采用拉丁字母；该类商业标识并不限定地点。','36','商业招牌','照片可辨 FRAMING，OCR候选一致。')
manual('raw_0057',['mask_015'],'黄底菱形、黑色十字表示交叉路口警告，是一种常见的道路警告标志形式。','27','交叉路口警告标志','核对实际图案；标志类型依据 https://mutcd.fhwa.dot.gov/pdfs/11th_Editionr1/part2r1.pdf 。不把图案归为单国。')
manual('raw_0069',['mask_036'],'可见单杆与横担组成的架空线路；照片无法辨认接线和绝缘子标准，因此无法判断地域归属。','30','架空线路杆','实际局部可见横担和线缆，未见地区专属标准。')
manual('raw_0001',['mask_000','mask_007','mask_011','mask_012','mask_021'],'画面可见平行架空线缆。缺少杆体及接线细节，不能可靠确定供电标准或地理范围。','30','架空线缆','真实选区是线缆而非可识别杆体。')
manual('raw_0045',['mask_032'],'可见红底浅色字符，但画面分辨率不足以确认注册版式，暂不能可靠确定所属大洲。','22','车牌候选','红底字符小选区模糊，无可靠注册标准，且无独立专属性证据。','')
manual('raw_0204',['mask_017'],'该区域具有狭长浅底深色字符外观，但字形与注册版式辨识不足，无法确定所属大洲。','22','车牌候选','低分辨率小框，不能据矩形外观声称特定大洲。','')
manual('raw_0242',['mask_021'],'该选区主要是车轮与轮毂形状，而不是可辨识的车牌。','40','车轮候选','人工检查局部实际是轮毂形状，删除错误车牌推理。','')
manual('raw_0172',['mask_015'],'只能辨认黄色设施的一部分，未看到足够清晰的消防栓接口，不能确认地区标准。','31','公共设施候选','局部小而模糊，不强认消防栓类别及地区。','')
manual('raw_0224',['mask_040'],'该垂直设施的局部太小，无法辨认接口或结构，不能确定是否为消防栓。','31','公共设施候选','实际裁切分辨率不足，禁止强判标准。','')
manual('raw_0044',['mask_016','mask_023','mask_033','sem_54','sem_56','sem_61'],'可见羽状叶及棕榈形树冠，疑似椰子类棕榈。椰子广泛栽培于湿热的低地热带地区，照片不足以确认物种或自然产地。','01','棕榈类候选','实际照片辨认棕榈形态；分布资料 https://powo.science.kew.org/taxon/666160-1/general-information ；椰子物种未独立确认，不声称自然产地。')
manual('raw_0001',['mask_004'],'密集细碎的常绿树冠不足以辨认真正树种，单凭此局部不能可靠确定自然分布范围。','01','树冠候选','局部深绿且分辨率不足以确认针叶与具体树种。')
manual('raw_0057',['mask_013','mask_023'],'裸露锥状山峰、稀疏植被和干燥地表共同呈现较干旱的山地环境，但无法仅凭形状确认是火山或判断海拔。','06','裸露山峰','实际照片显示裸露山峰、稀疏植被与干土；未有地质或海拔独立测定。')
manual('raw_0057',['mask_001','mask_006'],'树冠稀疏、叶片较小，与画面较干燥的环境相符，但不足以确定树种及自然分布。','01','乔木候选','实际画面稀疏乔木，不能把检测候选针叶树当成事实。')
manual('raw_0057',['mask_003'],'该车辆为开放货斗式皮卡，适合运载货物，但车型在许多地区使用，无可靠地理辨识信息。','24','皮卡车辆','实际可见开放货斗，禁止按经济水平或车型推断国家。')
manual('raw_0069',['mask_000'],'晴朗天气','39','天空','实际掩膜天空纯度100%，原宗教建筑分类错误。','')
manual('raw_0069',['mask_001','mask_028','mask_011'],'带坡度的红瓦屋面和浅色墙体，呈现传统乡村民居的构造；坡屋顶有利于排水，但不能单独确定地区。','16','传统民居','照片观察坡屋顶和墙体，语义为房屋或建筑；无宗教证据。')
manual('raw_0069',['mask_007'],'裸枝无叶的乔木可能处于落叶季节；仅凭这棵树不能确定物种或地理范围。','01','落叶乔木候选','实际树冠为裸枝，原针叶类候选不可靠。')
manual('raw_0016',['mask_000','mask_001'],'天气情况无法仅凭该区域可靠判断','39','天空','实际掩膜天空纯度>99%，原宗教建筑分类错误。','')
manual('raw_0016',['mask_008','mask_044','mask_002'],'红砖立面、拱形窗洞和阶梯状山墙呈现历史城镇街屋的建筑风格；未见足以判断宗教用途的证据。','17','历史街屋','照片可见连续商住街屋和实际门面；建筑分类不是宗教。')
manual('raw_0188',['sem_15'],'这是港口浅色硬化码头地面，不是可识别的积雪，不能用于推断寒冷气候。','29','码头地面','实际区域在岸边硬化地面，误判为季节积雪。')
manual('raw_0188',['mask_000'],'多云天气','39','天空','实际掩膜天空纯度>99%，原船舶分类错误。','')
manual('raw_0248',['mask_020'],'蓝底、白色三角形与行人图案表示人行横道，属于交通指示标志。','27','人行横道标志','实际照片可辨蓝白行人过街图形；不推断国家。')
manual('raw_0204',['sem_23','sem_28'],'可见黑白相间的路缘石，这种高对比涂装有助于辨认道路边界，但存在于多个地区，不能单独确定地域。','25','黑白路缘石','实际照片道路边缘可见涂装，不推断地点或交通方向。')
manual('raw_0024',['mask_008'],'招牌可见汉字和繁体字形，属于汉字书写体系；商号文字未能可靠逐字确认，不进行地名推断。','36','汉字招牌','照片与OCR显示汉字，但 OCR 字符不可靠，不强行翻译品牌。')
manual('raw_0036',['mask_009'],'招牌英文内容与电话、相机相关，使用拉丁字母，属于英语商业标识。','36','英语商业招牌','实际可辨 PHONE 和 CAMERA，不披露地名或号码。')
manual('raw_0045',['mask_043'],'该区域为英文工程机械品牌标识，品牌产品可在多个地区销售，不能作为单独定位证据。','36','工程机械品牌','实际照片和 OCR 显示 CAT 工程机械标识。')
manual('raw_0206',['mask_015'],'圆形红蓝斜线标识属于限制停车或停留的交通标志；附加箭头表示限制范围，具体规则仍需看完整标牌。','27','停车限制标志','实际照片可见红蓝斜线圆形与附牌箭头，不强判具体停车规则或国家。')
manual('raw_0218',['mask_003','mask_004'],'招牌中的英文词语可理解为“漂移”或“漂流”，这里用作商号，属于英语文字标识，不直接对应地点。','36','英语商业招牌','局部清晰显示英文 Drift。')
# Sky regions personally viewed in the image contact sheet (all have >99% sky purity).
for q,ids,weather in [
 ('raw_0047',['mask_000'],'晴朗天气'),('raw_0126',['mask_000'],'多云天气'),
 ('raw_0128',['mask_000'],'多云天气'),('raw_0130',['mask_000'],'晴朗天气'),
 ('raw_0131',['mask_000','mask_001'],'多云天气'),('raw_0133',['mask_000'],'多云天气'),
 ('raw_0140',['mask_000','mask_002'],'晴朗天气'),('raw_0143',['mask_002'],'多云天气'),
 ('raw_0145',['mask_000','mask_001'],'多云天气'),('raw_0146',['mask_000'],'多云天气'),
 ('raw_0159',['mask_000'],'多云天气'),('raw_0160',['mask_000'],'多云天气'),
 ('raw_0164',['mask_000'],'多云天气')]:
 manual(q,ids,weather,'39','天空','实际照片天空区域与>99%语义多数类一致，不展示阴影定位或其它地区解释。','')
# Strongly visible palms only. Same botanical source, no species assertion.
manual('raw_0019',['mask_012','sem_46'],'可见密集的棕榈型叶冠。棕榈科主要分布于热带、亚热带，也有温带栽培，不能由单株确定地域。','01','棕榈科候选','实际局部可见棕榈叶冠；科级分布 https://powo.science.kew.org/taxon/urn:lsid:ipni.org:names:30000211-2/general-information 。')
dest=args.output;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(json.dumps(out,ensure_ascii=False,indent=2))
summary={'groups':len(out),'overrides':sum(len(g) for g in out.values()),'automatic_screening_candidates':dict(stats),'manual':sum(1 for g in out.values() for a in g.values() if a['reason'].startswith('实际照片与选区人工核对'))}
dest.with_name('curation_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
print(summary)
