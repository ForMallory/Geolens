<script setup lang="ts">
import {onMounted,onBeforeUnmount,ref} from 'vue'
import {Trophy} from 'lucide-vue-next'
import {request} from '../api/client'
import type {LeaderboardResponse} from '../types'
const board=ref<LeaderboardResponse|null>(null),error=ref(false),loading=ref(true)
const controller=new AbortController()
async function load(){loading.value=true;error.value=false;try{board.value=await request<LeaderboardResponse>('/leaderboard',{signal:controller.signal})}catch{if(!controller.signal.aborted)error.value=true}finally{loading.value=false}}
onMounted(load);onBeforeUnmount(()=>controller.abort())
</script>
<template><div class="leaderboard" aria-label="匿名最高分榜">
 <header><Trophy :size="19"/><h2>最高分榜 TOP 10</h2></header><p>每轮五题 · 满分 5000 · 匿名</p>
 <p v-if="loading" role="status">正在读取记录…</p><p v-else-if="error" role="alert">排行榜暂无响应 <button @click="load">重试</button></p>
 <p v-else-if="!board?.entries.length">还没有完整五题的记录。</p>
 <ol v-else><li v-for="entry in board.entries" :key="entry.rank"><span>#{{ entry.rank }}</span><strong>{{entry.total_score.toLocaleString('zh-CN')}} 分</strong><small>{{entry.average_error_km.toFixed(1)}} km</small></li></ol>
</div></template>
<style scoped>
.leaderboard{pointer-events:auto;padding:12px 14px;background:#151617f2;border:2px solid #f5f4ec;color:#f5f4ec;box-shadow:5px 5px 0 #000b;border-radius:1px;max-height:52dvh;overflow:auto}
header{display:flex;align-items:center;gap:7px;color:#f1cf70}h2{margin:0;font-size:16px;font-weight:900}p{font-size:12px;color:#deded6;margin:6px 0}ol{list-style:none;padding:0;margin:7px 0 0}li{display:grid;grid-template-columns:34px 1fr auto;align-items:center;gap:8px;padding:5px;border-top:1px solid #555}li strong{font-family:Consolas,monospace}li small{color:#ddd;font-size:11px}button{font:inherit;min-height:44px;color:#111;background:#f5f4ec;border:2px solid #111;padding:3px 8px}
</style>
