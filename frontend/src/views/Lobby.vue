<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ArrowRight, BookOpen, ScanSearch, Mountain, MapPin, Globe2 } from 'lucide-vue-next'
import Brand from '../components/Brand.vue'
import ReliefGlobe from '../components/ReliefGlobe.vue'
import { savedProgress } from '../stores/game'
import { request, assetUrl } from '../api/client'
import type { Session, Review, Question } from '../types'

const session = ref<Session|null>(null)
const sample = ref<Question>()
const failed = ref(false)
const abort = new AbortController()
const finished = computed(()=>session.value?.status === 'finished')
const action = computed(()=>finished.value ? '查看整局结果' : session.value ? '继续探索' : '开始探索')
const stages = [
  { icon:ScanSearch, title:'观察现场', text:'放大路牌、建筑和植被。先用肉眼找出能缩小范围的细节。' },
  { icon:Mountain, title:'验证推断', text:'每题有 100 EP。鉴定目标、比较参考照片，或旋转三维地形核对山势。' },
  { icon:MapPin, title:'标记位置', text:'在无地名地图上落点，提交后对照真实地点和误差。每保留 1 EP 加 10 分。' }
]
onMounted(()=>{
  const signal = abort.signal
  savedProgress(signal).then(value=>{session.value=value}).catch(()=>{ /* /play handles expired sessions */ })
  request<Review>('/tutorial',{signal}).then(data=>{sample.value=data.question;failed.value=!data.question}).catch(()=>{failed.value=true})
})
onBeforeUnmount(()=>abort.abort())
</script>
<template>
  <div class="lobby">
    <header class="topbar">
      <Brand/>
      <nav aria-label="探索导航">
        <router-link to="/">探索大厅</router-link>
        <router-link to="/tutorial"><BookOpen :size="17"/>新手指导</router-link>
      </nav>
    </header>
    <main>
      <section class="hero">
        <ReliefGlobe/>
        <div class="launch">
          <div class="mission-label"><Globe2 :size="18"/> 全球挑战</div>
          <h1>GeoLens</h1>
          <h2>一张照片，锁定世界一角。</h2>
          <p>从街景中提取线索，在世界地图上标出拍摄地。</p>
          <div class="launch-actions">
            <router-link class="btn primary" to="/play">{{action}} <ArrowRight :size="19"/></router-link>
            <router-link class="btn ghost" to="/tutorial">免费练习</router-link>
          </div>
          <div v-if="session" class="mission-meta" role="status">
            <span>{{finished?'已完成':'第 '+(session.question_index+1)+' / '+session.total_questions+' 题'}}</span>
            <span>{{session.total_score.toLocaleString('zh-CN')}} 分</span>
            <span v-if="!finished">剩余 {{session.remaining_ep}} EP</span>
          </div>
          <div v-else class="mission-meta"><span>单人推理</span><span>不限时</span><span>每题最高 6,000 分</span></div>
        </div>
        <small class="source">地形示意 · NOAA ETOPO1</small>
      </section>
      <section class="field-guide">
        <figure v-if="!failed" :aria-busy="!sample">
          <img v-if="sample" :src="assetUrl(sample.image.url)" alt="新手指导中的街道实景" loading="lazy" @error="failed=true"/>
          <span v-else class="loader" role="status" aria-label="正在载入练习照片"/>
          <figcaption v-if="sample?.image_credit">{{sample.image_credit.author}} ·
            <a :href="sample.image_credit.license_url" target="_blank" rel="noopener noreferrer">{{sample.image_credit.license}}</a>
          </figcaption>
        </figure>
        <div>
          <h2>从照片到坐标</h2>
          <ol>
            <li v-for="stage in stages" :key="stage.title">
              <component :is="stage.icon" :size="22"/>
              <div><h3>{{stage.title}}</h3><p>{{stage.text}}</p></div>
            </li>
          </ol>
          <router-link to="/tutorial">进入新手指导 <ArrowRight :size="16"/></router-link>
        </div>
      </section>
    </main>
    <footer class="app-footer">GeoLens · 演示题库使用真实照片与模拟视觉分析结果</footer>
  </div>
</template>
