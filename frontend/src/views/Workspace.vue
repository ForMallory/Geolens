<script setup lang="ts">
import { computed, ref, watch, onMounted, onBeforeUnmount, nextTick, defineAsyncComponent } from 'vue'
import { useRoute,useRouter } from 'vue-router'
import { ChevronDown,ChevronUp,BookOpen,ScanSearch,GitCompareArrows,Mountain,X,MapPin,Scan,ArrowLeft } from 'lucide-vue-next'
import {space} from '../space'
import ImageCanvas from '../components/ImageCanvas.vue'
import CluePanel from '../components/CluePanel.vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import ReviewLayers from '../components/ReviewLayers.vue'
import ScorePanel from '../components/ScorePanel.vue'
import {request} from '../api/client'
import { useOverlays } from '../composables/useOverlays'
import {game,openGame,unlock,submitGuess,nextQuestion,errText,refreshReview} from '../stores/game'
import type {Review,Clue,Match,Terrain,Question,Target,Position,Score} from '../types'
const MatchPanel=defineAsyncComponent(()=>import('../components/MatchPanel.vue'))
const TerrainPanel=defineAsyncComponent(()=>import('../components/TerrainPanel.vue'))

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
const pin=ref(false),tools=ref(false),overview=ref<HTMLDialogElement>(),message=ref('')
const skip=ref(false),manual=ref<Target|null>(null)
const results=ref(false)
const locationText=computed(()=>space.center?space.center.latitude.toFixed(4)+'°, '+space.center.longitude.toFixed(4)+'°':'正在定位…')
const pageTools= [
 {id:'inspect' as const,name:'点击推理',cost:10,icon:ScanSearch,description:'鉴定有推理价值的目标'},
 {id:'match' as const,name:'特征比较',cost:25,icon:GitCompareArrows,description:'比对一张视觉参考图'},
 {id:'terrain' as const,name:'立体地形',cost:40,icon:Mountain,description:'高程图与三维地形'}
]
const guide=[
 {title:'观察',text:'缩放照片，选择一个物体。'},
 {title:'分析',text:'打开分析，试试点击推理、特征比较或立体地形。'},
 {title:'证据',text:'右键或点书本图标，回看已收集的线索。'},
 {title:'定位',text:'收起照片，移动地图，让图钉尖端对准拍摄地。'},
 {title:'复盘',text:'对照真实位置，打开证据查看算法图层。'}
]
const guideCurrent=computed(()=>guide[step.value])
const cost=(toolName:'inspect'|'match'|'terrain')=>pageTools.find(t=>t.id===toolName)?.cost??0
function hasMatch(t?:Target|null){return t?matches.value.find(m=>m.source_target_id===t.target_id):matches.value[0]}
function hasClue(t?:Target|null){return t?inspections.value.find(c=>c.target_id===t.target_id||t.knowledge_id&&c.knowledge_id===t.knowledge_id):inspections.value[0]}
function freeTool(id:'inspect'|'match'|'terrain'){return tutorial.value||reviewed.value||(id==='inspect'&&!!selected.value&&!!hasClue(selected.value))||(id==='match'&&!!selected.value&&!!hasMatch(selected.value))||(id==='terrain'&&!!terrain.value)}
function unavailable(id:'inspect'|'match'|'terrain'){if(uiBusy.value)return true;if(id==='terrain')return !question.value?.terrain_available||(!freeTool(id)&&remaining.value<cost(id));if(tutorial.value||reviewed.value)return false;return remaining.value<cost(id)&&!freeTool(id)}
function setStep(n:number){step.value=Math.max(0,Math.min(guide.length-1,n))}
function completeTutorial(){localStorage.setItem('geolens-tutorial-seen','1');router.push('/play')}

async function loadTutorial(){tutorialLoading.value=true;tutorialError.value='';try{tutorialData.value=await request<Review>('/tutorial');if(!tutorialData.value.question)throw Error('新手示例数据缺失')}catch(e){tutorialError.value=errText(e)}finally{tutorialLoading.value=false}}
async function init(){if(tutorial.value)await loadTutorial();else{await openGame();if(game.session?.status==='finished')router.replace('/summary')}}
function resetUI(){manual.value=null;pin.value=reviewed.value;tools.value=false;message.value="";selected.value=null;tool.value='inspect';view.value='photo';clue.value=null;match.value=null;guess.value=null;pending.value=null;cluesExpanded.value=true;layers.value=['detections'];dialogError.value=''}
watch(()=>question.value?.question_id,resetUI)
onMounted(init)
function select(t:Target){
 manual.value=t.target_id.startsWith('manual:')?t:null
 selected.value=t
 tools.value=true
 message.value=''
 if(tutorial.value)setStep(1)
}
function analyze(id:typeof tool.value){
 message.value=''
 if(id!=='terrain'&&!selected.value){message.value='请先选择照片中的物体';return}
 if(id==='terrain'&&!question.value?.terrain_available||id==='inspect'&&!selected.value?.inspect_available||id==='match'&&!selected.value?.match_available){
  message.value='题库未提供这项分析资料';return
 }
 if(unavailable(id)){message.value='剩余 EP 不足';return}
 tool.value=id
 tools.value=false
 if(id==='terrain'){
  if(terrain.value)view.value='terrain'
  else openConfirm('terrain')
 }else chooseTarget(selected.value!)
}
function chooseTarget(t:Target){selected.value=t;if(view.value!=='photo')view.value='photo'
 const kind=tool.value==='match'?'match':'inspect'
 if(kind==='inspect'){
  if(!t.inspect_available&&!reviewed.value)return
  const known=hasClue(t);if(known){clue.value=known;showEvidence();return}
 }else{
  if(!t.match_available)return;const known=hasMatch(t);if(known){match.value=known;view.value='match';return}
 }
 if(!freeTool(kind)&&remaining.value<cost(kind))return
 openConfirm(kind,t)
}
function openConfirm(action:'inspect'|'match'|'terrain'|'submit',target?:Target){dialogError.value='';pending.value={action,target}
 if(action!=='submit'&&(tutorial.value||reviewed.value||localStorage.getItem('geolens-skip-cost')==='1'))void confirm()}
function closeConfirm(){if(uiBusy.value)return;pending.value=null;dialogError.value=''}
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
   if(!guess.value)throw Error('请先在地图上定位')
   if(tutorial.value){
    const ans=tutorialData.value?.answer;if(!ans)throw Error('示例答案缺失')
    const distance=haversine(guess.value,ans),points=Math.round(5000*Math.exp(-distance/2000));tutorialScore.value={question_id:question.value!.question_id,player_position:guess.value,true_position:ans,distance_km:distance,location_score:points,ep_bonus:1000,total_score:points+1000};step.value=4
   }else await submitGuess(guess.value)
   view.value='photo';clue.value=null;cluesExpanded.value=true
   await nextTick()
   results.value=true
  }else if(p.action==='inspect'&&p.target){
   let result:Clue
   if(tutorial.value){const c=tutorialClue(p.target);if(!c)throw Error('此目标暂无示例鉴定数据');result=c;if(!tutorialInspections.value.some(x=>x.knowledge_id===result.knowledge_id))tutorialInspections.value.push(result)}
   else if(reviewed.value){const c=hasClue(p.target);if(!c)throw Error('未找到鉴定内容');result=c}
   else result=await unlock('inspect',p.target.target_id) as Clue
   clue.value=result;view.value='photo';cluesExpanded.value=true
  }else if(p.action==='match'&&p.target){
   let result:Match
   if(tutorial.value){const m=tutorialMatch(p.target);if(!m)throw Error('此目标没有示例参考图');result=m;if(!tutorialMatches.value.some(x=>x.match_id===result.match_id))tutorialMatches.value.push(result)}
   else if(reviewed.value){const m=hasMatch(p.target);if(!m)throw Error('未找到匹配内容');result=m}
   else result=await unlock('match',p.target.target_id) as Match
   match.value=result;view.value='match'
  }else if(p.action==='terrain'){
   if(tutorial.value){if(!tutorialData.value?.terrain)throw Error('此示例无地形');tutorialTerrain.value=tutorialData.value.terrain}
   else if(!reviewed.value)await unlock('terrain')
   view.value='terrain'
  }
  if(p.action!=='submit'){
   if(skip.value&&!tutorial.value)localStorage.setItem('geolens-skip-cost','1')
   if(tutorial.value)setStep(2)
  }
  pending.value=null
  if(p.action==='inspect'){await nextTick();showEvidence()}
 }catch(e){if(game.session?.status==='review'&&p.action==='submit'){pending.value=null;await refreshReview()}else dialogError.value=errText(e)}
}
function submit(){
 if(!space.ready||!space.center||reviewed.value)return
 guess.value={...space.center}
 openConfirm('submit')
}
function showEvidence(){
 cluesExpanded.value=true
 overview.value?.showModal()
}
function context(e:MouseEvent){
 if(!question.value||pending.value||overview.value?.open||!(e.target instanceof Element)||!e.target.closest('.earth,.stage'))return
 e.preventDefault()
 showEvidence()
}
function key(e:KeyboardEvent){
 if(e.key!=='Escape'||pending.value||overview.value?.open)return
 if(tools.value)tools.value=false
 else if(results.value)results.value=false
 else if(view.value!=='photo')view.value='photo'
 else pin.value=false
}
onMounted(()=>{
 document.addEventListener('contextmenu',context,true)
 document.addEventListener('keydown',key)
})
watch(score,value=>{space.score=value;results.value=!!value;pin.value=!!value},{immediate:true})
onBeforeUnmount(()=>{
 document.removeEventListener('contextmenu',context,true)
 document.removeEventListener('keydown',key)
 space.score=null
})
async function goNext(){if(tutorial.value){completeTutorial();return}try{await nextQuestion();window.scrollTo(0,0);if(game.session?.status==='finished')router.push('/summary')}catch{}}
function selectClue(c:Clue){clue.value=c;selected.value=question.value?.interactive_targets.find(t=>t.target_id===c.target_id)??null;view.value='photo';cluesExpanded.value=true}
function selectMatch(m:Match){overview.value?.close();results.value=false;pin.value=false;match.value=m;view.value='match'}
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
 <main class="stage">
  <header class="hud">
   <router-link to="/" class="glass disc" aria-label="返回主页"><ArrowLeft/></router-link>
   <span v-if="!tutorial" class="glass mono">{{roundIndex+1}} / {{totalQuestions}} · {{game.session?.total_score??0}} 分</span>
   <button v-if="tutorial" class="glass" @click="completeTutorial">跳过教程</button>
   <router-link v-else to="/tutorial" class="glass">教程</router-link>
   <strong v-if="!tutorial" class="glass mono">{{remaining}} EP</strong>
  </header>
  <div v-if="loading" class="glass center" role="status">加载现场…</div>
  <div v-else-if="!question" class="glass center" role="alert">{{globalError}} <button @click="init">重试</button></div>
  <template v-else>
   <section v-if="tutorial&&!reviewed" class="guide glass">
    <span>{{guideCurrent.text}}</span><button @click="setStep((step+1)%4)">下一步</button>
   </section>
   <Transition name="fold"><section v-show="!pin&&!results" class="scene glass center" :class="{wide:view!=='photo'}">
    <div v-show="view==='photo'">
     <ImageCanvas :key="question.question_id" :image="question.image" :token="token" :targets="annotatedTargets" :selected-id="selected?.target_id" :interactive="!reviewed" :show-all="reviewed" :overlay-images="overlays" @select="select"/>
     <small v-if="question.image_credit" class="byline">{{demo?'模拟分析 · ':''}}{{question.image_credit.author}} · <a :href="question.image_credit.license_url" target="_blank" rel="noopener">{{question.image_credit.license}}</a></small>
    </div>
    <MatchPanel v-if="view==='match'&&match" :match="match" :image="question.image" :token="token" @back="view='photo'"/>
    <TerrainPanel v-if="view==='terrain'&&terrain" :terrain="terrain" :token="token" :demo="demo" @back="view='photo'"/>
    <button class="disc glass collapse" aria-label="收起照片" @click="pin=true;tools=false;if(tutorial&&!reviewed)setStep(3)"><MapPin/></button>
   </section>
   </Transition><button v-if="pin&&!reviewed" class="pin" aria-label="恢复照片" @click="pin=false">
    <svg width="46" height="58" viewBox="0 0 46 58"><path fill="#fa4145" stroke="white" stroke-width="1.4" d="M23 57C19 45 1 36 1 23a22 22 0 1 1 44 0C45 36 27 45 23 57Z"/><circle cx="23" cy="23" r="8" fill="white"/></svg>
   </button>
   <div class="dock">
    <div v-if="tools&&!pin&&!reviewed" class="glass pop">
     <button v-for="t in pageTools" :key="t.id" :disabled="uiBusy" @click="analyze(t.id)">
      <component :is="t.icon" :size="18"/>{{t.name}}
      <small v-if="!tutorial&&!freeTool(t.id)">{{t.cost}} EP</small>
     </button>
     <p v-if="message" role="status">{{message}}</p>
    </div>
    <p class="glass" role="alert" v-if="globalError&&!pending">{{globalError}} <button v-if="reviewed" @click="refreshReview">重试</button></p>
    <output v-if="pin&&!reviewed" class="glass mono">{{locationText}}</output>
    <div class="row glass">
     <button v-if="reviewed" @click="results=false;pin=!pin">{{pin?'照片':'地图'}}</button>
     <button v-else-if="!pin" :aria-expanded="tools" @click="tools=!tools;message=''"><Scan :size="18"/>分析</button>
     <button v-if="!reviewed&&pin" @click="submit" :disabled="!space.ready||uiBusy">确认定位</button>
     <button @click="showEvidence"><BookOpen :size="18"/>证据</button>
     <button v-if="reviewed" @click="results=true">结果</button>
    </div>
   </div>
   <div v-if="score&&results" class="center glass report">
    <button class="disc glass collapse" aria-label="收起结果" @click="results=false"><X/></button>
    <ScorePanel :score="score" :demo="tutorial" :last="roundIndex+1===totalQuestions" :pending="uiBusy" :explanation="review?.explanation" @next="goNext"/>
   </div>
   <dialog class="glass overview" ref="overview" aria-label="证据总览" @click.self="overview?.close()">
    <header class="row"><h2>证据总览</h2><button aria-label="关闭证据" @click="overview?.close()"><X/></button></header>
    <div class="evidence-panel">
          <button class="evidence-heading" @click="cluesExpanded=!cluesExpanded" :aria-expanded="cluesExpanded"><div><BookOpen :size="18"/><h2>{{reviewed?'完整专业知识':'已解锁线索'}}</h2><span class="count-pill">{{inspections.length}}</span></div><span class="small dim">{{matches.length}} 个参考 · {{terrain?'地形已开':'地形未开'}}</span><ChevronUp v-if="cluesExpanded" :size="19"/><ChevronDown v-else :size="19"/></button>
          <div v-if="cluesExpanded" class="evidence-body">
           <div v-if="!inspections.length&&!matches.length&&!terrain" class="empty-evidence"><ScanSearch :size="22"/><span>尚未收集线索<br/><small>选择照片中的物体，展开分析工具。</small></span></div>
           <div v-if="inspections.length" class="clue-tabs" aria-label="已解锁的鉴定"><button v-for="(c,i) in inspections" :key="c.knowledge_id" class="evidence-chip" :class="{active:clue?.knowledge_id===c.knowledge_id}" @click="selectClue(c)"><span class="mono">{{String(i+1).padStart(2,'0')}}</span>{{c.title||c.label}}</button></div>
           <CluePanel v-if="clue" :clue="clue" :image="question.image" :target="selected??undefined" :token="token" :demo="demo"/>
           <div v-if="matches.length||terrain" class="clue-actions"><button v-for="(m,i) in matches" :key="m.match_id" class="btn ghost small" @click="selectMatch(m)"><GitCompareArrows :size="15"/> 参考图 {{i+1}}</button><button v-if="terrain" class="btn ghost small" @click="overview?.close();results=false;pin=false;view='terrain'"><Mountain :size="15"/> 三维地形</button></div>
           <p v-if="reviewed&&!tutorial&&review?.tool_usage?.length">本题工具记录 · {{review.tool_usage.length}} 次</p>
           <ul v-if="reviewed&&!tutorial"><li v-for="(entry,i) in review?.tool_usage as any[]" :key="i">{{entry.tool??entry.action??entry.tool_type}} · {{entry.charged_ep??entry.cost??0}} EP</li></ul>
           <ReviewLayers v-if="reviewed&&review" v-model="layers" :annotations="currentAnnotations"/>
           <details v-if="reviewed&&review?.provenance" class="provenance"><summary>来源与许可 · 模型版本</summary><pre>{{JSON.stringify(review.provenance,null,2)}}</pre></details>
          </div>
        </div>

   </dialog>
  </template>
  <ConfirmDialog :open="!!pending" :title="dialogTitle" :message="dialogMessage" :confirm-text="dialogConfirm" :busy="uiBusy" :error="dialogError" @cancel="closeConfirm" @confirm="confirm">
   <label v-if="!tutorial&&pending?.action!=='submit'"><input type="checkbox" v-model="skip"/> 今后不再提示工具消耗</label>
  </ConfirmDialog>
 </main>
</template>
