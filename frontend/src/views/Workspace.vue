<script setup lang="ts">
import { computed,ref,watch,onMounted,onBeforeUnmount,nextTick,defineAsyncComponent } from 'vue'
import { useRoute,useRouter } from 'vue-router'
import { X,ArrowLeft,Minus,ChevronRight,ChevronLeft,Home,PanelRightClose,PanelRightOpen } from 'lucide-vue-next'
import {space} from '../space'
import CurvedDial from '../components/CurvedDial.vue'
import ImageCanvas from '../components/ImageCanvas.vue'
import CluePanel from '../components/CluePanel.vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import ReviewLayers from '../components/ReviewLayers.vue'
import ScorePanel from '../components/ScorePanel.vue'
import {request} from '../api/client'
import {useOverlays} from '../composables/useOverlays'
import {unavailableMatchText} from '../composables/evidenceText'
import {game,clearGame,openGame,unlock,submitGuess,nextQuestion,errText,refreshReview} from '../stores/game'
import type {Review,Clue,Match,Terrain,Target,Position,Score} from '../types'
const MatchPanel=defineAsyncComponent(()=>import('../components/MatchPanel.vue'))
const TerrainPanel=defineAsyncComponent(()=>import('../components/TerrainExperience.vue'))
const router=useRouter(),route=useRoute(),tutorial=computed(()=>!!route.meta.tutorial)
type Tool='inspect'|'match'|'terrain'
const tutorialData=ref<Review|null>(null),tutorialLoading=ref(false),tutorialError=ref(''),tutorialInspections=ref<Clue[]>([]),tutorialMatches=ref<Match[]>([]),tutorialTerrain=ref<Terrain|null>(null),tutorialScore=ref<Score|null>(null),step=ref(0),stepDone=ref(true)
const question=computed(()=>tutorial.value?tutorialData.value?.question??null:game.question)
// Tutorial is a free practice session, not necessarily simulated evidence.
const demo=computed(()=>question.value?.data_mode==='demo')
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
const selected=ref<Target|null>(null),activeTool=ref<Tool|null>(null),focusTool=ref('inspect'),view=ref<'photo'|'inspect'|'match'|'terrain'|'annotations'>('photo'),clue=ref<Clue|null>(null),match=ref<Match|null>(null),guess=ref<Position|null>(null),layers=ref<string[]>(['detections']),pending=ref<{action:Tool|'submit';target?:Target}|null>(null),dialogError=ref(''),autoConfirm=ref(false)
const uiBusy=computed(()=>!tutorial.value&&game.pending)
const pin=ref(false),message=ref(''),skip=ref(false),manual=ref<Target|null>(null),results=ref(false),dialCollapsed=ref(false),mapReveal=ref(false),lastAnalysisFocus=ref<Tool>('inspect')
const pageTools=[{id:'inspect' as const,label:'点击推理',cost:10},{id:'match' as const,label:'特征比较',cost:25},{id:'terrain' as const,label:'立体地形',cost:40}]
const guides=[
 {title:'观察照片',text:'中央照片不随地球移动。先观察场景，也可滚轮或双指放大、拖动照片。',region:'photo'},
 {title:'选择目标',text:'在照片内单击有推理价值的物体，选中后才能分析。',region:'photo'},
 {title:'点击推理',text:'在右侧拨轮滚动切换到「点击推理」，点击文字打开鉴定。',region:'dial'},
 {title:'特征比较',text:'拨轮切换到「特征比较」，点击文字查看所选目标的真实参考全图；可切换裁剪区域，只有几何验证通过才绘制对应线。',region:'dial'},
 {title:'立体地形',text:'切换并点击「立体地形」，可看照片三维或15×15 km地形。拖动旋转；指北针实时联动，顶部可增强起伏。',region:'dial'},
 {title:'重新查看证据',text:'再次点击拨轮中的「点击推理」或「特征比较」，直接复看已解锁的结果。',region:'dial'},
 {title:'收起照片',text:'点击照片右上角收起图标，红色图钉将固定在屏幕中央。',region:'collapse'},
 {title:'移动地图',text:'拖动、缩放地图，让图钉对准你推测的位置。点击右下角图层按钮切换可用的卫星图、国家边界图或30类气候图；未配置的国家边界图不会显示。切换保持视角不变，免费使用。',region:'map'},
 {title:'确认定位',text:'拨轮选中「确认定位」时会自动显示定位提示，地图仍可拖动。点击确认当前坐标后才提交；点击图钉可恢复照片。',region:'pin'},
 {title:'查看结果',text:'地图先显示猜测与真实地点、两点距离，再在同页展示证据与得分。本教程点击「完成教程」返回首页。正式游戏五题满分5000，完成整轮自动匿名排名；右侧拨轮进入下一题。',region:'result'}
]
const guideCurrent=computed(()=>guides[step.value])
const tutorialTool=computed<Tool|null>(()=>step.value===2?'inspect':step.value===3?'match':step.value===4?'terrain':null)
const tutorialRevisit=computed(()=>tutorial.value&&step.value===5)
const canDial=computed(()=>!tutorial.value||tutorialTool.value!==null||tutorialRevisit.value||step.value===8||step.value===9)
const dialItems=computed(()=>{
 const items=pageTools.map(t=>({id:t.id as string,label:t.label,detail:tutorial.value?undefined:reviewed.value?'复盘':(t.id==='inspect'?inspections.value.length:t.id==='match'?matches.value.length:terrain.value?1:0)?'已解锁 · '+(t.id==='inspect'?inspections.value.length:t.id==='match'?matches.value.length:1):t.cost+' EP',blocked:!!(tutorial.value&&!tutorialRevisit.value&&step.value!==9&&tutorialTool.value!==t.id)}))
 if(reviewed.value){items.push({id:'annotations',label:'算法标注',detail:undefined,blocked:tutorial.value&&step.value!==9},{id:'result',label:'结果复盘',detail:undefined,blocked:tutorial.value&&step.value!==9});if(!tutorial.value)items.push({id:'next',label:roundIndex.value+1===totalQuestions.value?'整局结算':'进入下一题',detail:'本题已完成',blocked:false})}
 else items.push({id:'submit',label:'确认定位',detail:tutorial.value?undefined:pin.value?'锁定坐标':'自动进入地图',blocked:tutorial.value&&step.value!==8})
 return items
})
const canPhoto=computed(()=>!tutorial.value||[0,1,2,3,4,5,6,8,9].includes(step.value))
const canSelect=computed(()=>!tutorial.value||[1,2,3].includes(step.value))
const canCollapse=computed(()=>!tutorial.value||step.value===6||step.value===8)
const canPin=computed(()=>!tutorial.value||step.value===8)
const locationPrompt=computed(()=>pin.value&&!reviewed.value&&canPin.value&&!results.value)
const focusBackdrop=computed(()=>!!question.value&&!loading.value&&!pin.value&&!results.value)
const photoStyle=computed(()=>{const img=question.value?.image;const ratio=img?img.width/Math.max(img.height,1):1.5;return {'--photo-height':(72*ratio)+'dvh','--photo-ratio':String(ratio)}})
function cost(id:Tool){return pageTools.find(t=>t.id===id)?.cost??0}
function hasMatch(t?:Target|null){return t?matches.value.find(m=>m.source_target_id===t.target_id):matches.value[0]}
function hasClue(t?:Target|null){return t?inspections.value.find(c=>c.target_id===t.target_id||t.knowledge_id&&c.knowledge_id===t.knowledge_id):inspections.value[0]}
function freeTool(id:Tool){return tutorial.value||reviewed.value||(id==='inspect'&&!!selected.value&&!!hasClue(selected.value))||(id==='match'&&!!selected.value&&!!hasMatch(selected.value))||(id==='terrain'&&!!terrain.value)}
let moveStart=0
watch(step,n=>{
 if(!tutorial.value)return
 stepDone.value=n===0||n===9
 space.tutorialAllowMap=n===7||n===9
 space.tutorialAllowLayer=n===7||n===9
 if(n===7)moveStart=space.moveVersion
 if(n===2||n===3||n===4){activeTool.value=null;view.value='photo';pin.value=false;dialCollapsed.value=false;focusTool.value=n===2?'inspect':n===3?'match':'terrain'}
 if(n===5||n===6){view.value='photo';activeTool.value=null;pin.value=false}
 if(n===8){focusTool.value='submit';dialCollapsed.value=false}
 if(n===9){stepDone.value=!!score.value;results.value=true}
}, {immediate:true})
watch(()=>space.moveVersion,n=>{if(tutorial.value&&step.value===7&&n>moveStart)stepDone.value=true})
function completeTutorial(){if(!tutorial.value||step.value!==9||!stepDone.value)return;space.score=null;router.push('/')}
function advance(){if(!tutorial.value||!stepDone.value)return;if(step.value===9)completeTutorial();else step.value++}
async function loadTutorial(){tutorialLoading.value=true;tutorialError.value='';try{tutorialData.value=await request<Review>('/tutorial');if(!tutorialData.value.question)throw Error('新手示例数据缺失')}catch(e){tutorialError.value=errText(e)}finally{tutorialLoading.value=false}}
async function init(){if(tutorial.value){clearGame();await loadTutorial()}else{await openGame(true);if(game.session?.status==='finished')router.replace('/summary')}}
function resetUI(){manual.value=null;mapReveal.value=false;results.value=false;pin.value=reviewed.value;message.value='';selected.value=null;activeTool.value=null;focusTool.value='inspect';lastAnalysisFocus.value='inspect';view.value='photo';clue.value=null;match.value=null;guess.value=null;pending.value=null;autoConfirm.value=false;layers.value=['detections'];dialogError.value='';dialCollapsed.value=false}
watch(()=>question.value?.question_id,resetUI)
onMounted(init)
function returnPhoto(){view.value='photo';activeTool.value=null;message.value='';pin.value=false;results.value=false;if(focusTool.value==='submit')focusTool.value=lastAnalysisFocus.value}
function enterLocation(){pin.value=true;results.value=false;activeTool.value=null;view.value='photo';message.value=''}
function focusChanged(id:string){
 if(uiBusy.value||pending.value)return
 const was=focusTool.value
 focusTool.value=id
 if(pageTools.some(t=>t.id===id))lastAnalysisFocus.value=id as Tool
 if(id==='submit'&&canPin.value&&!reviewed.value){enterLocation();return}
 if(was==='submit'&&pin.value&&!reviewed.value&&id!=='submit'){returnPhoto();focusTool.value=id}
}
function select(t:Target){
 if(!canSelect.value||(reviewed.value&&!['inspect','match'].includes(activeTool.value??'')))return
 manual.value=t.target_id.startsWith('manual:')?t:null;selected.value=t;message.value=''
 if(tutorial.value&&step.value===1){
  if(t.inspect_available&&t.match_available)stepDone.value=true
  else message.value='请选择包含两类分析资料的对象。'
  return
 }
 if(activeTool.value==='inspect'||activeTool.value==='match')chooseTarget(activeTool.value,t)
}
function analyze(id:string,wasFocused=true){
 if(!canDial.value||uiBusy.value||mapReveal.value)return
 if(id==='submit'){
  if(!canPin.value||reviewed.value)return
  if(!pin.value){enterLocation();focusTool.value='submit';return}
  if(wasFocused)submit();return
 }
 if(id==='next'&&reviewed.value&&!tutorial.value&&!mapReveal.value){void goNext();return}
 if(id==='result'&&reviewed.value){mapReveal.value=false;results.value=true;pin.value=true;return}
 if(id==='annotations'&&reviewed.value){results.value=false;pin.value=false;activeTool.value=null;view.value='annotations';return}
 if(!pageTools.some(t=>t.id===id)||tutorial.value&&!tutorialRevisit.value&&step.value!==9&&tutorialTool.value!==id)return
 const kind=id as Tool
 results.value=false;pin.value=false;activeTool.value=kind;focusTool.value=id;message.value=''
 if(kind==='terrain'){
  if(!question.value?.terrain_available){returnPhoto();message.value='题库未提供立体地形。';return}
  if(terrain.value){view.value='terrain';markToolDone(kind);return}
  if(!freeTool(kind)&&remaining.value<cost(kind)){message.value='剩余点数不足。';activeTool.value=null;return}
  openConfirm(kind);return
 }
 view.value='photo'
 if(reviewed.value&&!selected.value){const t=question.value?.interactive_targets.find(t=>kind==='inspect'?!!hasClue(t):!!hasMatch(t));if(t)selected.value=t}
 if(!selected.value){
  if(kind==='inspect'&&inspections.value[0]){selectClue(inspections.value[0]);markToolDone(kind);return}
  if(kind==='match'&&matches.value[0]){selectMatch(matches.value[0]);markToolDone(kind);return}
  message.value='请在原图中选择一个目标';return
 }
 chooseTarget(kind,selected.value)
}
function markToolDone(id:Tool){if(tutorial.value&&(tutorialTool.value===id||tutorialRevisit.value))stepDone.value=true}
function chooseTarget(kind:'inspect'|'match',t:Target){
 selected.value=t
 if(kind==='inspect'){
  const known=hasClue(t);if(known){clue.value=known;view.value='inspect';markToolDone(kind);return}
  if(!t.inspect_available){message.value='该目标暂无鉴定资料，请选择其他对象';return}
 }else{
  const known=hasMatch(t);if(known){match.value=known;view.value='match';markToolDone(kind);return}
  if(!t.match_available){message.value=t.match_status?unavailableMatchText(t.match_status)+' 未消耗 EP。':'该目标暂无比较资料，请选择其他对象';return}
 }
 if(!freeTool(kind)&&remaining.value<cost(kind)){message.value='剩余点数不足';return}
 openConfirm(kind,t)
}
function openConfirm(action:Tool|'submit',target?:Target){dialogError.value='';skip.value=false;autoConfirm.value=action!=='submit'&&(tutorial.value||reviewed.value||localStorage.getItem('geolens-skip-cost')==='1');pending.value={action,target}
 if(autoConfirm.value)void confirm()}
function closeConfirm(){if(uiBusy.value)return;const action=pending.value?.action;pending.value=null;autoConfirm.value=false;dialogError.value='';if(action!=='submit'){activeTool.value=null;view.value='photo'}}
const dialogTitle=computed(()=>pending.value?.action==='submit'?'确认你的定位':pending.value?.action==='inspect'?'鉴定目标':pending.value?.action==='match'?'解锁特征比较':'解锁立体地形')
const dialogCost=computed(()=>pending.value&&pending.value.action!=='submit'?cost(pending.value.action):0)
const dialogMessage=computed(()=>pending.value?.action==='submit'?'锁定 '+guess.value?.latitude.toFixed(4)+'°, '+guess.value?.longitude.toFixed(4)+'° 并查看结果？':tutorial.value?'查看练习资料':'本次消耗 '+dialogCost.value+' EP，已解锁内容可重复查看。')
const dialogConfirm=computed(()=>pending.value?.action==='submit'?'确认定位':'确认')
function tutorialClue(t:Target){return tutorialData.value?.inspections?.find(c=>c.target_id===t.target_id||c.knowledge_id===t.knowledge_id)}
function tutorialMatch(t:Target){const all=tutorialData.value?.matches;return (Array.isArray(all)?all:Object.values(all??{})).find(c=>c.source_target_id===t.target_id)}
function haversine(a:Position,b:Position){const r=Math.PI/180;const d1=(b.latitude-a.latitude)*r,d2=(b.longitude-a.longitude)*r;const val=Math.sin(d1/2)**2+Math.cos(a.latitude*r)*Math.cos(b.latitude*r)*Math.sin(d2/2)**2;return 6371*2*Math.asin(Math.min(1,Math.sqrt(val)))}
async function confirm(){
 const p=pending.value;if(!p)return;dialogError.value=''
 try{
  if(p.action==='submit'){
   if(!guess.value)throw Error('请先定位')
   if(tutorial.value){
    const ans=tutorialData.value?.answer;if(!ans)throw Error('示例答案缺失')
    const distance=haversine(guess.value,ans),points=Math.round(900*Math.exp(-distance/2000));tutorialScore.value={question_id:question.value!.question_id,player_position:guess.value,true_position:ans,distance_km:distance,location_score:points,ep_bonus:0,total_score:points}
    stepDone.value=true
   }else await submitGuess(guess.value)
   view.value='photo';activeTool.value=null;clue.value=null;await nextTick();if(tutorial.value)results.value=true
  }else if(p.action==='inspect'&&p.target){
   let result:Clue
   if(tutorial.value){const c=tutorialClue(p.target);if(!c)throw Error('此目标暂无示例鉴定数据');result=c;if(!tutorialInspections.value.some(x=>x.knowledge_id===result.knowledge_id))tutorialInspections.value.push(result)}
   else if(reviewed.value){const c=hasClue(p.target);if(!c)throw Error('未找到鉴定内容');result=c}
   else result=await unlock('inspect',p.target.target_id) as Clue
   clue.value=result;view.value='inspect';markToolDone('inspect')
  }else if(p.action==='match'&&p.target){
   let result:Match
   if(tutorial.value){const m=tutorialMatch(p.target);if(!m)throw Error('此目标没有示例参考图');result=m;if(!tutorialMatches.value.some(x=>x.match_id===result.match_id))tutorialMatches.value.push(result)}
   else if(reviewed.value){const m=hasMatch(p.target);if(!m)throw Error('未找到匹配内容');result=m}
   else result=await unlock('match',p.target.target_id) as Match
   match.value=result;view.value='match';markToolDone('match')
  }else if(p.action==='terrain'){
   if(tutorial.value){if(!tutorialData.value?.terrain)throw Error('此示例无地形');tutorialTerrain.value=tutorialData.value.terrain}
   else if(!reviewed.value)await unlock('terrain')
   view.value='terrain';markToolDone('terrain')
  }
  if(p.action!=='submit'&&skip.value&&!tutorial.value)localStorage.setItem('geolens-skip-cost','1')
  pending.value=null;autoConfirm.value=false
 }catch(e){autoConfirm.value=false;if(!tutorial.value&&game.session?.status==='review'&&p.action==='submit'){pending.value=null;await refreshReview()}else dialogError.value=errText(e)}
}
function closeResult(){results.value=false;pin.value=!tutorial.value&&matchMedia('(max-width:760px) and (orientation:portrait)').matches;view.value='photo'}
function collapsePhoto(){if(!canCollapse.value)return;enterLocation();focusTool.value='submit';dialCollapsed.value=false;if(tutorial.value&&step.value===6)stepDone.value=true}
function submit(){
 if(!pin.value||!canPin.value||!space.ready||reviewed.value)return
 const position=space.readCenter?.();if(!position)return;guess.value={...position};openConfirm('submit')
}
function key(e:KeyboardEvent){
 if(e.key!=='Escape'||pending.value)return
 if(tutorial.value){if((tutorialTool.value!==null&&view.value!=='photo')||(step.value===8&&pin.value))returnPhoto();return}
 if(results.value){results.value=false;return}
 if(view.value!=='photo'||pin.value||activeTool.value)returnPhoto()
}
onMounted(()=>document.addEventListener('keydown',key))
let revealTimer:ReturnType<typeof setTimeout>|undefined
watch(score,value=>{
 clearTimeout(revealTimer);space.score=value;pin.value=!!value;mapReveal.value=false;results.value=false
 if(value){focusTool.value='result';dialCollapsed.value=false
  if(tutorial.value){results.value=true;return}
  mapReveal.value=true
  revealTimer=setTimeout(()=>{mapReveal.value=false;results.value=true},matchMedia('(prefers-reduced-motion: reduce)').matches?700:1750)
 }
},{immediate:true})
onBeforeUnmount(()=>{document.removeEventListener('keydown',key);clearTimeout(revealTimer);space.score=null;space.tutorialAllowMap=true;space.tutorialAllowLayer=true})
async function goNext(){if(tutorial.value){completeTutorial();return}try{await nextQuestion();window.scrollTo(0,0);if(game.session?.status==='finished')router.push('/summary')}catch{}}
function selectClue(c:Clue){clue.value=c;selected.value=question.value?.interactive_targets.find(t=>t.target_id===c.target_id)??null;results.value=false;pin.value=false;view.value='inspect';activeTool.value='inspect';markToolDone('inspect')}
function selectMatch(m:Match){selected.value=question.value?.interactive_targets.find(t=>t.target_id===m.source_target_id)??null;results.value=false;pin.value=false;match.value=m;view.value='match';activeTool.value='match';markToolDone('match')}
const currentAnnotations=computed(()=>reviewed.value?review.value?.annotations??{}:{})
const annotatedTargets=computed<Target[]>(()=>{
 if(!reviewed.value||!question.value||((activeTool.value==='inspect'||activeTool.value==='match')&&view.value==='photo'))return [...(question.value?.interactive_targets??[]),...(manual.value?[manual.value]:[])]
 const result:Target[]=[]
 for(const key of ['detections','instances','ocr']){
 if(!layers.value.includes(key))continue
 const arr=currentAnnotations.value[key] as any[]|undefined
 for(const [i,obj] of (arr??[]).entries()){const polygon=obj.polygon??(Array.isArray(obj.mask)?obj.mask:obj.mask?.polygon);const bbox=obj.bbox??(polygon?.length?[Math.min(...polygon.map((p:number[])=>p[0])),Math.min(...polygon.map((p:number[])=>p[1])),Math.max(...polygon.map((p:number[])=>p[0])),Math.max(...polygon.map((p:number[])=>p[1]))]:null);if(!bbox)continue
 result.push({target_id:String(obj.target_id??obj.detection_id??obj.instance_id??obj.ocr_id??(key+'-'+i)),label:obj.class_name??obj.recognized_text,geometry_type:polygon?'polygon':'bbox',bbox,polygon,polygons:obj.polygons,mask_runs:obj.mask_runs,area_pixels:obj.area_pixels,inspect_available:false,match_available:false})
 }
 }
 return result
})
const semanticUrl=computed(()=>{if(!layers.value.includes('semantic'))return undefined;const x:any=currentAnnotations.value.semantic;return typeof x==='string'?x:x?.url??x?.image?.url??x?.resource??x?.segmentation_resource})
const overlayPaths=computed<string[]>(()=>[...(semanticUrl.value?[semanticUrl.value]:[]),...(layers.value.includes('instances')?((currentAnnotations.value.instances as any[]|undefined)??[]).flatMap(x=>typeof x.mask==='string'?[x.mask]:typeof x.mask?.url==='string'?[x.mask.url]:[]):[])])
const overlays=useOverlays(overlayPaths,token)
</script>
<template>
 <main class="stage" :class="{tutorial,'tools-folded':dialCollapsed,'focus-backdrop-on':focusBackdrop,'review-map':results&&!tutorial,'map-reveal':mapReveal,'photo-open':!pin&&!results,'is-reviewed':reviewed}">
  <div class="focus-backdrop" aria-hidden="true"></div>
  <header class="spatial-hud">
   <router-link to="/" class="home-return glass" aria-label="返回主页"><Home :size="20"/></router-link>
   <div v-if="!tutorial" class="game-status"><span class="round-status mono">{{roundIndex+1}} / {{totalQuestions}} · {{game.session?.total_score??0}} / 5000 分</span><strong class="ep-status mono">{{remaining}} <small>EP</small></strong></div>
  </header>
  <div v-if="loading" class="glass center" role="status">加载现场…</div>
  <div v-else-if="!question" class="glass center" role="alert">{{globalError}} <button class="btn" @click="init">重试</button></div>
  <template v-else>
   <div v-if="tutorial" class="tutorial-veil" :class="{'map-step':step===7||step===9}" aria-hidden="true"></div>
   <section v-if="tutorial" class="tutorial-guide glass" :class="'guide-'+guideCurrent.region" aria-live="polite">
    <div><small class="guide-counter mono">教程 {{String(step+1).padStart(2,'0')}} / {{guides.length}}</small><h2>{{guideCurrent.title}}</h2><p>{{guideCurrent.text}}</p></div><button class="guide-next" :disabled="!stepDone||uiBusy" @click="advance">{{step===guides.length-1?'完成教程':'下一步'}}<ChevronRight :size="16"/></button>
   </section>
   <Transition name="fold">
    <section v-show="!pin&&!results" class="scene center spatial-scene" :class="{wide:view==='match'||view==='terrain'||view==='annotations',insight:view==='inspect',original:view==='photo','tutorial-focus':tutorial&&canPhoto}" :style="view==='photo'?photoStyle:undefined" :inert="!canPhoto">
     <div v-show="view==='photo'" class="original-photo" :inert="tutorial&&![0,1,2,3,5,6,8,9].includes(step)">
      <ImageCanvas :key="question.question_id" :image="question.image" :token="token" :targets="annotatedTargets" :selected-id="selected?.target_id" :interactive="!reviewed||activeTool==='inspect'||activeTool==='match'" :selectable="canSelect" frameless :show-all="reviewed&&!activeTool" :overlay-images="overlays" @select="select"/>
     </div>
     <button v-if="view!=='photo'" class="evidence-collapse glass" type="button" aria-label="收起证据，返回原图" @click="returnPhoto"><Minus :size="20"/></button>
     <div v-if="view==='inspect'&&clue" class="insight-view result-pane"><header class="result-heading"><button class="btn ghost" @click="returnPhoto"><ArrowLeft :size="16"/>返回原图</button><h2>点击推理</h2></header><div v-if="inspections.length>1&&!reviewed" class="tool-history"><button v-for="c in inspections" :key="c.knowledge_id" :class="{active:clue?.knowledge_id===c.knowledge_id}" @click="selectClue(c)">{{c.title||c.label}}</button></div><CluePanel :clue="clue" :image="question.image" :target="selected??undefined" :token="token" :demo="demo"/></div>
     <div v-if="view==='match'&&match"><div v-if="matches.length>1&&!reviewed" class="tool-history"><button v-for="(m,i) in matches" :key="m.match_id" :class="{active:match?.match_id===m.match_id}" @click="selectMatch(m)">参考图 {{i+1}}</button></div><MatchPanel :key="match.match_id" :match="match" :demo="demo" :image="question.image" :token="token" @back="returnPhoto"/></div>
     <TerrainPanel v-if="view==='terrain'&&terrain" :terrain="terrain" :token="token" :demo="demo" @back="returnPhoto"/>
     <div v-if="view==='annotations'&&reviewed" class="result-pane"><header class="result-heading"><button class="btn ghost" @click="returnPhoto"><ArrowLeft :size="16"/>返回原图</button><h2>算法标注</h2></header><ImageCanvas :image="question.image" :token="token" :targets="annotatedTargets" :overlay-images="overlays" :interactive="false" show-all label="实际算法图层"/><ReviewLayers v-if="review" v-model="layers" :annotations="currentAnnotations"/><details v-if="review?.provenance" class="provenance"><summary>来源与许可 · 模型版本</summary><pre>{{JSON.stringify(review.provenance,null,2)}}</pre></details></div>
     <button v-if="view==='photo'" class="photo-collapse" type="button" aria-label="收起照片" :disabled="!canCollapse" @click.stop="collapsePhoto"><Minus :size="20"/></button>
    </section>
   </Transition>
   <div class="tool-wheel" :class="{'tutorial-focus':tutorial&&canDial,'dial-collapsed':dialCollapsed}" :inert="tutorial&&!canDial">
    <CurvedDial v-if="!dialCollapsed" :model-value="focusTool" @update:model-value="focusChanged" :items="dialItems" :active="results?'result':pin?'submit':view==='annotations'?'annotations':activeTool" :disabled="uiBusy||!canDial||mapReveal" label="证据与定位工具拨轮" @activate="analyze"/>
    <button class="dial-fold glass" :aria-label="dialCollapsed?'展开工具栏':'收起工具栏'" :aria-expanded="!dialCollapsed" @click="dialCollapsed=!dialCollapsed"><PanelRightOpen v-if="dialCollapsed" :size="19"/><PanelRightClose v-else :size="19"/></button>
   </div>
   <div v-if="pin&&!reviewed" class="pin-anchor" :class="{'tutorial-focus':tutorial&&canPin,'pin-disabled':!canPin}">
    <button class="pin-button" aria-label="恢复照片" :disabled="!canPin" @click.stop="returnPhoto">
      <svg width="46" height="58" viewBox="0 0 46 58" aria-hidden="true"><path fill="#ed3e42" stroke="white" stroke-width="1.4" d="M23 57C19 45 1 36 1 23a22 22 0 1 1 44 0C45 36 27 45 23 57Z"/><circle cx="23" cy="23" r="8" fill="white"/></svg><span class="pin-tip" aria-hidden="true"></span>
    </button>
   </div>
   <section v-if="locationPrompt" class="location-prompt" :class="{'tutorial-focus':tutorial}" aria-label="定位预览">
    <div class="location-prompt-copy"><span class="location-kicker">锁定坐标</span><strong class="location-coordinates mono">{{space.center?space.center.latitude.toFixed(4)+'°, '+space.center.longitude.toFixed(4)+'°':'地图加载中…'}}</strong><p>拖动地图，将图钉对准目的地。</p></div>
    <div class="location-prompt-actions"><button class="location-back" @click="returnPhoto">返回照片</button><button class="location-ok" :disabled="!space.ready||uiBusy" @click="submit">确认当前位置 <ChevronRight :size="16"/></button></div>
   </section>
   <p v-if="question.image_credit" class="scene-credit">照片：{{question.image_credit.author}} · <a v-if="question.image_credit.license_url" :href="question.image_credit.license_url" target="_blank" rel="noopener noreferrer">{{question.image_credit.license}}</a><span v-else>{{question.image_credit.license}}</span><span v-if="demo"> · 模拟分析</span></p>
   <div v-if="message" class="spatial-message glass" role="status">{{message}}</div>
   <div v-if="globalError&&!pending" class="spatial-message glass" role="alert">{{globalError}} <button v-if="reviewed" @click="refreshReview">重试</button></div>
   <div v-if="score&&(mapReveal||results||pin)&&!tutorial" class="result-map-legend" role="status"><span><i class="guess-dot"/>你的定位</span><span><i class="actual-dot"/>真实地点</span><strong>{{score.distance_km.toFixed(1)}} km</strong><button aria-label="重新显示两个定位点" @click="space.fitResult?.()">回到两点</button></div>
   <section v-if="score&&results" class="center glass spatial-report" :class="{'tutorial-focus':tutorial&&step===9}" :inert="tutorial&&step!==9">
    <button v-if="!tutorial||step===9" class="disc glass collapse" aria-label="收起结果" @click="closeResult"><X/></button>
    <ScorePanel :score="score" :demo="tutorial" :last="roundIndex+1===totalQuestions" :pending="uiBusy" :hide-next="true"  :technical-effects="review?.technical_effects" :explanation="review?.review_variants?.short??review?.explanation" @next="goNext"/>
    <p v-if="!tutorial" class="next-wheel-hint">在右侧拨轮选择「{{roundIndex+1===totalQuestions?'整局结算':'进入下一题'}}」继续。</p>
   </section>
  </template>
  <ConfirmDialog :open="!!pending&&!autoConfirm" :title="dialogTitle" :message="dialogMessage" :confirm-text="dialogConfirm" :busy="uiBusy" :error="dialogError" @cancel="closeConfirm" @confirm="confirm">
   <label v-if="!tutorial&&pending?.action!=='submit'"><input type="checkbox" v-model="skip"/> 今后不再提示工具消耗</label>
  </ConfirmDialog>
 </main>
</template>
