<script setup lang="ts">
import { BookOpen,Info } from 'lucide-vue-next'
import type {Clue,ImageAsset,Target} from '../types'
import { computed,ref,watch,onBeforeUnmount,nextTick } from 'vue'
import {useAsset} from '../composables/useAsset'
const props=defineProps<{clue:Clue;image:ImageAsset;token?:string;target?:Target;demo?:boolean}>()
const crop=ref<HTMLCanvasElement>(), {src}=useAsset(()=>props.image.url,()=>props.token)
const bbox=computed(()=>props.target?.bbox??(props.clue as any).bbox)
let generation=0
async function draw(){const current=++generation;await nextTick();if(!crop.value||!src.value||!bbox.value)return;const img=new Image();img.src=src.value;try{await img.decode()}catch{return}if(current!==generation||!crop.value)return;const [x1,y1,x2,y2]=bbox.value, w=x2-x1,h=y2-y1;if(w<=0||h<=0)return;const scale=Math.min(140/w,80/h);crop.value.width=Math.max(1,Math.round(w*scale));crop.value.height=Math.max(1,Math.round(h*scale));crop.value.getContext('2d')?.drawImage(img,x1,y1,w,h,0,0,crop.value.width,crop.value.height)}
watch([src,bbox],draw,{immediate:true});onBeforeUnmount(()=>generation++)
const attrs=computed(()=>Object.entries(props.clue.professional_attributes??{}))
const method=computed(()=>props.clue.methods?.length?props.clue.methods:props.clue.related_methods??[])
</script>
<template>
  <article class="clue-card">
    <div class="clue-head"><canvas ref="crop" v-show="bbox" class="clue-crop" aria-label="目标局部图"/><div><div class="eyebrow">「{{clue.category}}」· 专业知识</div><h3>{{clue.title||clue.label}}</h3><span v-if="clue.label&&clue.title!==clue.label" class="small muted">{{clue.label}}</span></div><span v-if="demo" class="tag demo-tag">模拟</span></div>
    <p>{{clue.description}}</p>
    <dl v-if="attrs.length" class="attributes"><template v-for="[k,v] in attrs" :key="k"><dt>{{k}}</dt><dd>{{Array.isArray(v)?v.join('、'):typeof v==='object'?JSON.stringify(v):v}}</dd></template></dl>
    <div class="clue-methods"><span v-if="typeof clue.score==='number'"><b>{{clue.score.toFixed(2)}}</b> {{clue.score_type||'模型分数'}}</span><span v-for="m in method" :key="m" class="method-chip">{{m}}</span></div>
    <p v-if="clue.uncertainty" class="inline-note"><Info :size="14"/>{{clue.uncertainty}}</p>
    <p v-if="clue.knowledge_source" class="source-note"><BookOpen :size="13"/>来源：{{clue.knowledge_source}} · {{clue.review_status}}</p>
  </article>
</template>
