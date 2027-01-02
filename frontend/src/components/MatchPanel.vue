<script setup lang="ts">
import { computed,ref,onMounted,onBeforeUnmount,nextTick } from 'vue'
import { ArrowLeft,GitCompareArrows,Info } from 'lucide-vue-next'
import ImageCanvas from './ImageCanvas.vue'
import type {ImageAsset,Match,Point} from '../types'
import {matchState,matchStatusText,formatMetric,cleanReward} from '../composables/evidenceText'
const props=defineProps<{match:Match;image:ImageAsset;token?:string;demo?:boolean}>()
defineEmits<{back:[]}>()
const linkLines=ref(true),keypoints=ref(true),compare=ref<HTMLElement>(),source=ref<Point[]>([]),reference=ref<Point[]>([]),bounds=ref({x:0,y:0,width:0,height:0}),sourceRect=ref({left:0,top:0,right:0,bottom:0}),referenceRect=ref({left:0,top:0,right:0,bottom:0})
const state=computed(()=>matchState(props.match))
const useFull=ref(true)
const full=computed(()=>!!props.match.reference_full_image&&useFull.value)
const refImage=computed(()=>full.value?props.match.reference_full_image:props.match.reference_image)
const refGeometry=computed(()=>full.value?props.match.reference_full_geometry:props.match.reference_target_geometry)
const refPoints=computed(()=>full.value?(props.match.reference_full_keypoints??[]):props.match.reference_keypoints)
const reliable=computed(()=>state.value==='geometry')
function measure(){nextTick(()=>{let b=compare.value?.getBoundingClientRect();if(b)bounds.value={x:b.left,y:b.top,width:b.width,height:b.height}})}
let observer:ResizeObserver
onMounted(()=>{observer=new ResizeObserver(measure);if(compare.value)observer.observe(compare.value);window.addEventListener('scroll',measure,true);measure()})
onBeforeUnmount(()=>{observer?.disconnect();window.removeEventListener('scroll',measure,true)})
const lines=computed(()=>{
 if(!reliable.value||!linkLines.value||!keypoints.value)return []
 const b=bounds.value
 const inside=(p:Point,r:{left:number;top:number;right:number;bottom:number})=>p[0]>=r.left&&p[0]<=r.right&&p[1]>=r.top&&p[1]<=r.bottom
 return props.match.matches.map(m=>Array.isArray(m)?{a:m[0],b:m[1],inlier:true}:{a:m.source_index,b:m.reference_index,inlier:m.inlier!==false}).filter(m=>m.inlier&&source.value[m.a]&&reference.value[m.b]&&inside(source.value[m.a],sourceRect.value)&&inside(reference.value[m.b],referenceRect.value)).map(m=>{
  const A=source.value[m.a],B=reference.value[m.b];return{x1:A[0]-b.x,y1:A[1]-b.y,x2:B[0]-b.x,y2:B[1]-b.y}
 })
})
const pct=(n:number|undefined)=>typeof n==='number'?(n<=1?n*100:n).toFixed(0)+'%':'—'
</script>
<template>
  <div class="result-pane match-pane">
    <div class="result-heading"><button class="btn ghost" @click="$emit('back')"><ArrowLeft :size="16"/>返回原图</button><h2><GitCompareArrows :size="18"/> 特征比较</h2><span class="tag demo-tag">{{state==='none'?'无可靠匹配':demo?'模拟匹配':'真实视觉匹配'}}</span></div>
    <div class="compare-toolbar"><label v-if="match.reference_full_image" class="toggle"><input v-model="useFull" type="checkbox"/> 展示参考全图</label><label v-if="demo||reliable" class="toggle"><input v-model="keypoints" type="checkbox"/> 关键点</label><label v-if="demo||reliable" class="toggle"><input v-model="linkLines" :disabled="!reliable" type="checkbox"/> 对应连线</label><span class="dim small">两图可独立缩放与拖动</span></div>
    <div ref="compare" class="compare-grid" :class="{'single-reference':state==='none'}">
      <ImageCanvas :image="image" :token="token" :fixed-geometry="match.source_target_geometry" :keypoints="match.source_keypoints" :show-keypoints="keypoints&&(demo||reliable)" :interactive="false" label="现场原图" @positions="(p,r)=>{source=p;sourceRect=r;measure()}"/>
      <ImageCanvas v-if="refImage&&state!=='none'" :image="refImage" :token="token" :fixed-geometry="refGeometry??undefined" :keypoints="refPoints" :show-keypoints="keypoints&&(demo||reliable)" :interactive="false" label="视觉参考图" :sub-label="full?'参考原图 · 已标注区域':match.reference_is_crop?'独立参考区域':'地点隐去'" @positions="(p,r)=>{reference=p;referenceRect=r;measure()}"/>
      <svg v-if="lines.length" class="matching-lines" :viewBox="'0 0 '+bounds.width+' '+bounds.height" aria-hidden="true"><line v-for="(l,i) in lines" :key="i" v-bind="l" stroke="#f0c779" stroke-width="1.4" stroke-opacity=".75" stroke-dasharray="4 3"/></svg>
    </div>
    <p v-if="state!=='none'&&match.reference_image?.image_credit" class="photo-credit">参考图：{{match.reference_image.image_credit.author}} · <a v-if="match.reference_image.image_credit.license_url" :href="match.reference_image.image_credit.license_url" rel="noopener noreferrer" target="_blank">{{match.reference_image.image_credit.license}}</a><span v-else>{{match.reference_image.image_credit.license}}</span></p>
    <p v-if="match.match_explanation&&state!=='none'" class="target-hint">{{cleanReward(match.match_explanation)}}</p>
    <div v-if="state!=='none'" class="match-metrics"><div><span>余弦相似度</span><b>{{formatMetric(match.similarity_score)}}</b></div><div v-if="typeof match.detection_score==='number'"><span>目标检测分数</span><b>{{pct(match.detection_score)}}</b></div><div><span>局部匹配</span><b>{{match.local_match_count??'—'}}</b></div><div><span>几何内点</span><b>{{match.inlier_count??'—'}}</b></div><div><span>内点率</span><b>{{pct(match.inlier_ratio)}}</b></div></div>
    <p class="inline-note" role="status"><Info :size="15"/>{{demo&&reliable?'已通过模拟几何验证，可查看对应连线。':matchStatusText(match)}} <template v-if="state!=='none'">相似度不是同国概率；地点不保证相同。方法：{{match.matching_method}} · {{match.model_name}}</template></p>
  </div>
</template>
