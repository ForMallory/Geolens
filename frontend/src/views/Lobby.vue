<script setup lang="ts">
import {ref,onMounted,computed} from 'vue'
import {useRouter} from 'vue-router'
import Leaderboard from '../components/Leaderboard.vue'
import {clearGame} from '../stores/game'
import {space} from '../space'
import CurvedDial from '../components/CurvedDial.vue'
const router=useRouter(),focus=ref('play'),showRank=ref(false)
onMounted(clearGame)
const items=computed(()=>[{id:'play',label:'开始游戏'},{id:'locate',label:'环球寻踪',detail:space.practiceMode==='unavailable'?'待官方国界数据':undefined,blocked:space.practiceMode==='unavailable'},{id:'tutorial',label:'新手教程'},{id:'leaderboard',label:'排行榜'}])
function enter(id:string){if(id==='leaderboard'){showRank.value=!showRank.value;return}if(id==='locate'&&space.practiceMode==='unavailable')return;if(items.value.some(x=>x.id===id)){showRank.value=false;router.push(id==='play'?'/play':id==='locate'?'/locate':'/tutorial')}}
</script>
<template>
 <main class="home">
  <h1 class="home-wordmark" translate="no">GeoLens</h1>
  <section v-if="showRank" class="lobby-rank"><Leaderboard/></section>
  <CurvedDial v-model="focus" :items="items" :active="showRank?'leaderboard':null" label="选择游戏入口" @activate="enter"/>
 </main>
</template>
