<script setup lang="ts">
import { BookOpen,Info } from 'lucide-vue-next'
import type {Clue,ImageAsset,Target} from '../types'
import { computed,ref,watch,onBeforeUnmount } from 'vue'
import ImageCanvas from './ImageCanvas.vue'
import {useAsset} from '../composables/useAsset'
import {clueText,uniqueReward,clueProvenance} from '../composables/evidenceText'
const props=defineProps<{clue:Clue;image:ImageAsset;token?:string;target?:Target;demo?:boolean}>()
const cropImage=ref<ImageAsset|null>(null), {src}=useAsset(()=>props.image.url,()=>props.token)
const bbox=computed(()=>props.target?.bbox??(props.clue as any).bbox)
let generation=0,cropUrl=''
function clearCrop(){cropImage.value=null;if(cropUrl){URL.revokeObjectURL(cropUrl);cropUrl=''}}
async function draw(){
 const current=++generation;clearCrop()
 if(!src.value||!bbox.value)return
 const img=new Image();img.src=src.value;try{await img.decode()}catch{return}
 if(current!==generation)return
 const [x1,y1,x2,y2]=bbox.value,w=x2-x1,h=y2-y1
 if(!Number.isFinite(w)||!Number.isFinite(h)||w<=0||h<=0)return
 // Keep native crop detail for zoom instead of baking the 200px thumbnail.
 const scale=Math.min(1,1600/w,1600/h),canvas=document.createElement('canvas')
 canvas.width=Math.max(1,Math.round(w*scale));canvas.height=Math.max(1,Math.round(h*scale))
 const ctx=canvas.getContext('2d');if(!ctx)return
 ctx.drawImage(img,x1,y1,w,h,0,0,canvas.width,canvas.height)
 const runs=props.target?.mask_runs
 if(runs?.length){
  const mw=Math.round(w),mh=Math.round(h)
  if(mw>0&&mh>0){
   const m=new Uint8Array(mw*mh)
   for(let i=0;i<runs.length;i+=2)m.fill(1,runs[i],runs[i]+runs[i+1])
   const data=ctx.getImageData(0,0,canvas.width,canvas.height)
   for(let y=0;y<data.height;y++)for(let x=0;x<data.width;x++){
    const k=Math.min(mh-1,Math.floor(y*mh/data.height))*mw+Math.min(mw-1,Math.floor(x*mw/data.width))
    if(!m[k])for(let c=0;c<3;c++)data.data[(y*data.width+x)*4+c]=Math.round(data.data[(y*data.width+x)*4+c]*.23)
   }
   ctx.putImageData(data,0,0)
  }
 }
 const blob=await new Promise<Blob|null>(resolve=>canvas.toBlob(resolve,'image/png'))
 if(current!==generation||!blob)return
 cropUrl=URL.createObjectURL(blob)
 cropImage.value={url:cropUrl,width:canvas.width,height:canvas.height}
}
watch([src,bbox,()=>props.target?.mask_runs],draw,{immediate:true})
onBeforeUnmount(()=>{generation++;clearCrop()})
const attrs=computed(()=>Object.entries(props.clue.professional_attributes??{}))
const method=computed(()=>props.clue.methods?.length?props.clue.methods:props.clue.related_methods??[])
</script>
<template>
  <article class="clue-card">
    <div class="clue-head"><div v-if="cropImage" class="clue-crop zoomable-clue"><ImageCanvas :image="cropImage" :interactive="false" frameless label="目标局部图"/></div><div><div class="eyebrow">{{demo?clue.category+" · ":""}}视觉证据</div><h3>{{clue.recognized_label||clue.title||clue.label}}</h3><span v-if="!clue.recognized_label&&clue.label&&clue.title!==clue.label" class="small muted">{{clue.label}}</span></div><span v-if="demo" class="tag demo-tag">模拟</span></div>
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

<style scoped>
.zoomable-clue{flex:0 0 min(42%,200px)!important;width:min(42%,200px);height:118px;overflow:hidden;touch-action:none}
.zoomable-clue :deep(.photo-view),.zoomable-clue :deep(.photo-viewport){width:100%;height:100%;border-radius:0;touch-action:none}
</style>
