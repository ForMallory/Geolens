<script setup lang="ts">
import { computed, ref, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import maplibregl, {type Map as GLMap, type StyleSpecification, type LngLatLike} from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { Globe2,Layers,Route,Mountain,Maximize2,Minimize2,RotateCcw,MapPin,Plus,Minus,Target as Aim,Info,Check } from 'lucide-vue-next'
import { request,assetUrl } from '../api/client'
import type {MapConfig,Position} from '../types'
const props=defineProps<{position:Position|null;actual?:Position|null;locked?:boolean;busy?:boolean}>()
const emit=defineEmits<{pick:[Position];submit:[];ready:[];photo:[]}>()
const mapEl=ref<HTMLElement>(),config=ref<MapConfig|null>(null),mode=ref<'boundary'|'terrain'|'roads'>('boundary'),terrainRoads=ref(false),fullscreen=ref(false),loading=ref(true),error=ref(''),hoverReady=ref(false)
let map:GLMap|undefined,marker:maplibregl.Marker|undefined,trueMarker:maplibregl.Marker|undefined,observer:ResizeObserver|undefined
const modes=[{key:'boundary' as const,label:'边界',icon:Layers},{key:'terrain' as const,label:'地形',icon:Mountain},{key:'roads' as const,label:'道路',icon:Route}]
const legend=computed(()=>config.value?.color_mapping?.filter(x=>x.elevation_m>=0)??[])
const lngLat=(p:Position):LngLatLike=>[p.longitude,p.latitude]
const label=(p:Position)=>({latitude:Math.max(-85,Math.min(85,p.latitude)),longitude:((p.longitude+180)%360+360)%360-180})
function overviewZoom(){const el=mapEl.value;return Math.max(-1.5,Math.min(1,Math.log2(Math.max(120,Math.min(el?.clientWidth??450,el?.clientHeight??410))/512)-.02))}
function reset(){map?.easeTo({center:[0,0],zoom:overviewZoom(),duration:matchMedia('(prefers-reduced-motion: reduce)').matches?0:200})}
function placeAtCenter(){if(map&&!props.locked){let c=map.getCenter();emit('pick',label({longitude:c.lng,latitude:c.lat}))}}
function style(c:MapConfig):StyleSpecification{
 return {version:8,sources:{
  boundary:{type:'geojson',data:assetUrl(c.layers.boundary)},
  result:{type:'geojson',data:{type:'FeatureCollection',features:[]}}
 },layers:[
  {id:'ocean',type:'background',paint:{'background-color':'#0b2330'}},
  {id:'land',type:'fill',source:'boundary',paint:{'fill-color':'#28525b','fill-opacity':.93}},
  {id:'borders',type:'line',source:'boundary',paint:{'line-color':'#8eb9bb','line-opacity':.82,'line-width':['interpolate',['linear'],['zoom'],0,.55,4,.85,8,1.5]}},
  {id:'result-line',type:'line',source:'result',paint:{'line-color':'#ffb851','line-width':2.3,'line-dasharray':[2,2]}}
 ]}
}
async function load(){loading.value=true;error.value='';try{
 config.value=await request<MapConfig>('/maps/config');await nextTick();if(!mapEl.value)return
 hoverReady.value=false;map?.remove();map=new maplibregl.Map({container:mapEl.value,style:style(config.value),center:[0,0],zoom:overviewZoom(),minZoom:-2,maxZoom:11,renderWorldCopies:false,attributionControl:false,dragRotate:false,pitchWithRotate:false,touchPitch:false});
 map.on('load',()=>{loading.value=false;hoverReady.value=true;applyMode();markers();emit('ready')})
 map.on('click',e=>{if(!props.locked)emit('pick',label({longitude:e.lngLat.lng,latitude:e.lngLat.lat}))})
 map.on('error',e=>{error.value='部分地图图层加载失败。';if(!map?.isStyleLoaded())loading.value=false;console.warn('[GeoLens] map',e.error?.message)})
 map.addControl(new maplibregl.ScaleControl({maxWidth:90,unit:'metric'}),'bottom-left')
 observer?.disconnect();observer=new ResizeObserver(()=>map?.resize());observer.observe(mapEl.value)
 }catch(e){console.error('[GeoLens] map initialization',e);loading.value=false;error.value='地图初始化失败，请检查浏览器 WebGL。'}
}
function ensureRelief(){
 if(!map||!config.value||map.getSource('relief'))return
 map.addSource('relief',{type:'image',url:assetUrl(config.value.layers.terrain),coordinates:config.value.terrain_bounds as any})
 map.addLayer({id:'relief',type:'raster',source:'relief',layout:{visibility:'none'},paint:{'raster-opacity':1,'raster-fade-duration':0}},'borders')
}
function ensureRoads(){
 if(!map||!config.value||map.getSource('roads'))return
 map.addSource('roads',{type:'geojson',data:assetUrl(config.value.layers.roads)})
 const specs=[{cls:'primary',minzoom:6,color:'#a29b81',max:1.2},{cls:'trunk',minzoom:4,color:'#cfb176',max:1.8},{cls:'motorway',minzoom:2,color:'#dfa76d',max:2.4}]
 for(const s of specs)map.addLayer({id:'road-'+s.cls,type:'line',source:'roads',minzoom:s.minzoom,filter:['==',['get','class'],s.cls],layout:{visibility:'none'},paint:{'line-color':s.color,'line-width':['interpolate',['linear'],['zoom'],s.minzoom,.55,10,s.max],'line-opacity':.9}},'result-line')
}
function applyMode(){if(!map||!hoverReady.value)return
 const terrain=mode.value==='terrain',roads=mode.value==='roads'||terrain&&terrainRoads.value
 if(terrain)ensureRelief();if(roads)ensureRoads()
 if(map.getLayer('relief'))map.setLayoutProperty('relief','visibility',terrain?'visible':'none')
 map.setLayoutProperty('land','visibility',terrain?'none':'visible')
 for(const id of ['road-primary','road-trunk','road-motorway'])if(map.getLayer(id))map.setLayoutProperty(id,'visibility',roads?'visible':'none')
}
function markerElement(which:'guess'|'actual'){let el=document.createElement('div');el.className='geo-marker '+which;el.setAttribute('aria-label',which==='guess'?'玩家位置':'真实位置');const inner=document.createElement('span');inner.className='marker-center';el.append(inner);return el}
function markers(){
 if(!map||!hoverReady.value)return
 marker?.remove();trueMarker?.remove();marker=undefined;trueMarker=undefined
 if(props.position){marker=new maplibregl.Marker({element:markerElement('guess'),anchor:'center',draggable:!props.locked}).setLngLat(lngLat(props.position)).addTo(map);marker.on('dragend',()=>{const p=marker?.getLngLat();if(p&&!props.locked)emit('pick',label({longitude:p.lng,latitude:p.lat}))})}
 if(props.actual){trueMarker=new maplibregl.Marker({element:markerElement('actual'),anchor:'center'}).setLngLat(lngLat(props.actual)).addTo(map)}
 const features:any[]=[]
 if(props.position&&props.actual){let a=props.position,b=props.actual;let dx=b.longitude-a.longitude;if(Math.abs(dx)>180){const east=dx<0;let bl=b.longitude+(east?360:-360);let cross=east?180:-180;let t=(cross-a.longitude)/(bl-a.longitude),y=a.latitude+(b.latitude-a.latitude)*t;features.push({type:'Feature',properties:{},geometry:{type:'MultiLineString',coordinates:[[[a.longitude,a.latitude],[cross,y]],[[east?-180:180,y],[b.longitude,b.latitude]]]}})}else{features.push({type:'Feature',properties:{},geometry:{type:'LineString',coordinates:[[a.longitude,a.latitude],[b.longitude,b.latitude]]}})}}
 ;(map.getSource('result') as maplibregl.GeoJSONSource)?.setData({type:'FeatureCollection',features})
}
watch([mode,terrainRoads],applyMode)
watch([()=>props.position,()=>props.actual,()=>props.locked],markers,{deep:true})
watch(()=>props.locked,locked=>{if(locked)fullscreen.value=false})
watch(fullscreen,async()=>{await nextTick();map?.resize()})
function exitFull(e:KeyboardEvent){if(e.key==='Escape'&&fullscreen.value)fullscreen.value=false}
onMounted(()=>{load();window.addEventListener('keydown',exitFull)})
onBeforeUnmount(()=>{window.removeEventListener('keydown',exitFull);observer?.disconnect();map?.remove()})
</script>
<template>
 <section class="map-panel" :class="{expanded:fullscreen}" aria-label="世界地图">
  <div class="map-heading"><div><div class="eyebrow"><Globe2 :size="14"/> 免费定位</div><h2>世界地图</h2></div><button class="btn ghost mobile-jump" @click="fullscreen=false;emit('photo')">返回照片</button><button class="icon-btn" :aria-label="fullscreen?'退出地图全屏':'地图全屏'" :title="fullscreen?'退出全屏':'全屏地图'" @click="fullscreen=!fullscreen"><Minimize2 v-if="fullscreen" :size="19"/><Maximize2 v-else :size="19"/></button></div>
  <div class="map-mode segmented"><button v-for="m in modes" :key="m.key" :aria-pressed="mode===m.key" :class="{active:mode===m.key}" @click="mode=m.key"><component :is="m.icon" :size="15"/>{{m.label}}</button></div>
  <div v-if="mode==='terrain'" class="map-extra"><label class="toggle"><input type="checkbox" v-model="terrainRoads"/>叠加道路</label></div>
  <div class="map-canvas">
    <div ref="mapEl" class="map-root" aria-label="无地名世界地图，点击定位" tabindex="0"></div>
    <div v-if="loading" class="asset-state"><span class="loader"/>正在读取地图…</div>
    <div v-if="error" class="map-error" role="alert">{{error}} <button class="btn tiny ghost" @click="load">重试</button></div>
    <div v-if="hoverReady" class="map-zoom"><button class="icon-btn" @click="map?.zoomIn()" title="地图放大" aria-label="地图放大"><Plus :size="18"/></button><button class="icon-btn" @click="map?.zoomOut()" title="地图缩小" aria-label="地图缩小"><Minus :size="18"/></button><button class="icon-btn" @click="reset" title="地图重置" aria-label="地图重置"><RotateCcw :size="15"/></button></div>
    <div v-if="!locked&&hoverReady" class="center-crosshair" aria-hidden="true"><Aim :size="25"/></div>
  </div>
  <div v-if="mode==='terrain'" class="legend legend-map"><span v-for="x in legend" :key="x.elevation_m"><i :style="{background:x.color}"/>{{x.elevation_m}}m</span></div>
  <div v-if="mode==='roads'" class="road-legend small"><span><i class="motorway"/>高速</span><span><i class="trunk"/>国家干线</span><span><i class="primary"/>区域干线</span></div>
  <p v-if="config?.notice" class="map-notice"><Info :size="14"/>{{config.notice}}</p>
  <div class="map-action">
    <div v-if="locked" class="map-marker-status"><span class="two-dots"><i/><i/></span>玩家位置 · 真实位置</div>
    <template v-else>
      <div class="map-marker-status"><MapPin :size="17"/><output v-if="position" class="mono" aria-label="所选纬度和经度">{{position.latitude.toFixed(4)}}°, {{position.longitude.toFixed(4)}}°</output><span v-else>点击地图或标记中心</span></div>
      <button class="btn ghost full" :disabled="!hoverReady" @click="placeAtCenter"><Aim :size="15"/>标记地图中心</button>
      <button class="btn primary full submit-btn" :disabled="!position||busy" @click="emit('submit')"><Check :size="19"/> {{busy?'正在提交…':'确认定位'}}</button>
      <p class="small dim text-center">{{position?'拖动标记或点击地图可修改位置。':''}}提交后免费解锁全部分析结果。</p>
    </template>
  </div>
 </section>
</template>
