<script setup lang="ts">
import { Compass } from 'lucide-vue-next'
</script>
<template>
  <router-link to="/" class="brand" aria-label="GeoLens 探索大厅" title="返回探索大厅">
    <Compass :size="32" :stroke-width="1.7"/>
    <span class="brand-name" translate="no">Geo<span>Lens</span></span>
  </router-link>
</template>
