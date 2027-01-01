<script setup lang="ts">
import { ref, watch, onMounted, onBeforeUnmount } from 'vue'
import { useRoute } from 'vue-router'
import maplibregl, {type Map as GLMap, type StyleSpecification, type LngLatLike} from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { Layers, Plus, Minus, RotateCcw } from 'lucide-vue-next'
import {request,assetUrl} from '../api/client'
import type {MapConfig,Position} from '../types'
import {space} from '../space'

const route=useRoute()
const mapEl=ref<HTMLElement>(), config=ref<MapConfig|null>(null)
const mode=ref<'satellite'|'boundary'|'terrain'>('satellite')
const roads=ref(false), menu=ref(false), error=ref(''), offline=ref(false)
const networkReady=ref(false)
const controller=new AbortController()
const imagery=import.meta.env.VITE_SATELLITE_XYZ
const satelliteUrl=imagery || 'https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/BlueMarble_ShadedRelief_Bathymetry/default/GoogleMapsCompatible_Level8/{z}/{y}/{x}.jpg'
const countries=import.meta.env.VITE_COUNTRY_XYZ
const modes={satellite:'卫星',boundary:countries?'国家与边界':'国界 · 未审图',terrain:'地形'}
let map:GLMap|undefined,marker:maplibregl.Marker|undefined,trueMarker:maplibregl.Marker|undefined,observer:ResizeObserver|undefined
const props={
 get position(){return space.score?.player_position},
 get actual(){return space.score?.true_position},
 locked:true
}
const lngLat=(p:Position):LngLatLike=>[p.longitude,p.latitude]
const duration=()=>matchMedia('(prefers-reduced-motion: reduce)').matches?0:1300
const minimum=()=>Math.min(2.2,Math.log2(Math.min(innerHeight*.73,innerWidth*.86)*Math.PI/512))
function sample(){
 if(!map||!space.ready)return
 const c=map.unproject([map.getContainer().clientWidth/2,map.getContainer().clientHeight/2]).wrap()
 space.center={latitude:c.lat,longitude:c.lng}
}
function travel(){
 menu.value=false
 if(route.path==='/')mode.value='satellite'
 if(!map||!space.ready)return
 const zoom=route.path==='/'?minimum():Math.max(4.3,map.getZoom())
 map.easeTo({zoom,duration:duration()})
}
function style(c:MapConfig):StyleSpecification{

 return {version:8,projection:{type:['interpolate',['linear'],['zoom'],2.35,'vertical-perspective',4.2,'mercator']},sources:{
  ...(countries?{countries:{type:'raster' as const,tiles:[countries],tileSize:256}}:{}),
  boundary:{type:'geojson',data:assetUrl(c.layers.boundary)},
  relief:{type:'image',url:assetUrl(c.layers.terrain),coordinates:c.terrain_bounds as [number,number][] as [[number,number],[number,number],[number,number],[number,number]]},
  satellite:{type:'raster',tiles:[satelliteUrl],tileSize:256,maxzoom:import.meta.env.VITE_SATELLITE_XYZ?18:8},
  result:{type:'geojson',data:{type:'FeatureCollection',features:[]}}
 },layers:[
  {id:'ocean',type:'background',paint:{'background-color':'#0e2a42'}},
  {id:'relief',type:'raster',source:'relief'},
  {id:'satellite',type:'raster',source:'satellite',layout:{visibility:'none'},paint:{'raster-fade-duration':250}},
  ...(countries?[{id:'countries',source:'countries',type:'raster' as const,layout:{visibility:'none' as const}}]:[]),
  {id:'land',type:'fill',source:'boundary',layout:{visibility:'none'},paint:{'fill-color':'#365562'}},
  {id:'borders',type:'line',source:'boundary',layout:{visibility:'none'},paint:{'line-color':'#cbdae4','line-width':.9}},
  {id:'result-line',type:'line',source:'result',paint:{'line-color':'#ffca72','line-width':2.5,'line-dasharray':[2,2]}}
 ]}
}
function applyMode(){
 if(!map||!space.ready)return
 if(roads.value)ensureRoads()
 for(const id of ['relief','satellite','land','borders','countries','road-primary','road-trunk','road-motorway']){
  const visible=id.startsWith('road-')?roads.value:id==='relief'?mode.value!=='boundary':id==='satellite'?mode.value==='satellite'&&networkReady.value&&!offline.value:mode.value==='boundary'&&(countries?id==='countries':id!=='countries')
  if(map.getLayer(id))map.setLayoutProperty(id,'visibility',visible?'visible':'none')
 }
}
function ensureRoads(){
 if(!map||!config.value||map.getSource('roads'))return
 map.addSource('roads',{type:'geojson',data:assetUrl(config.value.layers.roads)})
 const specs=[{cls:'primary',minzoom:6,color:'#a29b81',max:1.2},{cls:'trunk',minzoom:4,color:'#cfb176',max:1.8},{cls:'motorway',minzoom:2,color:'#dfa76d',max:2.4}]
 for(const s of specs)map.addLayer({id:'road-'+s.cls,type:'line',source:'roads',minzoom:s.minzoom,filter:['==',['get','class'],s.cls],layout:{visibility:'none'},paint:{'line-color':s.color,'line-width':['interpolate',['linear'],['zoom'],s.minzoom,.55,10,s.max],'line-opacity':.9}},'result-line')
}
function markerElement(which:'guess'|'actual'){let el=document.createElement('div');el.className='geo-marker '+which;el.setAttribute('aria-label',which==='guess'?'玩家位置':'真实位置');const inner=document.createElement('span');inner.className='marker-center';el.append(inner);return el}
function markers(){
 if(!map||!space.ready)return
 marker?.remove();trueMarker?.remove();marker=undefined;trueMarker=undefined
 if(props.position){marker=new maplibregl.Marker({element:markerElement('guess'),anchor:'center',draggable:!props.locked}).setLngLat(lngLat(props.position)).addTo(map)}
 if(props.actual){trueMarker=new maplibregl.Marker({element:markerElement('actual'),anchor:'center'}).setLngLat(lngLat(props.actual)).addTo(map)}
 const features:any[]=[]
 if(props.position&&props.actual){let a=props.position,b=props.actual;let dx=b.longitude-a.longitude;if(Math.abs(dx)>180){const east=dx<0;let bl=b.longitude+(east?360:-360);let cross=east?180:-180;let t=(cross-a.longitude)/(bl-a.longitude),y=a.latitude+(b.latitude-a.latitude)*t;features.push({type:'Feature',properties:{},geometry:{type:'MultiLineString',coordinates:[[[a.longitude,a.latitude],[cross,y]],[[east?-180:180,y],[b.longitude,b.latitude]]]}})}else{features.push({type:'Feature',properties:{},geometry:{type:'LineString',coordinates:[[a.longitude,a.latitude],[b.longitude,b.latitude]]}})}}
 ;(map.getSource('result') as maplibregl.GeoJSONSource)?.setData({type:'FeatureCollection',features})
}

watch([mode,roads,offline,networkReady],applyMode)
async function probe(){
 try{
  const url=satelliteUrl.replace('{z}','0').replace('{x}','0').replace('{y}','0')
  const response=await fetch(url,{signal:controller.signal})
  if(!response.ok||!response.headers.get('content-type')?.startsWith('image/'))throw Error()
  networkReady.value=true
  offline.value=false
 }catch{offline.value=true}
}
watch(()=>route.path,travel)
watch(()=>space.score,()=>{
 if(!space.ready||!map)return
 markers()
 if(props.position&&props.actual){
  const a=props.position,b=props.actual
  map.fitBounds([[a.longitude,a.latitude],[a.longitude+((b.longitude-a.longitude+540)%360-180),b.latitude]],{padding:64,maxZoom:7,duration:duration()})
 }
})
async function load(){
 error.value=''
 try{
  const c=config.value=await request<MapConfig>('/maps/config')
  if(!mapEl.value)return
  map=new maplibregl.Map({container:mapEl.value,style:style(c),center:[98,27],zoom:minimum(),minZoom:minimum(),maxZoom:17,attributionControl:false,dragRotate:false,touchPitch:false})
  map.touchZoomRotate.disableRotation()
  void probe()
  map.on('error',e=>{
   if(('sourceId' in e && e.sourceId==='satellite')||e.error.message.includes('gibs.earthdata'))offline.value=true
   else error.value='地图图层未能加载'
  })
  map.on('style.load',()=>{
   space.ready=true
   applyMode()
   sample()
   markers()
   travel()
  })
  map.on('move',sample)
  observer=new ResizeObserver(()=>{
   if(!map)return
   const whole=map.getZoom()<=map.getMinZoom()+.01
   map.resize()
   map.setMinZoom(minimum())
   if(whole)map.setZoom(minimum())
   sample()
  })
  observer.observe(mapEl.value)
 }catch{error.value='地图启动失败，请检查网络与 WebGL'}
}
onMounted(load)
onBeforeUnmount(()=>{controller.abort();observer?.disconnect();map?.remove();space.ready=false})
</script>
<template>
 <div class="earth" ref="mapEl" aria-label="拖动地图，滚轮缩放"></div>
 <div v-if="route.path!=='/'&&route.path!=='/summary'" class="layers" @keydown.esc="menu=false">
  <button class="glass disc" aria-label="地图图层" :aria-expanded="menu" @click="menu=!menu"><Layers/></button>
  <div v-if="menu" class="glass pop">
   <button v-for="(name,key) in modes" :key="key" :aria-pressed="mode===key" @click="mode=key;if(key==='satellite'&&offline)probe()">{{name}}</button>
   <label><input type="checkbox" v-model="roads"/> 叠加示例道路</label>
   <small v-if="mode==='boundary'&&!countries">{{config?.notice}}</small>
   <div v-if="mode==='terrain'" class="legend"><span v-for="c in config?.color_mapping" :key="c.elevation_m"><i :style="{background:c.color}"/>{{c.elevation_m}} m</span></div>
   <div class="row"><button aria-label="放大地图" @click="map?.zoomIn()"><Plus/></button><button aria-label="缩小地图" @click="map?.zoomOut()"><Minus/></button><button aria-label="返回地球" @click="map?.easeTo({zoom:minimum(),duration:duration()})"><RotateCcw/></button></div>
  </div>
 </div>
 <small class="credit" role="status">{{error || (mode==='boundary'?(countries?'国家与边界 · 配置图源':'Natural Earth · 未审图示例'):mode==='terrain'?'NOAA ETOPO1':offline?'影像不可用 · NOAA 地形':!networkReady?'载入影像 · NOAA 地形':imagery?'卫星 · 配置图源':'NASA GIBS · Blue Marble')}}</small>
</template>
