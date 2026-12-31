<script setup lang="ts">
import {computed} from 'vue'
import { Layers3,Eye,Info } from 'lucide-vue-next'
const props=defineProps<{annotations:Record<string,unknown>;modelValue:string[]}>()
const emit=defineEmits<{'update:modelValue':[string[]]}>()
const options=[{id:'detections',label:'目标检测',desc:'矩形框与分类标签'},{id:'instances',label:'实例分割',desc:'独立对象轮廓'},{id:'semantic',label:'语义分割',desc:'像素级类别区域'},{id:'ocr',label:'OCR',desc:'文本几何区域'},{id:'classification',label:'分类结果',desc:'类别及模型分数'}]
const list=computed(()=>options.map(x=>({...x,count:Array.isArray(props.annotations[x.id])?(props.annotations[x.id] as unknown[]).length:props.annotations[x.id]?1:0})))
function toggle(k:string){emit('update:modelValue',props.modelValue.includes(k)?props.modelValue.filter(x=>x!==k):[...props.modelValue,k])}
const selectedData=computed(()=>props.modelValue.filter(k=>Array.isArray(props.annotations[k])).flatMap(k=>(props.annotations[k] as any[]).map(x=>({key:k,label:x.class_name??x.predicted_label??x.recognized_text??x.label??x.target_id,score:x.score??x.recognition_score,detail:x.translation??(Array.isArray(x.candidate_labels)?x.candidate_labels.map((n:any)=>typeof n==='string'?n:n.label).join('、'):'') ,model:x.model_name??x.model_version}))))
</script>
<template><section class="review-layers"><div class="section-title"><Layers3 :size="17"/><h3>算法图层</h3><span class="tag">免费开放</span></div><div class="layer-grid"><label v-for="x in list" :key="x.id" class="layer-option"><input type="checkbox" :checked="modelValue.includes(x.id)" :disabled="!x.count" @change="toggle(x.id)"/><span><b>{{x.label}} <i class="mono">{{x.count}}</i></b><small>{{x.desc}}</small></span><Eye :size="15"/></label></div>
 <div v-if="selectedData.length" class="algorithm-list"><div v-for="(x,i) in selectedData" :key="i"><span>{{x.label??'目标'}} <small>{{x.model}}</small></span><span>{{typeof x.score==='number'?x.score.toFixed(2):''}} <small>{{x.detail}}</small></span></div></div>
 <p class="inline-note"><Info :size="14"/>图层结果为模拟演示或题库预计算输出；模型分数不等同于真实地理位置的概率。</p></section></template>
