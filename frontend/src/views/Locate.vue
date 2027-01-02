<script setup lang="ts">
import { computed, ref, onBeforeUnmount, markRaw } from 'vue'
import { useRouter } from 'vue-router'
import { space } from '../space'
import { createCapitalDeck, type CapitalQuestion } from '../composables/capitalPractice'
import {assetUrl} from '../api/client'
import {countryBoundaryIndex, assessBoundary, type BoundaryCollection, type BoundaryVerdict} from '../composables/practiceBoundaries'
import CurvedDial from '../components/CurvedDial.vue'
const router=useRouter()
const deck=createCapitalDeck()
const question=ref<CapitalQuestion>(deck.next())
const result=ref<BoundaryVerdict|null>(null)
const busy=ref(false),error=ref('')
const boundaryCache=new Map<string,BoundaryCollection>()
const abort=new AbortController()
const focus=ref('confirm')
const items=computed(()=>result.value?[{id:'again',label:'再来一次'},{id:'home',label:'返回首页'}]:[{id:'confirm',label:'确认定位',disabled:!space.ready||!space.center||busy.value||space.practiceMode==='unavailable'},{id:'home',label:'返回首页'}])
async function activate(id:string){
 if(id==='home'){router.push('/');return}
 if(id==='again'&&result.value){space.locationResult=null;question.value=deck.next();result.value=null;focus.value='confirm';error.value='';return}
 if(id!=='confirm'||result.value||!space.ready||busy.value||space.practiceMode==='unavailable')return
 const guess=space.readCenter?.();if(!guess)return
 const q=question.value,filename=['cnmaps_preview','cnmaps_operator'].includes(space.practiceMode)?q.id+'.geojson.gz':space.practiceMode==='official'?q.id:countryBoundaryIndex[q.id]
 const endpoint=space.practiceMode==='cnmaps_operator'?'/api/v1/maps/cnmaps-operator/'+filename:space.practiceMode==='cnmaps_preview'?'/api/v1/maps/cnmaps-preview/'+filename:space.practiceMode==='official'?'/api/v1/maps/official-practice/'+q.id:'/api/v1/maps/assets/'+filename
 busy.value=true;error.value=''
 try{
  if(!filename)throw Error('题库缺少国界数据')
  let collection=boundaryCache.get(filename)
  if(!collection){
   const response=await fetch(assetUrl(endpoint),{signal:abort.signal})
   if(!response.ok)throw Error('边界数据加载失败')
   collection=await response.json() as BoundaryCollection
   boundaryCache.set(filename,collection)
  }
  if(abort.signal.aborted)return
  const geometry=collection.features.find(f=>f.properties.id===q.id)?.geometry
  if(!geometry||geometry.type!=='MultiPolygon')throw Error('目标国界缺失')
  const verdict=assessBoundary(geometry,guess)
  result.value=verdict;focus.value='again'
  space.locationResult={player_position:guess,true_position:verdict.nearest,inside:verdict.inside,capital_position:{latitude:q.latitude,longitude:q.longitude},boundary:markRaw(geometry)}
 }catch{if(!abort.signal.aborted)error.value='无法加载国界，请重新确认定位。'}
 finally{busy.value=false}
}
onBeforeUnmount(()=>{abort.abort();space.locationResult=null})
</script>
<template>
 <main class="locate-game" :class="{'locate-revealed':result}" aria-label="环球寻踪">
  <section class="locate-question" aria-live="polite">
   <div class="locate-kicker">环球寻踪 <span>·</span> 自由探索</div>
   <p v-if="space.practiceMode==='cnmaps_preview'" class="locate-note">国界候选图层，仅本机测试；未审图，不作为正式疆界认定。</p>
   <p v-if="space.practiceMode==='cnmaps_operator'" class="locate-note">使用 cnmaps-data 社区矢量参考，结果仅依据源数据，不作权威疆界认定。</p>
   <p v-if="space.practiceMode==='unavailable'" class="locate-error">正式国界数据未启用，暂不进行国家边界判定。</p>
   <p v-else-if="result" class="locate-verdict" :class="{correct:result.inside}">{{result.inside?'✓ 定位准确 · 已在境内':'未命中 · 图钉在境外'}}</p><p v-else>请在地球上定位</p>
   <h1 v-if="space.practiceMode!=='unavailable'">{{question.country}}</h1>
   <template v-if="result">
    <p class="locate-city">首都 / 行政中心参考 <strong>{{question.city}}</strong></p>
    <p class="locate-note" v-if="question.note">{{question.note}}</p>
    <div class="locate-distance">误差距离 <strong>{{result.inside?'0':result.distance<.05?'< 0.1':result.distance.toLocaleString('zh-CN',{minimumFractionDigits:1,maximumFractionDigits:1})}}</strong> km</div>
    <div class="locate-key"><i class="guess"/>你的定位 <i class="actual"/>{{result.inside?'首都参考点':'最近国界'}} <span v-if="!result.inside">（距离到边界）</span></div>
   </template>
   <p v-else-if="space.practiceMode!=='unavailable'" class="locate-hint">拖动地图、滚轮或双指缩放，<br>将中央图钉放进目标国家境内即可。</p>
  <p v-if="busy" role="status">正在判定国界…</p><p v-if="error" role="alert" class="locate-error">{{error}}</p>
  </section>
  <div v-if="!result&&space.practiceMode!=='unavailable'" class="locate-pin" aria-hidden="true">
   <svg width="46" height="58" viewBox="0 0 46 58"><path fill="#ed3e42" stroke="white" stroke-width="1.4" d="M23 57C19 45 1 36 1 23a22 22 0 1 1 44 0C45 36 27 45 23 57Z"/><circle cx="23" cy="23" r="8" fill="white"/></svg>
  </div>
  <CurvedDial v-model="focus" :items="items" :label="result?'环球寻踪结果操作':'环球寻踪定位操作'" @activate="activate"/>
 </main>
</template>
<style scoped>
.locate-game{position:fixed;inset:0;pointer-events:none}
.locate-game .curved-dial{--fan-width:clamp(174px,17vw,244px);--fan-height:67px;--card-gap:79px;--fan-right:24px}
.locate-question{position:absolute;top:max(25px,env(safe-area-inset-top));left:max(26px,env(safe-area-inset-left));z-index:8;width:min(380px,calc(100vw - 52px));background:var(--paper,#f5f4ec);color:var(--ink,#121314);border:3px solid #111;padding:14px 18px 16px;box-shadow:5px 6px 0 #000b,0 0 0 2px #f5f4ec;transform:rotate(-.6deg)}
.locate-kicker{font-size:12px;font-weight:900;letter-spacing:.14em}.locate-kicker span{color:#9b692d}.locate-question p{margin:8px 0 0;font-size:13px;font-weight:650;line-height:1.5}.locate-question h1{font-size:clamp(27px,4vw,43px);margin:5px 0 3px;line-height:1.13;overflow-wrap:anywhere;letter-spacing:.015em;font-weight:950}.locate-hint{color:#4e4d46}.locate-question .locate-verdict{color:#8f431e;font-weight:900}.locate-question .locate-verdict.correct{color:#175834}.locate-question .locate-error{color:#962424}.locate-city strong{font-size:19px}.locate-question .locate-note{font-size:11px;color:#4e4d46}.locate-distance{display:flex;align-items:baseline;gap:6px;margin-top:12px;padding-top:9px;border-top:2px solid #191a1b;font-size:11px;font-weight:800;flex-wrap:wrap}.locate-distance strong{font:900 clamp(23px,3.7vw,38px)/1 Consolas,monospace}.locate-key{font-size:11px;margin-top:7px;display:flex;gap:6px;align-items:center}.locate-key i{width:10px;height:10px;border:1px solid #333;border-radius:50%}.locate-key .guess{background:#2086db}.locate-key .actual{background:#d67c29;margin-left:7px}
.locate-pin{position:absolute;left:50%;top:50%;transform:translate(-50%,-57px);z-index:13;pointer-events:none;filter:drop-shadow(0 3px 5px #0009)}.locate-pin svg{display:block}
@media(max-width:600px){.locate-question{top:16px;left:14px;width:calc(100vw - 28px);padding:9px 12px;transform:none}.locate-question h1{font-size:28px}.locate-question p{margin-top:3px;font-size:12px}.locate-question .locate-hint br{display:none}.locate-game .curved-dial{--fan-width:137px;--fan-height:53px;--card-gap:64px;--fan-right:12px;top:72%}.locate-revealed .curved-dial{top:79%}.locate-question .locate-distance{margin-top:6px;padding-top:5px}}
@media(max-width:760px) and (orientation:portrait){
 .locate-game .curved-dial,.locate-revealed .curved-dial{top:auto;bottom:max(92px,calc(env(safe-area-inset-bottom) + 84px));left:12px;right:12px;width:auto;height:auto;translate:none;display:flex;gap:8px;pointer-events:none}
}
</style>
