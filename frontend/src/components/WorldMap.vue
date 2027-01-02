<script setup lang="ts">
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { useRoute } from 'vue-router'
import maplibregl, {type Map as GLMap, type StyleSpecification, type LayerSpecification, type SourceSpecification, type LngLatLike} from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { Layers } from 'lucide-vue-next'
import {request,assetUrl} from '../api/client'
import type {MapConfig,Position} from '../types'
import {space,setCenterReader,setResultFitter} from '../space'
import {resultBounds,resultPadding} from '../composables/resultMap'
import {resolveMapSources,MAX_MAP_ZOOM} from '../composables/mapSources'

const route=useRoute()
const mapEl=ref<HTMLElement>(), config=ref<MapConfig|null>(null)
const camera=ref({zoom:0,bearing:0,pitch:0})
const overlay=ref(false), error=ref(''), offline=ref(false)
const networkReady=ref(false), layerError=ref(false), tileIssue=ref(false), overlayReady=ref(false)
const controller=new AbortController()
const providerOptions={
 imagery:import.meta.env.VITE_SATELLITE_XYZ,
 imageryMaxZoom:import.meta.env.VITE_SATELLITE_MAX_ZOOM,
 imageryCredit:import.meta.env.VITE_SATELLITE_ATTRIBUTION,
 imageryNativeResolution:import.meta.env.VITE_SATELLITE_NATIVE_RESOLUTION_METERS,
 overlay:import.meta.env.VITE_ADMIN_OVERLAY_XYZ || import.meta.env.VITE_COUNTRY_XYZ,
 overlayMaxZoom:import.meta.env.VITE_ADMIN_OVERLAY_MAX_ZOOM,
 overlayCredit:import.meta.env.VITE_ADMIN_OVERLAY_ATTRIBUTION
}
const sources=computed(()=>config.value?resolveMapSources(config.value,providerOptions):null)
const mapAllowed=computed(()=>route.path!=='/tutorial'||space.tutorialAllowMap)
const layerAllowed=computed(()=>route.path!=='/tutorial'||space.tutorialAllowLayer)
let map:GLMap|undefined,marker:maplibregl.Marker|undefined,trueMarker:maplibregl.Marker|undefined,observer:ResizeObserver|undefined
let probeGeneration=0
const props={
 get position(){return space.score?.player_position},
 get actual(){return space.score?.true_position},
 locked:true
}
const lngLat=(p:Position):LngLatLike=>[p.longitude,p.latitude]
const duration=()=>matchMedia('(prefers-reduced-motion: reduce)').matches?0:950
const minimum=()=>Math.min(2.2,Math.log2(Math.max(128,Math.min(innerHeight*.73,innerWidth*.86))*Math.PI/512))
function readCenter():Position|null{
 if(!map||!space.ready)return null
 const canvas=map.getCanvas()
 const c=map.unproject([canvas.clientWidth/2,canvas.clientHeight/2]).wrap()
 return Number.isFinite(c.lat)&&Number.isFinite(c.lng)?{latitude:c.lat,longitude:c.lng}:null
}
function sample(moved=false){
 const center=readCenter()
 if(!center)return
 space.center=center
 if(map)camera.value={zoom:map.getZoom(),bearing:map.getBearing(),pitch:map.getPitch()}
 if(moved)space.moveVersion++
}
function travel(){
 // App.vue owns this single map instance. A tutorial exit only resets
 // practice presentation, never the session; toggling the overlay never flies.
 if(route.path==='/')overlay.value=false
 if(!map||!space.ready||space.score&&route.path!=='/')return
 const zoom=route.path==='/'?minimum():route.path==='/summary'?map.getZoom():Math.max(3.5,map.getZoom())
 map.easeTo({zoom,duration:duration()})
}
function style(c:MapConfig,includeOverlay=false):StyleSpecification{
 const s=resolveMapSources(c,providerOptions)
 const mapSources:Record<string,SourceSpecification>={
  satellite:{type:'raster',tiles:[s.imagery],tileSize:256,maxzoom:s.imageryMaxZoom},
  result:{type:'geojson',data:{type:'FeatureCollection',features:[]}}
 }
 const layers:LayerSpecification[]=[{id:'ocean',type:'background',paint:{'background-color':'#081b2d'}}]
 // Real NASA satellite fallback if bundled; previous NOAA relief remains a
 // clearly named emergency offline cartography, not a second selectable base.
 mapSources.fallback={type:'image',url:assetUrl(c.layers.satellite_fallback||c.layers.terrain),coordinates:(c.layers.satellite_fallback?c.satellite_fallback_bounds??c.terrain_bounds:c.terrain_bounds) as [[number,number],[number,number],[number,number],[number,number]]}
 layers.push({id:'fallback',type:'raster',source:'fallback'})
 layers.push({id:'satellite',type:'raster',source:'satellite',layout:{visibility:'none'},paint:{'raster-fade-duration':220}})
 if(includeOverlay&&s.overlayRaster){
  mapSources.administrative={type:'raster',tiles:[s.overlayRaster],tileSize:256,maxzoom:s.overlayMaxZoom}
  layers.push({id:'administrative',source:'administrative',type:'raster',layout:{visibility:'none'}})
 }else if(includeOverlay&&c.layers.boundary){
  mapSources.boundary={type:'geojson',data:assetUrl(c.layers.boundary)}
  layers.push({id:'borders',type:'line',source:'boundary',layout:{visibility:'none'},paint:{'line-color':'#f3f7fc','line-width':['interpolate',['linear'],['zoom'],0,.65,9,1.6],'line-opacity':.86}})
  // Optional authorized vectors must be separate GeoJSON layers. Never infer
  // country labels from admin1 fields or relabel disputed geography locally.
  if(s.vectorLayers){
   mapSources.admin1={type:'geojson',data:assetUrl(c.layers.admin1!)}
   mapSources.country_labels={type:'geojson',data:assetUrl(c.layers.country_labels!)}
   layers.push({id:'admin1',type:'line',source:'admin1',minzoom:3,layout:{visibility:'none'},paint:{'line-color':'#e4edf6','line-width':['interpolate',['linear'],['zoom'],3,.35,12,.8],'line-opacity':['interpolate',['linear'],['zoom'],3,.25,5,.68]}})
   layers.push({id:'country-labels',type:'symbol',source:'country_labels',filter:['all',['==',['get','level'],'country'],['has','code'],['has','name'],['!', ['in',['get','code'],['literal',['HKG','MAC','TWN','HK','MO','TW']]]]],layout:{visibility:'none','text-field':['get','name'],'text-font':['Noto Sans Regular','sans-serif'],'text-size':['interpolate',['linear'],['zoom'],1,12,7,16],'text-allow-overlap':false,'text-ignore-placement':false,'symbol-sort-key':['coalesce',['get','rank'],100],'text-padding':3},paint:{'text-color':'#fff','text-halo-color':'#10202b','text-halo-width':1.4}})
  }
 }
 layers.push({id:'result-line',type:'line',source:'result',paint:{'line-color':'#ffca72','line-width':2.5,'line-dasharray':[2,2]}})
 return {version:8,projection:{type:['interpolate',['linear'],['zoom'],2.35,'vertical-perspective',4.2,'mercator']},...(s.vectorLayers&&c.glyphs?{glyphs:c.glyphs}:{}),sources:mapSources,layers}
}
const overlayIds=['borders','admin1','country-labels','administrative']
function visibility(id:string,visible:boolean){if(map?.getLayer(id))map.setLayoutProperty(id,'visibility',visible?'visible':'none')}
function checkOverlayReady(){
 if(!map||!overlay.value||layerError.value){overlayReady.value=false;return}
 const ids=['boundary','admin1','country_labels','administrative'].filter(id=>map?.getSource(id))
 overlayReady.value=ids.length>0&&ids.every(id=>map?.isSourceLoaded(id))
}
function applyLayers(){
 if(!map||!space.ready)return
 visibility('satellite',networkReady.value&&!offline.value)
 for(const id of overlayIds)visibility(id,overlay.value&&!layerError.value)
 checkOverlayReady()
}
function gate(){
 if(!map)return
 const enabled=mapAllowed.value
 for(const handler of [map.dragPan,map.scrollZoom,map.boxZoom,map.doubleClickZoom,map.keyboard,map.touchZoomRotate]) enabled?handler.enable():handler.disable()
 if(enabled)map.touchZoomRotate.disableRotation()
 map.dragRotate.disable()
 map.touchPitch.disable()
}
function markerElement(which:'guess'|'actual'){const el=document.createElement('div');el.className='geo-marker '+which;el.setAttribute('aria-label',which==='guess'?'玩家位置':'真实位置');const inner=document.createElement('span');inner.className='marker-center';el.append(inner);const label=document.createElement('span');label.className='result-marker-label';label.textContent=which==='guess'?'你的定位':'真实地点';el.append(label);return el}
function markers(){
 if(!map||!space.ready)return
 marker?.remove();trueMarker?.remove();marker=undefined;trueMarker=undefined
 if(props.position)marker=new maplibregl.Marker({element:markerElement('guess'),anchor:'center',draggable:!props.locked}).setLngLat(lngLat(props.position)).addTo(map)
 if(props.actual)trueMarker=new maplibregl.Marker({element:markerElement('actual'),anchor:'center'}).setLngLat(lngLat(props.actual)).addTo(map)
 const features:any[]=[]
 if(props.position&&props.actual){const a=props.position,b=props.actual;const dx=b.longitude-a.longitude;if(Math.abs(dx)>180){const east=dx<0;const bl=b.longitude+(east?360:-360);const cross=east?180:-180;const t=(cross-a.longitude)/(bl-a.longitude),y=a.latitude+(b.latitude-a.latitude)*t;features.push({type:'Feature',properties:{},geometry:{type:'MultiLineString',coordinates:[[[a.longitude,a.latitude],[cross,y]],[[east?-180:180,y],[b.longitude,b.latitude]]]}})}else{features.push({type:'Feature',properties:{},geometry:{type:'LineString',coordinates:[[a.longitude,a.latitude],[b.longitude,b.latitude]]}})}}
 ;(map.getSource('result') as maplibregl.GeoJSONSource)?.setData({type:'FeatureCollection',features})
}
watch([overlay,offline,networkReady,layerError],applyLayers)
watch(mapAllowed,gate)
async function probe(){
 const s=sources.value
 if(!s)return
 const generation=++probeGeneration
 try{
  const url=s.imagery.replace('{z}','0').replace('{x}','0').replace('{y}','0')
  const response=await fetch(url,{signal:AbortSignal.any([controller.signal,AbortSignal.timeout(8000)])})
  if(!response.ok||!response.headers.get('content-type')?.startsWith('image/'))throw Error()
  // Decode the response: an HTML error with an image extension is not imagery.
  const bitmap=await createImageBitmap(await response.blob());bitmap.close()
  if(generation!==probeGeneration)return
  networkReady.value=true;offline.value=false;tileIssue.value=false
 }catch{if(generation===probeGeneration){offline.value=true;networkReady.value=false}}
}
watch(()=>route.path,()=>{travel();gate()})
function fitResult(){
 if(!map||!space.ready||!props.position||!props.actual)return
 // Mercator, north-up: a globe can hide a point on its far side.
 map.stop();map.setProjection({type:'mercator'});map.setMinZoom(-2)
 const bounds=resultBounds(props.position,props.actual)
 const w=map.getCanvas().clientWidth,h=map.getCanvas().clientHeight
 // Reserve the review card and right wheel; the same framing is used during
 // the initial map reveal and the subsequent combined result.
 const padding=resultPadding(w,h)
 map.fitBounds(bounds,{padding,maxZoom:7,bearing:0,pitch:0,duration:duration()})
}
watch(()=>space.score,()=>{
 if(!space.ready||!map)return
 markers()
 if(props.position&&props.actual)fitResult()
 else{
  map.stop();map.setProjection({type:['interpolate',['linear'],['zoom'],2.35,'vertical-perspective',4.2,'mercator']})
  map.setMinZoom(minimum());map.easeTo({padding:0,duration:0});travel()
 }
})
async function load(){
 error.value=''
 try{
  const c=config.value=await request<MapConfig>('/maps/config')
  if(!mapEl.value)return
  const s=resolveMapSources(c,providerOptions)
  map=new maplibregl.Map({container:mapEl.value,style:style(c),center:[98,27],zoom:minimum(),minZoom:minimum(),maxZoom:MAX_MAP_ZOOM,attributionControl:false,dragRotate:false,touchPitch:false})
  map.touchZoomRotate.disableRotation()
  void probe()
  map.on('error',e=>{
   const id='sourceId' in e?String(e.sourceId):''
   if(id==='satellite'||e.error.message.includes(s.imagery.split('/')[2]??'tiles.maps.eox.at')){tileIssue.value=true}
   else if(['administrative','boundary','admin1','country_labels'].includes(id)){layerError.value=true}
   else error.value='地图图层未能加载'
  })
  map.on('style.load',()=>{
   space.ready=true
   setCenterReader(readCenter);setResultFitter(fitResult)
   applyLayers();sample();gate();markers();if(space.score)fitResult();else travel()
  })
  map.on('move',()=>sample(true))
  map.on('sourcedata',checkOverlayReady)
  map.on('idle',checkOverlayReady)
  observer=new ResizeObserver(()=>{
   if(!map)return
   const whole=map.getZoom()<=map.getMinZoom()+.01
   map.resize();if(space.score)fitResult();else{map.setMinZoom(minimum());if(whole)map.setZoom(minimum())}
   sample()
  })
  observer.observe(mapEl.value)
 }catch{error.value='地图启动失败，请检查网络与 WebGL'}
}
onMounted(load)
onBeforeUnmount(()=>{controller.abort();observer?.disconnect();map?.remove();space.ready=false;setCenterReader(null);setResultFitter(null)})
function toggleOverlay(){
 if(!map||!config.value||!space.ready||!layerAllowed.value)return
 if(!overlay.value){
  layerError.value=false
  // Lazy-load on the first click, then switch only visibility. Keeping the
  // same MapLibre instance also keeps transforms and result markers intact.
  try {
   const spec=style(config.value,true)
   for(const [id,source] of Object.entries(spec.sources))if(!map.getSource(id))map.addSource(id,source)
   for(const layer of spec.layers)if(overlayIds.includes(layer.id)&&!map.getLayer(layer.id))map.addLayer(layer,'result-line')
  }catch{layerError.value=true}
 }
 overlay.value=!overlay.value
}
const liveEox=computed(()=>!!sources.value&&!sources.value.imageryCustom&&networkReady.value&&!offline.value)
const credit=computed(()=>{
 if(error.value)return error.value
 const s=sources.value,parts:string[]=[]
 if(!s)return '正在载入地图…'
 parts.push(networkReady.value&&!offline.value?(s.imageryCustom?s.imageryCredit:'城市群级约10m影像 · 非商业教学 · 缺图处 NASA Blue Marble'):config.value?.layers.satellite_fallback?'NASA Blue Marble · 离线低精度影像 · 10m网络图源未连接，刷新可重试':'NOAA ETOPO1 · 影像未连接（离线高程占位）')
 if(s.imageryInvalid)parts.push('影像配置不满足10m和署名要求')
 if(tileIssue.value&&networkReady.value)parts.push('部分图块不可用，缺图处显示NASA离线底图')
 if(overlay.value)parts.push(layerError.value?'行政叠加加载失败':overlayReady.value?s.overlayCredit:'行政区划正在载入 · '+s.overlayCredit)
 if(s.overlayInvalid)parts.push('行政图层授权/署名配置不完整')
 return parts.join(' · ')
})
</script>
<template>
 <div class="earth" ref="mapEl" :aria-label="space.center?'地图中心 ' + space.center.latitude.toFixed(4) + '°, ' + space.center.longitude.toFixed(4) + '°；拖动地图，滚轮缩放':'拖动地图，滚轮缩放'" :data-latitude="space.center?.latitude" :data-longitude="space.center?.longitude" :data-zoom="camera.zoom" :data-bearing="camera.bearing" :data-pitch="camera.pitch" :data-satellite-online="networkReady&&!offline" :data-overlay-ready="overlayReady" :class="{'map-locked':!mapAllowed}" :inert="!mapAllowed"></div>
 <div v-if="route.path!=='/summary'" class="layers map-layer-toggle">
  <button class="glass disc" aria-label="行政区划叠加" title="行政区划叠加" :aria-pressed="overlay" :disabled="!space.ready||!layerAllowed" @click="toggleOverlay"><Layers/></button>
 </div>
 <small class="credit map-credit" role="status"><span v-if="liveEox"><a href="https://cloudless.eox.at" target="_blank" rel="noopener noreferrer">EOxCloudless https://cloudless.eox.at</a> by <a href="https://eox.at" target="_blank" rel="noopener noreferrer">EOX IT Services GmbH</a> (Contains modified Copernicus Sentinel data 2025) · </span>{{credit}}</small>
</template>
<style scoped>
.map-layer-toggle{display:flex;flex-direction:column;align-items:center;gap:7px;z-index:5}
.map-layer-toggle button[aria-pressed=true]{color:#092234;background:#e5f5ff;border-color:#a6ccdf}
.map-layer-toggle button:disabled{opacity:.42;cursor:not-allowed}
.map-credit{padding:5px 8px;max-width:calc(100vw - 80px);white-space:normal;line-height:1.35;border-radius:7px;background:#081525b5;text-shadow:0 1px 3px #000;z-index:3;bottom:max(6px,env(safe-area-inset-bottom))}
.map-credit a{color:#eaf7ff;text-decoration:underline;pointer-events:auto}.map-locked{pointer-events:none}
</style>
