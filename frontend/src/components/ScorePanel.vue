<script setup lang="ts">
import { Flag, MapPin, ArrowRight, Target, Zap } from 'lucide-vue-next'
import type {Score} from '../types'
defineProps<{score:Score;demo?:boolean;last?:boolean;pending?:boolean;explanation?:string;technicalEffects?:{tech:string;effect:string}[];hideNext?:boolean}>()
defineEmits<{next:[]}>()
const format=(x:number|undefined)=>Math.round(x??0).toLocaleString('zh-CN')
</script>
<template><div class="score-panel" tabindex="-1" aria-label="本题结算"><div class="score-header"><div><div class="eyebrow"><Flag :size="15"/> 定位完成</div><h2>{{demo?'示例已完成':'本题结果'}}</h2></div><div class="score-total"><strong>{{format(score.total_score)}}</strong><span> / {{demo?'5,000':'6,000'}} 分</span></div></div>
 <div class="score-location"><MapPin :size="20"/><span><small>{{technicalEffects?.length?'来源标注地点':'真实地点'}}</small><b>{{score.true_position?.label??score.location_label??'已揭晓'}}</b><small class="mono">{{score.true_position.latitude.toFixed(3)}}°, {{score.true_position.longitude.toFixed(3)}}°</small></span><span class="distance"><small>定位误差</small><b>{{score.distance_km?.toFixed(1)}} km</b></span></div>
 <div v-if="!demo" class="score-parts"><span><Target :size="17"/>定位分 <b>{{format(score.location_score)}}</b></span><span><Zap :size="17"/>EP 奖励 <b>+{{format(score.ep_bonus)}}</b></span></div>
 <section v-if="technicalEffects?.length" class="real-tech-review"><h3>技术复盘 · 实际输出</h3><div v-for="effect in technicalEffects" :key="effect.tech"><b>{{effect.tech}}</b><small>{{effect.effect}}</small></div></section><p v-if="explanation" class="result-explain">{{explanation}}</p>
 <button v-if="!hideNext" class="btn primary full" :disabled="pending" @click="$emit('next')">{{pending?'载入中…':demo?'完成教程':last?'查看整局结果':'下一题'}} <ArrowRight :size="18"/></button>
 </div></template>
