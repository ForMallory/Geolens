<script setup lang="ts">
import {computed,ref} from 'vue'
import type {Terrain} from '../types'
import TerrainPanel from './TerrainPanel.vue'
import PhotoMesh from './PhotoMesh.vue'
const props=defineProps<{terrain:Terrain;token?:string;demo?:boolean}>()
defineEmits<{back:[]}>()
const mode=ref<'photo'|'regional'>(props.terrain.photo_mesh?'photo':'regional')
const visibleTerrain=computed(()=>props.terrain.photo_mesh?{...props.terrain,scales:props.terrain.scales.filter(s=>s.scale_id==='regional')}:props.terrain)
</script>
<template><div><div v-if="terrain.photo_mesh" class="segmented real-terrain-tabs"><button :class="{active:mode==='photo'}" @click="mode='photo'">照片三维场景</button><button :class="{active:mode==='regional'}" @click="mode='regional'">15 × 15 km 地形</button></div><PhotoMesh v-if="mode==='photo'&&terrain.photo_mesh" :mesh="terrain.photo_mesh" :token="token" @back="$emit('back')"/><TerrainPanel v-else :terrain="visibleTerrain" :token="token" :demo="demo" @back="$emit('back')"/></div></template>
