<script setup lang="ts">
import { BookOpen,Info } from 'lucide-vue-next'
import type {Clue,ImageAsset,Target} from '../types'
import { computed,ref,watch,onBeforeUnmount,nextTick } from 'vue'
import {useAsset} from '../composables/useAsset'
import {clueText,uniqueReward,clueProvenance} from '../composables/evidenceText'
const props=defineProps<{clue:Clue;image:ImageAsset;token?:string;target?:Target;demo?:boolean}>()
const crop=ref<HTMLCanvasElement>(), {src}=useAsset(()=>props.image.url,()=>props.token)
const bbox=computed(()=>props.target?.bbox??(props.clue as any).bbox)
let generation=0
async function draw(){const current=++generation;await nextTick();if(!crop.value||!src.value||!bbox.value)return;const img=new Image();img.src=src.value;try{await img.decode()}catch{return}if(current!==generation||!crop.value)return;const [x1,y1,x2,y2]=bbox.value, w=x2-x1,h=y2-y1;if(w<=0||h<=0)return;const scale=Math.min(240/w,140/h);crop.value.width=Math.max(1,Math.round(w*scale));crop.value.height=Math.max(1,Math.round(h*scale));const ctx=crop.value.getContext('2d');if(!ctx)return;ctx.drawImage(img,x1,y1,w,h,0,0,crop.value.width,crop.value.height);const runs=props.target?.mask_runs;if(runs?.length){const m=new Uint8Array(w*h);for(let i=0;i<runs.length;i+=2)m.fill(1,runs[i],runs[i]+runs[i+1]);const image=ctx.getImageData(0,0,crop.value.width,crop.value.height);for(let y=0;y<image.height;y++)for(let x=0;x<image.width;x++){const k=Math.min(h-1,Math.floor(y/scale))*w+Math.min(w-1,Math.floor(x/scale));if(!m[k])for(let c=0;c<3;c++)image.data[(y*image.width+x)*4+c]=Math.round(image.data[(y*image.width+x)*4+c]*.23)}ctx.putImageData(image,0,0)}}
watch([src,bbox],draw,{immediate:true});onBeforeUnmount(()=>generation++)
const attrs=computed(()=>Object.entries(props.clue.professional_attributes??{}))
const method=computed(()=>props.clue.methods?.length?props.clue.methods:props.clue.related_methods??[])
</script>
<template>
  <article class="clue-card">
    <div class="clue-head"><canvas ref="crop" v-show="bbox" class="clue-crop" aria-label="目标局部图"/><div><div class="eyebrow">{{demo?clue.category+" · ":""}}视觉证据</div><h3>{{clue.recognized_label||clue.title||clue.label}}</h3><span v-if="!clue.recognized_label&&clue.label&&clue.title!==clue.label" class="small muted">{{clue.label}}</span></div><span v-if="demo" class="tag demo-tag">模拟</span></div>
    <p class="target-hint">{{clueText(clue)}}</p>
    <p v-if="clueProvenance(clue)" class="clue-provenance" aria-label="线索文本来源">{{clueProvenance(clue)}}</p>
    <p v-if="uniqueReward(clue)" class="verified-marker" role="status">{{uniqueReward(clue)}}</p>
    <p v-if="clue.region_type?.includes('semantic')" class="inline-note">语义区域 · 非独立物体实例</p>
    <h4 v-if="clue.technical_analysis?.length" class="eyebrow">实际计算机视觉参数</h4><ul v-if="clue.technical_analysis?.length" class="technical-facts"><li v-for="(fact,i) in clue.technical_analysis" :key="i">{{fact}}</li></ul>
    <h4 v-if="attrs.length&&!clue.technical_analysis?.length" class="eyebrow">计算机视觉参数</h4><dl v-if="attrs.length&&!clue.technical_analysis?.length" class="attributes"><template v-for="[k,v] in attrs" :key="k"><dt>{{k}}</dt><dd>{{Array.isArray(v)?v.join('、'):typeof v==='object'?JSON.stringify(v):v}}</dd></template></dl>
    <div class="clue-methods"><span v-if="(demo||!clue.technical_analysis?.length)&&typeof clue.score==='number'"><b>{{clue.score.toFixed(2)}}</b> {{clue.score_type||'模型分数'}}</span><span v-for="m in method" :key="m" class="method-chip">{{m}}</span></div>
    <p v-if="clue.uncertainty" class="inline-note"><Info :size="14"/>{{clue.uncertainty}}</p>
    <p v-if="clue.knowledge_source" class="source-note"><BookOpen :size="13"/>来源：{{clue.knowledge_source}} · {{clue.review_status}}</p>
  </article>
</template>
