<script setup lang="ts">
import WorldMap from './components/WorldMap.vue'

import { RouterView } from 'vue-router'
</script>
<template><WorldMap/><RouterView v-slot="{ Component, route }"><component :is="Component" :key="route.path" /></RouterView></template>
