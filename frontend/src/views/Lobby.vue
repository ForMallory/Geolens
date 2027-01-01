<script setup lang="ts">
import {ref} from 'vue'
import {useRouter} from 'vue-router'
import CurvedDial from '../components/CurvedDial.vue'
const router=useRouter(),focus=ref('play')
const items=[{id:'play',label:'开始游戏'},{id:'tutorial',label:'新手教程'}]
function enter(id:string){if(items.some(x=>x.id===id))router.push(id==='play'?{path:'/play',query:{new:'1'}}:'/tutorial')}
</script>
<template>
 <main class="home">
  <h1 class="home-wordmark" translate="no">GeoLens</h1>
  <CurvedDial v-model="focus" :items="items" label="选择游戏入口" @activate="enter"/>
 </main>
</template>
