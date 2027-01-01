<script setup lang="ts">
import ReliefGlobe from '../components/ReliefGlobe.vue'
import Brand from '../components/Brand.vue'
import {computed,onMounted,ref} from 'vue'
import { Flag, RotateCcw, Target, Zap, CircleHelp, GitCompareArrows, ScanSearch, Mountain, ArrowRight} from 'lucide-vue-next'
import {game,openGame} from '../stores/game'
import {useRouter} from 'vue-router'
const router=useRouter()
const loading=ref(false)
const summary=computed(()=>game.summary)
const rounds=computed(()=>summary.value?.results??summary.value?.rounds??[])
const maxScore=computed(()=>rounds.value.length*6000)
const format=(x:number|undefined)=>Math.round(x??0).toLocaleString('zh-CN')
const totalEp=computed(()=>summary.value?.remaining_ep_total??summary.value?.total_remaining_ep??Math.round(rounds.value.reduce((a,b)=>a+(b.ep_bonus??0)/10,0)))
const stats=computed(()=>summary.value?.tool_stats??{})
async function init(){loading.value=true;if(!summary.value)await openGame();loading.value=false;if(game.session&&game.session.status!=='finished')router.replace('/play')}
async function restart(){loading.value=true;await openGame(true);loading.value=false;if(game.session?.status==='playing')router.push('/play')}
onMounted(init)
</script>
<template>
 <div class="app-shell"><header class="topbar"><Brand/><div class="header-progress"><div class="progress-copy"><span>整局结算</span></div><div class="progress-track"><i v-for="i in rounds.length||5" :key="i" class="done"/></div></div><div class="header-stat"><span>累计得分</span><strong class="mono">{{format(summary?.total_score)}}</strong></div><button class="btn ghost help-btn" @click="router.push('/tutorial')"><CircleHelp :size="18"/>帮助</button></header>
 <main class="summary-main"><section v-if="loading||game.loading" class="workspace-state"><span class="loader large"/>正在统计整局结果…</section><section v-else-if="!summary" class="workspace-state"><h2>暂无结算数据</h2><p role="alert">{{game.error}}</p><button class="btn primary" @click="restart">开始游戏</button></section><template v-else>
 <div class="summary-top"><ReliefGlobe/><div class="eyebrow"><Flag :size="16"/> 整局结算</div><h1>探索完成</h1><p>定位得分与剩余 EP 奖励已计入总分。</p><div class="summary-score"><b>{{format(summary.total_score)}}</b><span>/ {{format(maxScore)}} 分</span></div><div class="summary-bar"><i :style="{width:Math.min(100,summary.total_score/Math.max(1,maxScore)*100)+'%'}"/></div></div>
 <div class="summary-metrics"><div><Target :size="21"/><span>平均定位误差</span><strong>{{(summary.average_error_km??summary.average_distance_km??0).toFixed(1)}} <small>km</small></strong></div><div><Flag :size="21"/><span>完成题数</span><strong>{{rounds.length}}</strong></div><div><Zap :size="21"/><span>剩余 EP 总计</span><strong>{{format(totalEp)}}</strong></div></div>
 <div class="summary-card"><div class="section-title"><Flag :size="17"/><h2>逐题结算</h2><span class="tag">模拟题库</span></div><div class="summary-table-wrap"><table><thead><tr><th>题目</th><th>真实地点</th><th>定位误差</th><th>定位分</th><th>EP 奖励</th><th>总分</th></tr></thead><tbody><tr v-for="(r,i) in rounds" :key="r.question_id"><td class="mono">#{{String(i+1).padStart(2,'0')}}</td><td>{{r.true_position?.label??r.location_label??'未记录'}}</td><td data-label="定位误差">{{r.distance_km.toFixed(1)}} km</td><td data-label="定位分">{{format(r.location_score)}}</td><td data-label="EP 奖励">+{{format(r.ep_bonus)}}</td><td data-label="总分"><div class="round-bar" :style="{ '--score': (r.total_score/60)+'%' }"><b>{{format(r.total_score)}}</b></div></td></tr></tbody></table></div></div>
 <div class="summary-card"><div class="section-title"><ScanSearch :size="18"/><h2>探索工具统计</h2></div><div class="summary-tools"><div><ScanSearch :size="22"/><span>点击推理</span><b>{{stats.inspect??0}}</b></div><div><GitCompareArrows :size="22"/><span>特征比较</span><b>{{stats.match??0}}</b></div><div><Mountain :size="22"/><span>立体地形</span><b>{{stats.terrain??0}}</b></div></div></div>
 <div class="summary-actions"><router-link class="btn ghost" to="/">返回大厅</router-link><button class="btn ghost" @click="router.push('/tutorial')">重温新手指导 <ArrowRight :size="17"/></button><button class="btn primary" @click="restart"><RotateCcw :size="18"/> 重新开始</button></div>
 </template></main><footer class="app-footer"><span>GeoLens · 计算机视觉地理推理</span><span>阶段一 / 模拟结果</span></footer></div>
</template>
