<script setup lang="ts">
import { computed,ref,watch,onMounted,onBeforeUnmount,nextTick,defineAsyncComponent } from 'vue'
import { useRoute,useRouter } from 'vue-router'
import { BookOpen,ScanSearch,GitCompareArrows,Mountain,X,MapPin,ArrowLeft,Minus,Info,ChevronRight } from 'lucide-vue-next'
import {space} from '../space'
import CurvedDial from '../components/CurvedDial.vue'
import ImageCanvas from '../components/ImageCanvas.vue'
import CluePanel from '../components/CluePanel.vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import ReviewLayers from '../components/ReviewLayers.vue'
import ScorePanel from '../components/ScorePanel.vue'
import {request} from '../api/client'
import {useOverlays} from '../composables/useOverlays'
import {game,openGame,unlock,submitGuess,nextQuestion,errText,refreshReview} from '../stores/game'
import type {Review,Clue,Match,Terrain,Target,Position,Score} from '../types'
const MatchPanel=defineAsyncComponent(()=>import('../components/MatchPanel.vue'))
const TerrainPanel=defineAsyncComponent(()=>import('../components/TerrainPanel.vue'))
const router=useRouter(),route=useRoute(),tutorial=computed(()=>!!route.meta.tutorial)
type Tool='inspect'|'match'|'terrain'
const tutorialData=ref<Review|null>(null),tutorialLoading=ref(false),tutorialError=ref(''),tutorialInspections=ref<Clue[]>([]),tutorialMatches=ref<Match[]>([]),tutorialTerrain=ref<Terrain|null>(null),tutorialScore=ref<Score|null>(null),step=ref(0),stepDone=ref(true)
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
const selected=ref<Target|null>(null),activeTool=ref<Tool|null>(null),focusTool=ref('inspect'),view=ref<'photo'|'inspect'|'match'|'terrain'>('photo'),clue=ref<Clue|null>(null),match=ref<Match|null>(null),guess=ref<Position|null>(null),layers=ref<string[]>(['detections']),pending=ref<{action:Tool|'submit';target?:Target}|null>(null),dialogError=ref(''),autoConfirm=ref(false)
const uiBusy=computed(()=>!tutorial.value&&game.pending)
const pin=ref(false),overview=ref<HTMLDialogElement>(),message=ref(''),skip=ref(false),manual=ref<Target|null>(null),results=ref(false)
const pinWrap=ref<HTMLElement>(),pinOpen=ref(false);let hideTimer:ReturnType<typeof setTimeout>|undefined,longTimer:ReturnType<typeof setTimeout>|undefined,longPressed=false,touchOpen=false,touchPress=false
const pageTools=[{id:'inspect' as const,label:'点击推理',cost:10},{id:'match' as const,label:'特征比较',cost:25},{id:'terrain' as const,label:'立体地形',cost:40}]
const guides=[
 {title:'观察照片',text:'中央照片不随地球移动。先观察场景，也可滚轮放大、拖动照片。',region:'photo'},
 {title:'选择目标',text:'在照片内单击有推理价值的物体，选中后才能分析。',region:'photo'},
 {title:'点击推理',text:'在右侧拨轮滚动切换到「点击推理」，点击文字打开鉴定。',region:'dial'},
 {title:'特征比较',text:'拨轮切换到「特征比较」，点击文字查看选中目标的视觉参考图。',region:'dial'},
 {title:'立体地形',text:'切换并点击「立体地形」，拖动三维网格可改变视角。',region:'dial'},
 {title:'证据总览',text:'右键背景或点击左下角「证据」，打开已收集结果，再关闭总览。',region:'evidence'},
 {title:'收起照片',text:'点击照片右上角收起图标，红色图钉将固定在屏幕中央。',region:'collapse'},
 {title:'移动地图',text:'拖动或缩放地图，让图钉尖端对准你推测的位置。',region:'map'},
 {title:'确认定位',text:'悬停图钉（触屏长按，键盘聚焦），点击「确认定位」。若单击图钉恢复照片，可再次收起。',region:'pin'},
 {title:'查看结果',text:'地图展示你的猜测与真实地点；可以复查证据。完成后返回主页。',region:'result'}
]
const guideCurrent=computed(()=>guides[step.value])
const tutorialTool=computed<Tool|null>(()=>step.value===2?'inspect':step.value===3?'match':step.value===4?'terrain':null)
const dialItems=computed(()=>pageTools.map(t=>({id:t.id,label:t.label,blocked:!!(tutorial.value&&tutorialTool.value!==t.id)})))
const canDial=computed(()=>!pin.value&&!results.value&&(!tutorial.value||tutorialTool.value!==null))
const canPhoto=computed(()=>!tutorial.value||[0,1,2,3,4,6,8,9].includes(step.value))
const canSelect=computed(()=>!tutorial.value||[1,2,3].includes(step.value))
const canOverview=computed(()=>!tutorial.value||step.value===5||step.value===9)
const canCollapse=computed(()=>!tutorial.value||step.value===6||step.value===8)
const canPin=computed(()=>!tutorial.value||step.value===8)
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
 if(n===2||n===3||n===4){activeTool.value=null;view.value='photo';pin.value=false}
 if(n===5||n===6){view.value='photo';activeTool.value=null;pin.value=false}
 if(n===9){stepDone.value=!!score.value;results.value=true}
}, {immediate:true})
watch(()=>space.moveVersion,n=>{if(tutorial.value&&step.value===7&&n>moveStart)stepDone.value=true})
function completeTutorial(){if(!tutorial.value||step.value!==9||!stepDone.value)return;overview.value?.close();hidePin(true);space.score=null;router.push('/')}
function advance(){if(!tutorial.value||!stepDone.value)return;if(step.value===9)completeTutorial();else step.value++}
async function loadTutorial(){tutorialLoading.value=true;tutorialError.value='';try{tutorialData.value=await request<Review>('/tutorial');if(!tutorialData.value.question)throw Error('新手示例数据缺失')}catch(e){tutorialError.value=errText(e)}finally{tutorialLoading.value=false}}
async function init(){if(tutorial.value)await loadTutorial();else{await openGame();if(game.session?.status==='finished')router.replace('/summary')}}
function resetUI(){manual.value=null;pin.value=reviewed.value;message.value='';selected.value=null;activeTool.value=null;focusTool.value='inspect';view.value='photo';clue.value=null;match.value=null;guess.value=null;pending.value=null;autoConfirm.value=false;layers.value=['detections'];dialogError.value='';hidePin(true)}
watch(()=>question.value?.question_id,resetUI)
onMounted(init)
function returnPhoto(){view.value='photo';activeTool.value=null;message.value='';pin.value=false;results.value=false;hidePin(true)}
function select(t:Target){
 if(!canSelect.value||reviewed.value)return
 manual.value=t.target_id.startsWith('manual:')?t:null;selected.value=t;message.value=''
 if(tutorial.value&&step.value===1){
  if(t.inspect_available&&t.match_available)stepDone.value=true
  else message.value='请选择包含两类分析资料的对象。'
  return
 }
 if(activeTool.value==='inspect'||activeTool.value==='match')chooseTarget(activeTool.value,t)
}
function analyze(id:string){
 if(!canDial.value||uiBusy.value||!pageTools.some(t=>t.id===id)||tutorial.value&&tutorialTool.value!==id)return
 const kind=id as Tool
 if(activeTool.value===kind){returnPhoto();return}
 activeTool.value=kind;focusTool.value=id;message.value=''
 if(kind==='terrain'){
  if(!question.value?.terrain_available){returnPhoto();message.value='题库未提供立体地形。';return}
  if(terrain.value){view.value='terrain';markToolDone(kind);return}
  if(!freeTool(kind)&&remaining.value<cost(kind)){message.value='剩余点数不足。';activeTool.value=null;return}
  openConfirm(kind);return
 }
 view.value='photo'
 if(reviewed.value&&!selected.value){const t=question.value?.interactive_targets.find(t=>kind==='inspect'?!!hasClue(t):!!hasMatch(t));if(t)selected.value=t}
 if(!selected.value){message.value='请在原图中选择一个目标';return}
 chooseTarget(kind,selected.value)
}
function markToolDone(id:Tool){if(tutorial.value&&tutorialTool.value===id)stepDone.value=true}
function chooseTarget(kind:'inspect'|'match',t:Target){
 selected.value=t
 if(kind==='inspect'){
  const known=hasClue(t);if(known){clue.value=known;view.value='inspect';markToolDone(kind);return}
  if(!t.inspect_available){message.value='该目标暂无鉴定资料，请选择其他对象';return}
 }else{
  const known=hasMatch(t);if(known){match.value=known;view.value='match';markToolDone(kind);return}
  if(!t.match_available){message.value='该目标暂无比较资料，请选择其他对象';return}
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
    const distance=haversine(guess.value,ans),points=Math.round(5000*Math.exp(-distance/2000));tutorialScore.value={question_id:question.value!.question_id,player_position:guess.value,true_position:ans,distance_km:distance,location_score:points,ep_bonus:0,total_score:points}
    stepDone.value=true
   }else await submitGuess(guess.value)
   view.value='photo';activeTool.value=null;clue.value=null;hidePin(true);await nextTick();results.value=true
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
function collapsePhoto(){if(!canCollapse.value)return;pin.value=true;results.value=false;activeTool.value=null;view.value='photo';hidePin(true);if(tutorial.value&&step.value===6)stepDone.value=true}
function showPin(){if(!canPin.value||reviewed.value)return;clearTimeout(hideTimer);pinOpen.value=true}
function hidePin(force=false){clearTimeout(hideTimer);clearTimeout(longTimer);if(force){pinOpen.value=false;touchOpen=false;longPressed=false;touchPress=false;return}hideTimer=setTimeout(()=>{if(!touchOpen&&!pinWrap.value?.matches(':hover')&&!pinWrap.value?.contains(document.activeElement))pinOpen.value=false},170)}
function pinEnter(e:PointerEvent){if(e.pointerType!=='touch')showPin()}
function pinFocus(){if(!touchPress)showPin()}
function pinDown(e:PointerEvent){if(e.pointerType!=='touch'||!canPin.value)return;touchPress=true;longPressed=false;clearTimeout(longTimer);longTimer=setTimeout(()=>{longPressed=true;touchOpen=true;showPin()},450)}
function pinUp(e:PointerEvent){if(e.pointerType==='touch'){clearTimeout(longTimer);setTimeout(()=>touchPress=false,0)}}
function pinClick(){if(!canPin.value)return;if(longPressed){longPressed=false;return}returnPhoto()}
function pinBlur(e:FocusEvent){if(!pinWrap.value?.contains(e.relatedTarget as Node))hidePin()}
function submit(){
 if(!canPin.value||!space.ready||reviewed.value)return
 const position=space.readCenter?.();if(!position)return;guess.value={...position};openConfirm('submit')
}
function showEvidence(){if(!canOverview.value)return;overview.value?.showModal();if(tutorial.value&&step.value===5)stepDone.value=true}
function context(e:MouseEvent){
 if(e.target instanceof Element&&e.target.closest('.pin-anchor,.curved-dial,.confirm-dialog,.overview')){e.preventDefault();return}
 if(!question.value||pending.value||overview.value?.open||!(e.target instanceof Element)||(!e.target.closest('.earth,.stage')&&!(tutorial.value&&step.value===5)))return
 e.preventDefault();if(canOverview.value)showEvidence()
}
function dismissTouch(e:PointerEvent){if(touchOpen&&pinOpen.value&&e.target instanceof Node&&!pinWrap.value?.contains(e.target))hidePin(true)}
function key(e:KeyboardEvent){
 if(e.key!=='Escape'||pending.value||overview.value?.open)return
 if(tutorial.value){if(step.value===8){hidePin(true)}else if(tutorialTool.value!==null&&view.value!=='photo'){returnPhoto()}return}
 if(results.value){results.value=false;return}
 if(view.value!=='photo'||pin.value||activeTool.value)returnPhoto()
}
onMounted(()=>{document.addEventListener('contextmenu',context,true);document.addEventListener('keydown',key);document.addEventListener('pointerdown',dismissTouch,true)})
watch(score,value=>{space.score=value;results.value=!!value;pin.value=!!value},{immediate:true})
onBeforeUnmount(()=>{clearTimeout(hideTimer);clearTimeout(longTimer);document.removeEventListener('contextmenu',context,true);document.removeEventListener('keydown',key);document.removeEventListener('pointerdown',dismissTouch,true);space.score=null;space.tutorialAllowMap=true;space.tutorialAllowLayer=true})
async function goNext(){if(tutorial.value){completeTutorial();return}try{await nextQuestion();window.scrollTo(0,0);if(game.session?.status==='finished')router.push('/summary')}catch{}}
function selectClue(c:Clue){clue.value=c;selected.value=question.value?.interactive_targets.find(t=>t.target_id===c.target_id)??null;if(tutorial.value&&step.value===5)return;overview.value?.close();results.value=false;pin.value=false;view.value='inspect';activeTool.value='inspect'}
function selectMatch(m:Match){if(tutorial.value&&step.value===5)return;overview.value?.close();results.value=false;pin.value=false;match.value=m;view.value='match';activeTool.value='match'}
function selectTerrain(){if(tutorial.value&&step.value===5)return;overview.value?.close();results.value=false;pin.value=false;view.value='terrain';activeTool.value='terrain'}
const currentAnnotations=computed(()=>reviewed.value?review.value?.annotations??{}:{})
const annotatedTargets=computed<Target[]>(()=>{
 if(!reviewed.value||!question.value)return [...(question.value?.interactive_targets??[]),...(manual.value?[manual.value]:[])]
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
</script>
<template>
 <main class="stage" :class="{tutorial}">
  <header class="spatial-hud">
   <router-link v-if="!tutorial" to="/" class="spatial-brand" aria-label="返回主页" translate="no">GeoLens</router-link>
   <span v-else class="spatial-brand" translate="no">GeoLens</span>
   <div v-if="!tutorial" class="game-status"><span class="round-status mono">{{roundIndex+1}} / {{totalQuestions}} · {{game.session?.total_score??0}} 分</span><strong class="ep-status mono">{{remaining}} <small>EP</small></strong><router-link class="help-link" to="/tutorial">教程</router-link></div>
  </header>
  <div v-if="loading" class="glass center" role="status">加载现场…</div>
  <div v-else-if="!question" class="glass center" role="alert">{{globalError}} <button class="btn" @click="init">重试</button></div>
  <template v-else>
   <div v-if="tutorial" class="tutorial-veil" :class="{'map-step':step===7||step===9}" aria-hidden="true"></div>
   <section v-if="tutorial" class="tutorial-guide glass" :class="'guide-'+guideCurrent.region" aria-live="polite">
    <div><small class="guide-counter mono">教程 {{String(step+1).padStart(2,'0')}} / {{guides.length}}</small><h2>{{guideCurrent.title}}</h2><p>{{guideCurrent.text}}</p></div><button class="guide-next" :disabled="!stepDone||uiBusy" @click="advance">{{step===guides.length-1?'完成教程':'下一步'}}<ChevronRight :size="16"/></button>
   </section>
   <Transition name="fold">
    <section v-show="!pin&&!results" class="scene center spatial-scene" :class="{wide:view==='match'||view==='terrain',insight:view==='inspect',original:view==='photo','tutorial-focus':tutorial&&canPhoto}" :style="view==='photo'?photoStyle:undefined" :inert="!canPhoto">
     <div v-show="view==='photo'" class="original-photo" :inert="tutorial&&![0,1,2,3,9].includes(step)">
      <ImageCanvas :key="question.question_id" :image="question.image" :token="token" :targets="annotatedTargets" :selected-id="selected?.target_id" :interactive="!reviewed" :selectable="canSelect" frameless :show-all="reviewed" :overlay-images="overlays" @select="select"/>
     </div>
     <div v-if="view==='inspect'&&clue" class="insight-view result-pane"><header class="result-heading"><button class="btn ghost" @click="returnPhoto"><ArrowLeft :size="16"/>返回原图</button><h2>点击推理</h2></header><CluePanel :clue="clue" :image="question.image" :target="selected??undefined" :token="token" :demo="demo"/></div>
     <MatchPanel v-if="view==='match'&&match" :match="match" :image="question.image" :token="token" @back="returnPhoto"/>
     <TerrainPanel v-if="view==='terrain'&&terrain" :terrain="terrain" :token="token" :demo="demo" @back="returnPhoto"/>
     <button v-if="view==='photo'" class="photo-collapse" type="button" aria-label="收起照片" :disabled="!canCollapse" @click.stop="collapsePhoto"><Minus :size="20"/></button>
    </section>
   </Transition>
   <div v-if="canDial||!tutorial&&!pin&&!results" class="tool-wheel" :class="{'tutorial-focus':tutorial&&canDial}">
    <CurvedDial v-model="focusTool" :items="dialItems" :active="activeTool" :disabled="uiBusy||!canDial" label="分析工具拨轮" @activate="analyze"/>
   </div>
   <div v-if="pin&&!reviewed" ref="pinWrap" class="pin-anchor" :class="{'tutorial-focus':tutorial&&canPin,'pin-disabled':!canPin}" @pointerenter="pinEnter" @pointerleave="hidePin()" @focusin="pinFocus" @focusout="pinBlur">
    <button class="pin-button" aria-label="恢复照片" :disabled="!canPin" :aria-expanded="pinOpen" aria-controls="pin-confirm" @pointerdown="pinDown" @pointerup="pinUp" @pointercancel="pinUp" @click.stop="pinClick">
      <svg width="46" height="58" viewBox="0 0 46 58" aria-hidden="true"><path fill="#ed3e42" stroke="white" stroke-width="1.4" d="M23 57C19 45 1 36 1 23a22 22 0 1 1 44 0C45 36 27 45 23 57Z"/><circle cx="23" cy="23" r="8" fill="white"/></svg><span class="pin-tip" aria-hidden="true"></span>
    </button>
    <div v-if="pinOpen&&canPin" id="pin-confirm" class="pin-popover" @pointerenter="pinEnter" @pointerleave="hidePin()"><button class="glass pin-confirm" :disabled="!space.ready||uiBusy" @click.stop="submit">确认定位<ChevronRight :size="15"/></button></div>
   </div>
   <div class="spatial-dock" :class="{'tutorial-focus':tutorial&&canOverview}" :inert="tutorial&&!canOverview">
    <button class="quiet-control glass" @click="showEvidence"><BookOpen :size="18"/>证据</button>
    <button v-if="reviewed&&!tutorial" class="quiet-control glass" @click="results=false;pin=!pin;view='photo'">{{pin?'照片':'地图'}}</button>
    <button v-if="reviewed" class="quiet-control glass" @click="results=true">结果</button>
   </div>
   <div v-if="message" class="spatial-message glass" role="status">{{message}}</div>
   <div v-if="globalError&&!pending" class="spatial-message glass" role="alert">{{globalError}} <button v-if="reviewed" @click="refreshReview">重试</button></div>
   <section v-if="score&&results" class="center glass spatial-report" :class="{'tutorial-focus':tutorial&&step===9}" :inert="tutorial&&step!==9">
    <button v-if="!tutorial||step===9" class="disc glass collapse" aria-label="收起结果" @click="results=false"><X/></button>
    <ScorePanel :score="score" :demo="tutorial" :last="roundIndex+1===totalQuestions" :pending="uiBusy" :hide-next="tutorial" :explanation="review?.explanation" @next="goNext"/>
   </section>
   <dialog class="glass overview" ref="overview" aria-label="证据总览" @click.self="overview?.close()">
    <header class="row"><h2>证据总览</h2><button class="icon-btn" aria-label="关闭证据" @click="overview?.close()"><X/></button></header>
    <div class="evidence-panel"><div class="evidence-body">
     <p v-if="question.image_credit" class="photo-credit">现场照片：{{question.image_credit.author}} · <a v-if="question.image_credit.license_url" :href="question.image_credit.license_url" target="_blank" rel="noopener noreferrer">{{question.image_credit.license}}</a><span v-else>{{question.image_credit.license}}</span><span v-if="demo"> · 模拟数据</span></p>
     <div v-if="!inspections.length&&!matches.length&&!terrain" class="empty-evidence"><ScanSearch :size="22"/><span>尚未收集线索<br/><small>选择照片中的物体，再点击分析拨轮。</small></span></div>
     <div v-if="inspections.length" class="clue-tabs" aria-label="已解锁的鉴定"><button v-for="(c,i) in inspections" :key="c.knowledge_id" class="evidence-chip" :class="{active:clue?.knowledge_id===c.knowledge_id}" @click="selectClue(c)"><span class="mono">{{String(i+1).padStart(2,'0')}}</span>{{c.title||c.label}}</button></div>
     <CluePanel v-if="clue" :clue="clue" :image="question.image" :target="selected??undefined" :token="token" :demo="demo"/>
     <div v-if="matches.length||terrain" class="clue-actions"><button v-for="(m,i) in matches" :key="m.match_id" class="btn ghost small" :disabled="tutorial&&step===5" @click="selectMatch(m)"><GitCompareArrows :size="15"/> 参考图 {{i+1}}</button><button v-if="terrain" class="btn ghost small" :disabled="tutorial&&step===5" @click="selectTerrain"><Mountain :size="15"/> 三维地形</button></div>
     <p v-if="reviewed&&!tutorial&&review?.tool_usage?.length">本题工具记录 · {{review.tool_usage.length}} 次</p>
     <ul v-if="reviewed&&!tutorial"><li v-for="(entry,i) in review?.tool_usage as any[]" :key="i">{{entry.tool??entry.action??entry.tool_type}} · {{entry.charged_ep??entry.cost??0}} EP</li></ul>
     <ReviewLayers v-if="reviewed&&review" v-model="layers" :annotations="currentAnnotations"/>
     <details v-if="reviewed&&review?.provenance" class="provenance"><summary>来源与许可 · 模型版本</summary><pre>{{JSON.stringify(review.provenance,null,2)}}</pre></details>
     <p v-if="tutorial&&step===5" class="inline-note"><Info :size="15"/>关闭证据总览，然后点击下一步。</p>
    </div></div>
   </dialog>
  </template>
  <ConfirmDialog :open="!!pending&&!autoConfirm" :title="dialogTitle" :message="dialogMessage" :confirm-text="dialogConfirm" :busy="uiBusy" :error="dialogError" @cancel="closeConfirm" @confirm="confirm">
   <label v-if="!tutorial&&pending?.action!=='submit'"><input type="checkbox" v-model="skip"/> 今后不再提示工具消耗</label>
  </ConfirmDialog>
 </main>
</template>
