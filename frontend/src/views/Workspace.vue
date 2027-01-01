<script setup lang="ts">
import Brand from '../components/Brand.vue'
import { computed, ref, watch, onMounted, onBeforeUnmount, nextTick, defineAsyncComponent } from 'vue'
import { useRoute,useRouter } from 'vue-router'
import { CircleHelp, Zap, ScanSearch, GitCompareArrows, Mountain, ChevronDown, ChevronUp, ChevronRight, Info, Layers, BookOpen, ArrowRight, MapPin, Flag, LayoutPanelLeft, PanelTopOpen, X, RefreshCcw, Check, CircleDot } from 'lucide-vue-next'
import ImageCanvas from '../components/ImageCanvas.vue'
import CluePanel from '../components/CluePanel.vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import ReviewLayers from '../components/ReviewLayers.vue'
import ScorePanel from '../components/ScorePanel.vue'
import {request,ApiError} from '../api/client'
import { useOverlays } from '../composables/useOverlays'
import {game,openGame,unlock,submitGuess,nextQuestion,errText,refreshReview} from '../stores/game'
import type {Review,Clue,Match,Terrain,Question,Target,Position,Score} from '../types'
const MatchPanel=defineAsyncComponent(()=>import('../components/MatchPanel.vue'))
const TerrainPanel=defineAsyncComponent(()=>import('../components/TerrainPanel.vue'))
const WorldMap=defineAsyncComponent(()=>import('../components/WorldMap.vue'))
const router=useRouter(),route=useRoute(),tutorial=computed(()=>!!route.meta.tutorial)
const tutorialData=ref<Review|null>(null),tutorialLoading=ref(false),tutorialError=ref(''),tutorialInspections=ref<Clue[]>([]),tutorialMatches=ref<Match[]>([]),tutorialTerrain=ref<Terrain|null>(null),tutorialScore=ref<Score|null>(null),step=ref(0)
const question=computed(()=>tutorial.value?tutorialData.value?.question??null:game.question)
const demo=computed(()=>tutorial.value||question.value?.data_mode==='demo')
const token=computed(()=>tutorial.value?undefined:game.token)
const score=computed(()=>tutorial.value?tutorialScore.value:game.score)
const reviewed=computed(()=>!!score.value||!tutorial.value&&game.session?.status==='review')
const review=computed(()=>tutorial.value?tutorialData.value:game.review)
const loading=computed(()=>tutorial.value?tutorialLoading.value:game.loading)
const globalError=computed(()=>tutorial.value?tutorialError.value:game.error)
const remaining=computed(()=>tutorial.value?100:question.value?.remaining_ep??100)
const roundIndex=computed(()=>tutorial.value?0:(game.session?.question_index??0))
const totalQuestions=computed(()=>game.session?.total_questions??5)
const inspections=computed<Clue[]>(()=>reviewed.value?(review.value?.inspections??[]):(tutorial.value?tutorialInspections.value:game.inspections))
const matches=computed<Match[]>(()=>reviewed.value?(Array.isArray(review.value?.matches)?review.value.matches:Object.values(review.value?.matches??{})):(tutorial.value?tutorialMatches.value:game.matches))
const terrain=computed(()=>reviewed.value?review.value?.terrain??null:tutorial.value?tutorialTerrain.value:game.terrain)
const selected=ref<Target|null>(null),tool=ref<'inspect'|'match'|'terrain'>('inspect'),view=ref<'photo'|'match'|'terrain'>('photo'),clue=ref<Clue|null>(null),match=ref<Match|null>(null),guess=ref<Position|null>(null),cluesExpanded=ref(true),layers=ref<string[]>(['detections']),pending=ref<{action:'inspect'|'match'|'terrain'|'submit';target?:Target}|null>(null),dialogError=ref('')
const uiBusy=computed(()=>!tutorial.value&&game.pending)
const layout=ref<HTMLElement>(),split=ref(42),resizing=ref(false)
const effectiveGuess=computed(()=>score.value?.player_position??guess.value)
const actual=computed(()=>score.value?.true_position??null)
const pageTools= [
 {id:'inspect' as const,name:'点击推理',cost:10,icon:ScanSearch,description:'鉴定有推理价值的目标'},
 {id:'match' as const,name:'特征比较',cost:25,icon:GitCompareArrows,description:'比对一张视觉参考图'},
 {id:'terrain' as const,name:'立体地形',cost:40,icon:Mountain,description:'高程图与三维地形'}
]
const guide=[
 {title:'观察现场',text:'先观察照片的人造环境和自然线索。默认没有检测覆盖，不会直接提示位置。'},
 {title:'缩放与拖动',text:'在照片上滚动鼠标滚轮放大，拖动查看细节；也可用下方按钮和方向键。'},
 {title:'悬停寻找目标',text:'鼠标移动到有推理价值的区域，矩形框或局部轮廓会出现。重叠目标可切换。'},
 {title:'点击推理',text:'点击目标并确认鉴定。正式游戏花费 10 EP，此示例免费。利用 OCR、实例检测和分类推理。'},
 {title:'特征比较',text:'选择特征比较工具，选择目标，可看到一张保留环境背景的参考图。几何匹配可靠才绘制连线。'},
 {title:'立体地形',text:'打开立体地形，观察二维高程逐渐隆起成三维网格，拖动旋转、滚轮缩放、切换尺度。'},
 {title:'读世界地图',text:'地图永久免费。切换边界、地形和道路模式，不会显示地点名称。'},
 {title:'定位与提交',text:'在地图上点击你推断的位置，可以反复修改，准备好后点击确认定位。'},
 {title:'算法复盘',text:'提交后所有算法图层和三种工具免费开放，可结合真实位置重新理解线索。'}
]
const guideCurrent=computed(()=>guide[step.value])
const categories=computed(()=>new Set(inspections.value.map(c=>c.category)).size)
const knownTargets=computed(()=>new Set(inspections.value.map(c=>c.target_id).filter(Boolean)))
const cost=(toolName:'inspect'|'match'|'terrain')=>pageTools.find(t=>t.id===toolName)?.cost??0
function hasMatch(t?:Target|null){return t?matches.value.find(m=>m.source_target_id===t.target_id):matches.value[0]}
function hasClue(t?:Target|null){return t?inspections.value.find(c=>c.target_id===t.target_id||t.knowledge_id&&c.knowledge_id===t.knowledge_id):inspections.value[0]}
function freeTool(id:'inspect'|'match'|'terrain'){return tutorial.value||reviewed.value||(id==='inspect'&&!!selected.value&&!!hasClue(selected.value))||(id==='match'&&!!selected.value&&!!hasMatch(selected.value))||(id==='terrain'&&!!terrain.value)}
function unavailable(id:'inspect'|'match'|'terrain'){if(uiBusy.value)return true;if(id==='terrain')return !question.value?.terrain_available||(!freeTool(id)&&remaining.value<cost(id));if(tutorial.value||reviewed.value)return false;return remaining.value<cost(id)&&!freeTool(id)}
function setStep(n:number){step.value=Math.max(0,Math.min(guide.length-1,n))}
function completeTutorial(){localStorage.setItem('geolens-tutorial-seen','1');router.push('/play')}
function onGuideNext(){if(step.value===guide.length-1){completeTutorial();return}setStep(step.value+1);if(step.value===4)tool.value='match';if(step.value===3)tool.value='inspect'}
function onGuideBack(){setStep(step.value-1)}
async function loadTutorial(){tutorialLoading.value=true;tutorialError.value='';try{tutorialData.value=await request<Review>('/tutorial');if(!tutorialData.value.question)throw Error('新手示例数据缺失')}catch(e){tutorialError.value=errText(e)}finally{tutorialLoading.value=false}}
async function init(){if(tutorial.value)await loadTutorial();else{await openGame();if(game.session?.status==='finished')router.replace('/summary')}}
function resetUI(){selected.value=null;tool.value='inspect';view.value='photo';clue.value=null;match.value=null;guess.value=null;pending.value=null;cluesExpanded.value=true;layers.value=['detections'];dialogError.value=''}
watch(()=>question.value?.question_id,resetUI)
onMounted(init)
function resizeStart(e:PointerEvent){if(innerWidth<900)return;resizing.value=true;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)}
function resizingMove(e:PointerEvent){if(!resizing.value||!layout.value)return;const r=layout.value.getBoundingClientRect();split.value=Math.max(36,Math.min(64,(e.clientX-r.left)/r.width*100))}
function resizeEnd(){resizing.value=false}
function separatorKey(e:KeyboardEvent){if(e.key==='ArrowLeft'||e.key==='ArrowRight'){split.value=Math.max(36,Math.min(64,split.value+(e.key==='ArrowLeft'?-2:2)));e.preventDefault()}}
function onTool(id:'inspect'|'match'|'terrain'){
 if(unavailable(id))return;tool.value=id
 if(id==='terrain'){if(terrain.value){view.value='terrain';return}openConfirm('terrain');return}
 view.value='photo'
 if(selected.value){if(id==='match'&&selected.value.match_available)chooseTarget(selected.value);if(id==='inspect'&&selected.value.inspect_available)chooseTarget(selected.value)}
}
function onHover(t:Target|null){if(tutorial.value&&step.value===2&&t)setStep(3)}
function chooseTarget(t:Target){selected.value=t;if(view.value!=='photo')view.value='photo'
 const kind=tool.value==='match'?'match':'inspect'
 if(kind==='inspect'){
  if(!t.inspect_available&&!reviewed.value)return
  const known=hasClue(t);if(known){clue.value=known;cluesExpanded.value=true;return}
 }else{
  if(!t.match_available)return;const known=hasMatch(t);if(known){match.value=known;view.value='match';return}
 }
 if(!freeTool(kind)&&remaining.value<cost(kind))return
 openConfirm(kind,t)
}
function openConfirm(action:'inspect'|'match'|'terrain'|'submit',target?:Target){dialogError.value='';pending.value={action,target}}
function closeConfirm(){if(uiBusy.value)return;pending.value=null;dialogError.value=''}
const dialogTitle=computed(()=>pending.value?.action==='submit'?'确认你的定位':pending.value?.action==='inspect'?'鉴定目标':pending.value?.action==='match'?'解锁特征比较':'解锁立体地形')
const dialogCost=computed(()=>pending.value&&pending.value.action!=='submit'?cost(pending.value.action):0)
const dialogMessage=computed(()=>pending.value?.action==='submit'?'确认后答案将锁定，获得定位分和剩余 EP 奖励，并开放完整算法复盘。':tutorial.value||reviewed.value?'此示例 / 复盘工具免费，可无限次查看。':('此工具将消耗 '+dialogCost.value+' EP。已解锁内容免费复看；请求失败不扣费。'))
const dialogConfirm=computed(()=>pending.value?.action==='submit'?'确认定位':tutorial.value||reviewed.value?'免费查看':'确认 · '+dialogCost.value+' EP')
function tutorialClue(t:Target){return tutorialData.value?.inspections?.find(c=>c.target_id===t.target_id||c.knowledge_id===t.knowledge_id)}
function tutorialMatch(t:Target){const all=tutorialData.value?.matches;return (Array.isArray(all)?all:Object.values(all??{})).find(c=>c.source_target_id===t.target_id)}
function haversine(a:Position,b:Position){const r=Math.PI/180;const d1=(b.latitude-a.latitude)*r,d2=(b.longitude-a.longitude)*r;const val=Math.sin(d1/2)**2+Math.cos(a.latitude*r)*Math.cos(b.latitude*r)*Math.sin(d2/2)**2;return 6371*2*Math.asin(Math.min(1,Math.sqrt(val)))}
async function confirm(){
 const p=pending.value;if(!p)return;dialogError.value=''
 try{
  if(p.action==='submit'){
   if(!guess.value)throw Error('请先在地图上定位')
   if(tutorial.value){
    const ans=tutorialData.value?.answer;if(!ans)throw Error('示例答案缺失')
    const distance=haversine(guess.value,ans),points=Math.round(5000*Math.exp(-distance/2000));tutorialScore.value={question_id:question.value!.question_id,player_position:guess.value,true_position:ans,distance_km:distance,location_score:points,ep_bonus:1000,total_score:points+1000};step.value=8
   }else await submitGuess(guess.value)
   view.value='photo';clue.value=null;cluesExpanded.value=true
   await nextTick()
   focusSection('.score-panel')
  }else if(p.action==='inspect'&&p.target){
   let result:Clue
   if(tutorial.value){const c=tutorialClue(p.target);if(!c)throw Error('此目标暂无示例鉴定数据');result=c;if(!tutorialInspections.value.some(x=>x.knowledge_id===result.knowledge_id))tutorialInspections.value.push(result);setStep(Math.max(step.value,4))}
   else if(reviewed.value){const c=hasClue(p.target);if(!c)throw Error('未找到鉴定内容');result=c}
   else result=await unlock('inspect',p.target.target_id) as Clue
   clue.value=result;view.value='photo';cluesExpanded.value=true
  }else if(p.action==='match'&&p.target){
   let result:Match
   if(tutorial.value){const m=tutorialMatch(p.target);if(!m)throw Error('此目标没有示例参考图');result=m;if(!tutorialMatches.value.some(x=>x.match_id===result.match_id))tutorialMatches.value.push(result);setStep(Math.max(step.value,5))}
   else if(reviewed.value){const m=hasMatch(p.target);if(!m)throw Error('未找到匹配内容');result=m}
   else result=await unlock('match',p.target.target_id) as Match
   match.value=result;view.value='match'
  }else if(p.action==='terrain'){
   if(tutorial.value){if(!tutorialData.value?.terrain)throw Error('此示例无地形');tutorialTerrain.value=tutorialData.value.terrain;setStep(Math.max(step.value,6))}
   else if(!reviewed.value)await unlock('terrain')
   view.value='terrain'
  }
  pending.value=null
 }catch(e){if(game.session?.status==='review'&&p.action==='submit'){pending.value=null;await refreshReview()}else dialogError.value=errText(e)}
}
function pick(p:Position){if(!reviewed.value){guess.value=p;if(tutorial.value&&step.value<7)setStep(7)}}
function submit(){if(guess.value&&!reviewed.value)openConfirm('submit')}
function focusSection(selector:string){
 const el=layout.value?.querySelector<HTMLElement>(selector)
 el?.scrollIntoView({block:'center'})
 el?.focus({preventScroll:true})
}
async function jumpClues(){
 cluesExpanded.value=true
 await nextTick()
 focusSection('.evidence-heading')
}
function jumpMap(){const el=layout.value?.querySelector<HTMLElement>('.map-panel');el?.scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});el?.querySelector<HTMLElement>('.map-root')?.focus({preventScroll:true})}
function jumpPhoto(){const el=layout.value?.querySelector<HTMLElement>('.workspace-heading');el?.scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});layout.value?.querySelector<HTMLElement>('.photo-viewport')?.focus({preventScroll:true})}
async function goNext(){if(tutorial.value){completeTutorial();return}try{await nextQuestion();window.scrollTo(0,0);if(game.session?.status==='finished')router.push('/summary')}catch{}}
function selectClue(c:Clue){clue.value=c;selected.value=question.value?.interactive_targets.find(t=>t.target_id===c.target_id)??null;view.value='photo';cluesExpanded.value=true}
function selectMatch(m:Match){match.value=m;view.value='match'}
const currentAnnotations=computed(()=>reviewed.value?review.value?.annotations??{}:{})
const annotatedTargets=computed<Target[]>(()=>{
 if(!reviewed.value||!question.value)return question.value?.interactive_targets??[]
 const result:Target[]=[]
 for(const key of ['detections','instances','ocr']){
 if(!layers.value.includes(key))continue
 const arr=currentAnnotations.value[key] as any[]|undefined
 for(const [i,obj] of (arr??[]).entries()){const polygon=obj.polygon??(Array.isArray(obj.mask)?obj.mask:obj.mask?.polygon);const bbox=obj.bbox??(polygon?.length?[Math.min(...polygon.map((p:number[])=>p[0])),Math.min(...polygon.map((p:number[])=>p[1])),Math.max(...polygon.map((p:number[])=>p[0])),Math.max(...polygon.map((p:number[])=>p[1]))]:null);if(!bbox)continue
 result.push({target_id:String(obj.target_id??obj.detection_id??obj.instance_id??obj.ocr_id??(key+'-'+i)),label:obj.class_name??obj.recognized_text,geometry_type:polygon?'polygon':'bbox',bbox,polygon,inspect_available:false,match_available:false})
 }
 }
 return result
})
const semanticUrl=computed(()=>{if(!layers.value.includes('semantic'))return undefined;const x:any=currentAnnotations.value.semantic;return typeof x==='string'?x:x?.url??x?.image?.url??x?.resource??x?.segmentation_resource})
const overlayPaths=computed<string[]>(()=>[...(semanticUrl.value?[semanticUrl.value]:[]),...(layers.value.includes('instances')?((currentAnnotations.value.instances as any[]|undefined)??[]).flatMap(x=>typeof x.mask==='string'?[x.mask]:typeof x.mask?.url==='string'?[x.mask.url]:[]):[])])
const overlays=useOverlays(overlayPaths,token)
onBeforeUnmount(()=>{resizing.value=false})
</script>
<template>
 <div class="app-shell">
  <header class="topbar">
    <Brand/>
    <div class="header-progress"><div class="progress-copy"><span>{{tutorial?'新手指导':reviewed?'答题复盘':'探索进度'}}</span><b class="mono">{{tutorial?String(step+1).padStart(2,'0')+' / 09':String(roundIndex+1).padStart(2,'0')+' / '+String(totalQuestions).padStart(2,'0')}}</b></div><div class="progress-track"><i v-for="i in (tutorial?9:totalQuestions)" :key="i" :class="{done:i<=(tutorial?step:roundIndex),current:i===(tutorial?step:roundIndex)+1}"/></div></div>
    <div class="header-stat score-stat"><span>累计得分</span><strong class="mono">{{tutorial?'练习':(game.session?.total_score??0).toLocaleString('zh-CN')}}</strong></div>
    <div class="header-stat ep-stat"><span><Zap :size="14"/> 探索点数 EP</span><strong class="mono">{{tutorial?'∞':remaining}} <small v-if="!tutorial">/ 100</small></strong></div>
    <button class="btn ghost help-btn" @click="tutorial?completeTutorial():router.push('/tutorial')"><X v-if="tutorial" :size="17"/><CircleHelp v-else :size="18"/> <span>{{tutorial?'跳过指导':'帮助'}}</span></button>
  </header>
  <main class="workspace-main" :class="{navigable:question&&!loading}">
    <section v-if="tutorial" class="tutorial-banner">
     <div class="guide-index"><span>GUIDE</span><b>{{String(step+1).padStart(2,'0')}}</b></div><div class="guide-copy"><div class="eyebrow">交互式示例 · 不消耗 EP</div><h2>{{guideCurrent.title}}</h2><p>{{guideCurrent.text}}</p></div><div class="guide-nav"><button class="btn ghost" :disabled="step===0" @click="onGuideBack">上一步</button><button class="btn primary" @click="onGuideNext">{{step===8?'开始游戏':'下一步'}}<ChevronRight :size="17"/></button></div>
    </section>
    <section v-if="loading" class="workspace-state"><span class="loader large"/><h2>正在读取题库</h2><p>加载照片、地图及当前会话…</p></section>
    <section v-else-if="!question" class="workspace-state"><Info :size="36"/><h2>暂时无法开始</h2><p role="alert">{{globalError||'没有可用的题目，请确认后端已运行且题库导入完成。'}}</p><button class="btn primary" @click="init"><RefreshCcw :size="17"/> 重试</button></section>
    <div v-else ref="layout" class="workspace-grid" :class="{reviewed}" :style="{'--left-size':split+'%'}">
      <div class="left-panel">
        <div class="workspace-heading"><div><div class="eyebrow"><span class="blue-dot"/>{{reviewed?'分析图层':'观察'}} <span class="tag demo-tag" v-if="demo">DEMO · 模拟数据</span></div><h1>{{reviewed?'线索复盘':'现场照片'}}</h1></div><button class="btn ghost mobile-jump" @click="jumpMap"><MapPin :size="16"/>地图定位</button><span class="heading-right mono">{{reviewed?'结果已解锁':(question.interactive_targets.length+' 个可交互目标')}}</span></div>
        <div v-if="globalError&&!pending" class="error-banner" role="alert"><Info :size="17"/>{{globalError}}<button v-if="reviewed&&!review" class="btn ghost" @click="refreshReview">重试复盘</button><button v-else class="icon-btn" aria-label="关闭错误" @click="game.error=''"><X :size="15"/></button></div>
        <div class="tool-ribbon">
          <button v-for="t in pageTools" :key="t.id" class="tool-btn" :title="t.description" :aria-pressed="tool===t.id&&!reviewed" :class="{active:tool===t.id&&!reviewed}" :disabled="unavailable(t.id)" @click="onTool(t.id)"><div class="tool-icon"><component :is="t.icon" :size="21"/></div><div><b>{{t.name}}</b><small>{{t.description}}</small></div><span class="tool-cost" :class="{free:freeTool(t.id)}">{{freeTool(t.id)?'免费':t.cost+' EP'}}</span></button>
        </div>
        <div v-if="view==='photo'" class="image-workarea">
          <ImageCanvas :key="question.question_id" :image="question.image" :token="token" :targets="annotatedTargets" :selected-id="selected?.target_id" :interactive="!reviewed" :show-all="reviewed" :overlay-images="overlays" @select="chooseTarget" @hover="onHover"/>
          <div v-if="question.image_credit" class="photo-credit">图片：{{question.image_credit.author}} · <a v-if="question.image_credit.license_url" :href="question.image_credit.license_url" target="_blank" rel="noopener noreferrer">{{question.image_credit.license}}</a><span v-else>{{question.image_credit.license}}</span></div>
          <div v-if="!reviewed" class="photo-instruction"><ScanSearch :size="16"/> {{tool==='match'?'选择一个目标，打开它的视觉参考图':'轻触照片中的目标，或从列表选择。缩放与观察免费。'}}</div>
        </div>
        <Suspense v-else-if="view==='match'&&match"><MatchPanel :match="match" :image="question.image" :token="token" @back="view='photo'"/><template #fallback><div class="asset-state">载入比较工作区…</div></template></Suspense>
        <Suspense v-else-if="view==='terrain'&&terrain"><TerrainPanel :terrain="terrain" :token="token" :demo="demo" @back="view='photo'"/><template #fallback><div class="asset-state">载入地形工作区…</div></template></Suspense>
        <div class="evidence-panel">
          <button class="evidence-heading" @click="cluesExpanded=!cluesExpanded" :aria-expanded="cluesExpanded"><div><BookOpen :size="18"/><h2>{{reviewed?'完整专业知识':'已解锁线索'}}</h2><span class="count-pill">{{inspections.length}}</span></div><span class="small dim">{{matches.length}} 个参考 · {{terrain?'地形已开':'地形未开'}}</span><ChevronUp v-if="cluesExpanded" :size="19"/><ChevronDown v-else :size="19"/></button>
          <div v-if="cluesExpanded" class="evidence-body">
           <div v-if="!inspections.length&&!matches.length&&!terrain" class="empty-evidence"><ScanSearch :size="22"/><span>还没有解锁线索<br/><small>可以直接观察和定位，或使用上方工具获取证据。</small></span></div>
           <div v-if="inspections.length" class="clue-tabs" aria-label="已解锁的鉴定"><button v-for="(c,i) in inspections" :key="c.knowledge_id" class="evidence-chip" :class="{active:clue?.knowledge_id===c.knowledge_id}" @click="selectClue(c)"><span class="mono">{{String(i+1).padStart(2,'0')}}</span>{{c.title||c.label}}</button></div>
           <CluePanel v-if="clue" :clue="clue" :image="question.image" :target="selected??undefined" :token="token" :demo="demo"/>
           <div v-if="matches.length||terrain" class="clue-actions"><button v-for="(m,i) in matches" :key="m.match_id" class="btn ghost small" @click="selectMatch(m)"><GitCompareArrows :size="15"/> 参考图 {{i+1}} · 免费复看</button><button v-if="terrain" class="btn ghost small" @click="view='terrain'"><Mountain :size="15"/> 三维地形 · 免费复看</button></div>
           <ReviewLayers v-if="reviewed&&review" v-model="layers" :annotations="currentAnnotations"/>
           <details v-if="reviewed&&review?.provenance" class="provenance"><summary>来源与许可 · 模型版本</summary><pre>{{JSON.stringify(review.provenance,null,2)}}</pre></details>
          </div>
        </div>
      </div>
      <div class="splitter" role="separator" tabindex="0" aria-label="调整左右工作区宽度" aria-orientation="vertical" :aria-valuenow="split" :aria-valuemin="36" :aria-valuemax="64" @pointerdown="resizeStart" @pointermove="resizingMove" @pointerup="resizeEnd" @pointercancel="resizeEnd" @keydown="separatorKey"><span/></div>
      <aside class="right-panel">
       <Suspense><WorldMap :position="effectiveGuess" :actual="actual" :locked="reviewed" :busy="uiBusy" @pick="pick" @submit="submit" @photo="jumpPhoto"/><template #fallback><div class="asset-state">载入世界地图…</div></template></Suspense>
       <ScorePanel v-if="score" :score="score" :demo="tutorial" :last="roundIndex+1===totalQuestions" :pending="uiBusy" :explanation="review?.explanation" @next="goNext"/>
       <div v-else class="investigation-note">
         <Zap :size="16"/> <span>每保留 1 EP，结算加 10 分</span>
         <strong class="mono">+{{remaining*10}} 分</strong>
       </div>
       <div v-if="reviewed&&review" class="review-tools-note"><div class="section-title"><Flag :size="16"/><h3>操作记录</h3></div><div v-if="(review.tool_usage?.length??0)>0" class="small dim">{{review.tool_usage?.length}} 次工具调用 · 全部结果现已免费</div><div v-else class="small dim">未付费使用工具，结果已开放。</div><ul v-if="review.tool_usage?.length"><li v-for="(t,i) in review.tool_usage as any[]" :key="i">{{t.tool??t.action??t.tool_type}} · {{t.charged_ep??t.cost??0}} EP</li></ul></div>
      </aside>
    </div>
    <nav v-if="question&&!loading" class="desk-nav" aria-label="工作区快捷导航">
      <button @click="jumpPhoto"><ScanSearch :size="18"/>照片</button>
      <button @click="jumpClues"><BookOpen :size="18"/>线索 {{inspections.length}}</button>
      <button @click="jumpMap"><MapPin :size="18"/>地图</button>
      <button v-if="score" @click="focusSection('.score-panel')"><Flag :size="18"/>结果</button>
    </nav>
  </main>
  <footer class="app-footer"><span>GeoLens · 计算机视觉地理推理</span><span>阶段一 / 模拟结果 · 无在线模型推理</span></footer>
  <ConfirmDialog :open="!!pending" :title="dialogTitle" :message="dialogMessage" :confirm-text="dialogConfirm" :busy="uiBusy" :error="dialogError" @cancel="closeConfirm" @confirm="confirm"/>
 </div>
</template>
