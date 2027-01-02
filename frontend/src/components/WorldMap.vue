<script setup lang="ts">
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { useRoute } from 'vue-router'
import maplibregl, {type Map as GLMap, type StyleSpecification, type LayerSpecification, type SourceSpecification, type LngLatLike,type ExpressionSpecification} from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { Layers } from 'lucide-vue-next'
import {request,assetUrl} from '../api/client'
import type {MapConfig,Position} from '../types'
import {space,setCenterReader,setResultFitter} from '../space'
import {resultBounds,resultPadding} from '../composables/resultMap'
import {resolveMapSources,MAX_MAP_ZOOM,mapCacheOptions,officialOverlayVisibility,modeMaxZoom} from '../composables/mapSources'
import {countryMapCodes} from '../composables/capitalPractice'
import {MAP_MODES,mapVisibility,gameMapRoute,nextMapMode,type MapMode} from '../composables/mapModes'

const route=useRoute()
const mapEl=ref<HTMLElement>(), config=ref<MapConfig|null>(null)
const camera=ref({zoom:0,bearing:0,pitch:0})
const mode=ref<MapMode>('satellite'),error=ref(''),offline=ref(false)
const overlay=computed(()=>mode.value==='administrative')
const climateReady=ref(false),overviewReady=ref(false),climateError=ref(false)
const climateAvailable=computed(()=>!!config.value?.layers.climate&&!!config.value?.layers.climate_overview&&config.value?.climate_classes?.length===30)
const climateDetailed=computed(()=>mode.value==='climate'&&camera.value.zoom>=3&&climateReady.value&&!climateError.value)
const climateDisplayed=computed(()=>mode.value==='climate'&&(climateDetailed.value||overviewReady.value)&&!climateError.value)
const modeLabel=computed(()=>MAP_MODES.find(x=>x.id===mode.value)?.label??'卫星图原图')
const modeNumber=computed(()=>String(MAP_MODES.findIndex(x=>x.id===mode.value)+1).padStart(2,'0'))
const climateAtCenter=ref(''),legendFocus=ref(''),centerSampled=ref(false)
const groupNames={A:'热带',B:'干旱',C:'温带 / 亚热带',D:'寒冷 / 大陆性',E:'极地'}
const climateGroups=computed(()=>Object.entries(groupNames).map(([id,label])=>({id,label,classes:(config.value?.climate_classes??[]).filter(c=>c.code.startsWith(id))})))
const climateSelection=computed(()=>config.value?.climate_classes?.find(c=>c.code===(legendFocus.value||climateAtCenter.value)))
// Solid ocean backdrop for the vector climate map; not a climate dataset.
const OCEAN_TILE='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAQAAAAEACAIAAADTED8xAAACAElEQVR42u3TMREAMAgAsdIJD2jAvz1mNJBI+LuPrH5w1ZcAA4ABwABgADAAGAAMAAYAA4ABwABgADAAGAAMAAYAA4ABwABgADAAGAAMAAYAA4ABwABgADAAGAAMAAYAA4ABwABgADAAGAAMAAYAA4ABwABgADAAGAAMAAYAA4ABwAAYAAwABgADgAHAAGAAMAAYAAwABgADgAHAAGAAMAAYAAwABgADgAHAAGAAMAAYAAwABgADgAHAAGAAMAAYAAwABgADgAHAAGAAMAAYAAwABgADgAHAAGAAMAAYAAwABgADYAAwABgADAAGAAOAAcAAYAAwABgADAAGAAOAAcAAYAAwABgADAAGAAOAAcAAYAAwABgADAAGAAOAAcAAYAAwABgADAAGAAOAAcAAYAAwABgADAAGAAOAAcAAYAAwABgAA4ABwABgADAAGAAMAAYAA4ABwABgADAAGAAMAAYAA4ABwABgADAAGAAMAAYAA4ABwABgADAAGAAMAAYAA4ABwABgADAAGAAMAAYAA4ABwABgADAAGAAMAAYAA4ABwABgAAwABgADgAHAAGAAMAAYAAwABgADgAHAAGAAMAAYAAwABgADgAHAAGAAMAAYAAwABgADgAHAAGAAMAAYAAwABgADgAHAAGAAMAAYAAwABgADgAHAAGAAMAAYALYBi4cCUNQoI/QAAAAASUVORK5CYII='

const networkReady=ref(false), layerError=ref(false), labelError=ref(false), labelsReady=ref(false), tileIssue=ref(false), overlayReady=ref(false)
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
const administrativeAvailable=computed(()=>!!sources.value?.overlayAvailable)
const officialVisible=computed(()=>officialOverlayVisibility(camera.value.zoom))
const adminZoomLimited=computed(()=>!!sources.value?.officialRaster&&!officialVisible.value.boundary)
const labelZoomLimited=computed(()=>!!sources.value?.officialRaster&&!officialVisible.value.labels)
const mapAllowed=computed(()=>route.path!=='/tutorial'||space.tutorialAllowMap)
const layerAllowed=computed(()=>route.path!=='/tutorial'||space.tutorialAllowLayer)
let map:GLMap|undefined,marker:maplibregl.Marker|undefined,trueMarker:maplibregl.Marker|undefined,observer:ResizeObserver|undefined
let probeGeneration=0
const locating=computed(()=>route.path==='/locate')
const mapResult=computed(()=>locating.value?space.locationResult:space.score)
let locateCamera:{center:LngLatLike;zoom:number;bearing:number;pitch:number}|null=null
const props={
 get position(){return mapResult.value?.player_position},
 get actual(){return locating.value&&space.locationResult?.inside?space.locationResult.capital_position:mapResult.value?.true_position},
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
 if(!gameMapRoute(route.path)&&!(locating.value&&space.locationResult)){mode.value='satellite';legendFocus.value='';climateAtCenter.value=''}
 if(!map||!space.ready||locating.value||space.score&&route.path!=='/')return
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
  layers.push({id:'administrative',source:'administrative',type:'raster',...(s.officialRaster?{maxzoom:s.overlayMaxZoom}:{}),layout:{visibility:'none'},paint:{'raster-fade-duration':0}})
  if(s.overlayLabelsRaster){
   mapSources['official-labels']={type:'raster',tiles:[s.overlayLabelsRaster],tileSize:256,maxzoom:s.overlayLabelMaxZoom}
   layers.push({id:'official-labels',source:'official-labels',type:'raster',maxzoom:s.overlayLabelViewMaxZoom,layout:{visibility:'none'},paint:{'raster-fade-duration':0}})
  }
 }else if(includeOverlay&&s.overlayAvailable&&c.layers.boundary){
  mapSources.boundary={type:'geojson',data:assetUrl(c.layers.boundary)}
  layers.push({id:'borders',type:'line',source:'boundary',layout:{visibility:'none'},paint:{'line-color':'#f3f7fc','line-width':['interpolate',['linear'],['zoom'],0,.65,9,1.6],'line-opacity':.86}})
  // Optional authorized vectors must be separate GeoJSON layers. Never infer
  // country labels from admin1 fields or relabel disputed geography locally.
  if(s.vectorLayers){
   if(c.layers.admin1)mapSources.admin1={type:'geojson',data:assetUrl(c.layers.admin1)}
   mapSources.country_labels={type:'geojson',data:assetUrl(c.layers.country_labels!)}
   if(c.layers.admin1)layers.push({id:'admin1',type:'line',source:'admin1',minzoom:3,layout:{visibility:'none'},paint:{'line-color':'#e4edf6','line-width':['interpolate',['linear'],['zoom'],3,.35,12,.8],'line-opacity':['interpolate',['linear'],['zoom'],3,.25,5,.68]}})
   layers.push({id:'country-labels',type:'symbol',source:'country_labels',filter:['all',['==',['get','level'],'country'],['has','code'],['has','name'],['!', ['in',['get','code'],['literal',['HKG','MAC','TWN','HK','MO','TW']]]]],layout:{visibility:'none','text-field':['get','name'],'text-font':['Noto Sans Regular','sans-serif'],'text-size':['interpolate',['linear'],['zoom'],1,12,7,16],'text-allow-overlap':false,'text-ignore-placement':false,'symbol-sort-key':['coalesce',['get','rank'],100],'text-padding':3},paint:{'text-color':'#fff','text-halo-color':'#10202b','text-halo-width':1.4}})
   if(c.layers.maritime&&(c.map_profile==='official'||['cnmaps_local_preview','operator_vectors_configured'].includes(c.status))){
    mapSources.maritime={type:'geojson',data:assetUrl(c.layers.maritime)}
    if(c.layers.island_labels)mapSources.island_labels={type:'geojson',data:assetUrl(c.layers.island_labels)}
    layers.push({id:'maritime',source:'maritime',type:'line',...(['cnmaps_local_preview','operator_vectors_configured'].includes(c.status)?{filter:['!=',['get','kind'],'published_baseline'] as any}:{}),layout:{visibility:'none'},paint:{'line-color':'#f3f7fc','line-width':1.6,'line-dasharray':[4,3]}})
    if(['cnmaps_local_preview','operator_vectors_configured'].includes(c.status))layers.push({id:'published-maritime-baseline',source:'maritime',type:'line',minzoom:5,filter:['==',['get','kind'],'published_baseline'],layout:{visibility:'none'},paint:{'line-color':'#a6e5ff','line-width':1.8,'line-dasharray':[2,2]}})
    if(c.layers.island_labels)layers.push({id:'island-labels',source:'island_labels',type:'symbol',layout:{visibility:'none','text-field':['get','name'],'text-font':['Noto Sans Regular','sans-serif'],'text-size':12,'text-allow-overlap':false},paint:{'text-color':'#fff','text-halo-color':'#10202b','text-halo-width':1.4}})
   }
  }
 }
 layers.push({id:'locate-country-fill',type:'fill',source:'result',filter:['==',['get','kind'],'territory'],paint:{'fill-color':['match',['get','verdict'],'inside','#56bd80','#e8a452'],'fill-opacity':.10}})
 layers.push({id:'locate-country-outline',type:'line',source:'result',filter:['==',['get','kind'],'territory'],paint:{'line-color':['match',['get','verdict'],'inside','#72e9a3','#ffd08c'],'line-width':2,'line-opacity':.92}})
 layers.push({id:'result-line',type:'line',source:'result',filter:['!=',['get','kind'],'territory'],paint:{'line-color':'#ffca72','line-width':2.5,'line-dasharray':[2,2]}})
 return {version:8,projection:{type:['interpolate',['linear'],['zoom'],2.35,'vertical-perspective',4.2,'mercator']},...(s.vectorLayers&&c.glyphs?{glyphs:c.glyphs}:{}),sources:mapSources,layers}
}
const overlayIds=['borders','admin1','country-labels','administrative','official-labels','maritime','published-maritime-baseline','island-labels']
function visibility(id:string,visible:boolean){if(map?.getLayer(id))map.setLayoutProperty(id,'visibility',visible?'visible':'none')}
function checkOverlayReady(){
 if(!map||!overlay.value||layerError.value||adminZoomLimited.value){overlayReady.value=false;labelsReady.value=false;return}
 const ids=['boundary','admin1','country_labels','administrative','maritime','island_labels'].filter(id=>map?.getSource(id))
 overlayReady.value=ids.length>0&&ids.every(id=>map?.isSourceLoaded(id))
 labelsReady.value=!!map.getSource('official-labels')&&!labelError.value&&!labelZoomLimited.value&&map.isSourceLoaded('official-labels')
}
function applyZoomLimit(next:MapMode=mode.value){
 if(!map)return
 const limit=modeMaxZoom(next,!!sources.value?.officialRaster)
 if(map.getMaxZoom()===limit)return
 if(map.getZoom()>limit)map.stop()
 map.setMaxZoom(limit)
}
function applyLayers(){
 if(!map||!space.ready)return
 const v=mapVisibility(mode.value,networkReady.value&&!offline.value,climateDisplayed.value,layerError.value)
 visibility('fallback',v.fallback);visibility('satellite',v.satellite)
 for(const id of overlayIds)visibility(id,v.admin&&!adminZoomLimited.value&&(id!=='official-labels'||!labelZoomLimited.value))
 // The climate layer is vector geometry, not raster pixels; ocean tint
 // belongs to this independent base map, and the result line stays above it.
 visibility('climate-overview',mode.value==='climate'&&!climateDetailed.value&&!climateError.value)
 visibility('climate-ocean',climateDetailed.value);visibility('climate',mode.value==='climate'&&camera.value.zoom>=3&&!climateError.value)
 checkOverlayReady()
}
function gate(){
 if(!map)return
 const enabled=mapAllowed.value
 for(const handler of [map.dragPan,map.scrollZoom,map.boxZoom,map.doubleClickZoom,map.keyboard,map.touchZoomRotate]) enabled?handler.enable():handler.disable()
 if(enabled){map.cooperativeGestures.disable();map.touchZoomRotate.disableRotation()}
 map.dragRotate.disable()
 map.touchPitch.disable()
}
function setCountryLabelFilter(){
 if(!map?.getLayer('country-labels'))return
 const base:any=['all',['==',['get','level'],'country'],['has','code'],['has','name'],['!', ['in',['get','code'],['literal',['HKG','MAC','TWN','HK','MO','TW']]]]]
 if(locating.value)base.push(['in',['get','code'],['literal',countryMapCodes]])
 map.setFilter('country-labels',base)
}
function markerElement(which:'guess'|'actual'){const el=document.createElement('div');el.className='geo-marker '+which;el.setAttribute('aria-label',which==='guess'?'玩家位置':'真实位置');const inner=document.createElement('span');inner.className='marker-center';el.append(inner);const label=document.createElement('span');label.className='result-marker-label';label.textContent=which==='guess'?'你的定位':locating.value?(space.locationResult?.inside?'首都参考':'最近国界'):'真实地点';el.append(label);return el}
function markers(){
 if(!map||!space.ready)return
 marker?.remove();trueMarker?.remove();marker=undefined;trueMarker=undefined
 if(props.position)marker=new maplibregl.Marker({element:markerElement('guess'),anchor:'center',draggable:!props.locked}).setLngLat(lngLat(props.position)).addTo(map)
 if(props.actual)trueMarker=new maplibregl.Marker({element:markerElement('actual'),anchor:'center'}).setLngLat(lngLat(props.actual)).addTo(map)
 const features:any[]=[]
 const lr=locating.value?space.locationResult:null
 if(lr&&space.practiceMode!=='unavailable')features.push({type:'Feature',properties:{kind:'territory',verdict:lr.inside?'inside':'outside'},geometry:lr.boundary})
 if(props.position&&props.actual&&!lr?.inside){const a=props.position,b=props.actual;const dx=b.longitude-a.longitude;if(Math.abs(dx)>180){const east=dx<0;const bl=b.longitude+(east?360:-360);const cross=east?180:-180;const t=(cross-a.longitude)/(bl-a.longitude),y=a.latitude+(b.latitude-a.latitude)*t;features.push({type:'Feature',properties:{},geometry:{type:'MultiLineString',coordinates:[[[a.longitude,a.latitude],[cross,y]],[[east?-180:180,y],[b.longitude,b.latitude]]]}})}else{features.push({type:'Feature',properties:{},geometry:{type:'LineString',coordinates:[[a.longitude,a.latitude],[b.longitude,b.latitude]]}})}}
 ;(map.getSource('result') as maplibregl.GeoJSONSource)?.setData({type:'FeatureCollection',features})
}
watch(mode,()=>applyZoomLimit(),{flush:"sync"})
watch([mode,offline,networkReady,layerError,labelError,climateReady,overviewReady,climateError,adminZoomLimited,labelZoomLimited],applyLayers)
watch(()=>camera.value.zoom>=3,()=>{applyLayers();sampleClimate()})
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
watch(()=>route.path,()=>{travel();gate();setCountryLabelFilter();if(!locating.value)locateCamera=null})
function fitResult(){
 if(!map||!space.ready||!props.position||!props.actual)return
 // Mercator, north-up: a globe can hide a point on its far side.
 map.stop();map.setProjection({type:'mercator'});map.setMinZoom(-2)
 const bounds=resultBounds(props.position,props.actual)
 const w=map.getCanvas().clientWidth,h=map.getCanvas().clientHeight
 // Reserve the review card and right wheel; the same framing is used during
 // the initial map reveal and the subsequent combined result.
 const padding=locating.value?{top:Math.min(250,Math.round(h*.32)),left:32,right:w<600?32:Math.min(250,Math.round(w*.21)),bottom:w<600?Math.round(h*.25):65}:resultPadding(w,h)
 map.fitBounds(bounds,{padding,maxZoom:7,bearing:0,pitch:0,duration:duration()})
}
watch(mapResult,()=>{
 if(!space.ready||!map)return
 if(locating.value&&space.locationResult){
  // A projection change resets MapLibre's worker tile state. Wait for the
  // camera/projection to settle before adding sources, then draw the result.
  const expected=space.locationResult
  locateCamera={center:map.getCenter(),zoom:map.getZoom(),bearing:map.getBearing(),pitch:map.getPitch()}
  fitResult()
  map.once('idle',()=>{
   if(!map||!locating.value||space.locationResult!==expected)return
   selectMode('administrative')
   map.once('idle',()=>{if(map&&locating.value&&space.locationResult===expected)markers()})
  })
  return
 }
 markers()
 if(props.position&&props.actual)fitResult()
 else{
  map.stop();map.setProjection({type:['interpolate',['linear'],['zoom'],2.35,'vertical-perspective',4.2,'mercator']})
  map.setMinZoom(minimum());map.easeTo({padding:0,duration:0});
  if(locating.value){mode.value='satellite';if(locateCamera){map.jumpTo({...locateCamera,padding:{top:0,bottom:0,left:0,right:0}});locateCamera=null}applyLayers()}else travel()
 }
})
async function load(){
 error.value=''
 try{
  const c=config.value=await request<MapConfig>('/maps/config')
  if(!mapEl.value)return
  const s=resolveMapSources(c,providerOptions)
  space.administrativeAvailable=s.overlayAvailable;space.practiceMode=c.practice_boundary_mode??'unavailable'
  map=new maplibregl.Map({...mapCacheOptions(innerWidth,innerHeight),container:mapEl.value,style:style(c),center:[98,27],zoom:minimum(),minZoom:minimum(),maxZoom:MAX_MAP_ZOOM,attributionControl:false,cooperativeGestures:false,dragRotate:false,touchPitch:false})
  map.touchZoomRotate.disableRotation()
  void probe()
  map.on('error',e=>{
   const id='sourceId' in e?String(e.sourceId):''
   if(id==='satellite'||e.error.message.includes(s.imagery.split('/')[2]??'tiles.maps.eox.at')){tileIssue.value=true}
   else if(id==='climate'||id==='climate-ocean'||id==='climate-overview'||e.error.message.includes('climate_kg_')){climateError.value=true;climateReady.value=false;overviewReady.value=false}
   else if(id==='official-labels'){labelError.value=true;labelsReady.value=false}
   else if(['administrative','boundary','admin1','country_labels','maritime','island_labels'].includes(id)){layerError.value=true}
   else error.value='地图图层未能加载'
  })
  map.on('style.load',()=>{
   space.ready=true
   setCenterReader(readCenter);setResultFitter(fitResult)
   applyLayers();sample();gate();markers();if(mapResult.value)fitResult();else travel()
  })
  map.on('move',()=>sample(true))
  map.on('movestart',()=>{centerSampled.value=false})
  map.on('moveend',()=>{legendFocus.value='';sampleClimate()})
  map.on('sourcedata',()=>{checkOverlayReady();checkClimateReady()})
  map.on('idle',()=>{checkOverlayReady();checkClimateReady();sampleClimate()})
  observer=new ResizeObserver(()=>{
   if(!map)return
   const whole=map.getZoom()<=map.getMinZoom()+.01
   map.resize();if(mapResult.value)fitResult();else{map.setMinZoom(minimum());if(whole)map.setZoom(minimum())}
   sample()
  })
  observer.observe(mapEl.value)
 }catch{error.value='地图启动失败，请检查网络与 WebGL'}
}
onMounted(load)
onBeforeUnmount(()=>{controller.abort();observer?.disconnect();map?.remove();space.ready=false;setCenterReader(null);setResultFitter(null)})
function checkClimateReady(){
 if(!map||climateError.value)return
 if(map.getSource('climate')&&map.isSourceLoaded('climate'))climateReady.value=true
 if(map.getSource('climate-overview')&&map.isSourceLoaded('climate-overview'))overviewReady.value=true
}
function sampleClimate(){
 if(!map||!climateDetailed.value||!map.getLayer('climate')){climateAtCenter.value='';centerSampled.value=false;return}
 if(!map.areTilesLoaded())return
 const c=map.getCanvas();const hits=map.queryRenderedFeatures([c.clientWidth/2,c.clientHeight/2],{layers:['climate']})
 climateAtCenter.value=String(hits[0]?.properties?.code??'');centerSampled.value=true
}
function cycleMode(){selectMode(nextMapMode(mode.value,climateAvailable.value,administrativeAvailable.value))}

function selectMode(next:MapMode){
 if(!map||!config.value||!space.ready||!layerAllowed.value||(!gameMapRoute(route.path)&&!(locating.value&&space.locationResult&&next==='administrative')))return
 legendFocus.value='';climateAtCenter.value='';centerSampled.value=false
 if(next==='administrative'){
  if(!administrativeAvailable.value)return
  applyZoomLimit(next)
  const retryLabels=labelError.value
  layerError.value=false;labelError.value=false
  try {
   // Retry failed text tiles only on an explicit return to this mode; keep
   // successfully loaded official labels visible even on a partial failure.
   if(retryLabels){
    if(map.getLayer('official-labels'))map.removeLayer('official-labels')
    if(map.getSource('official-labels'))map.removeSource('official-labels')
   }
   const spec=style(config.value,true)
   for(const [id,source] of Object.entries(spec.sources))if(!map.getSource(id))map.addSource(id,source)
   for(const layer of spec.layers)if(overlayIds.includes(layer.id)&&!map.getLayer(layer.id))map.addLayer(layer,'result-line')
  }catch{layerError.value=true}
 }else if(next==='climate'){
  if(!climateAvailable.value)return
  applyZoomLimit(next)
  try{
   if(climateError.value){for(const id of ['climate','climate-ocean','climate-overview']){if(map.getLayer(id))map.removeLayer(id);if(map.getSource(id))map.removeSource(id)}climateReady.value=false;overviewReady.value=false;climateError.value=false}
   if(!map.getSource('climate-overview'))map.addSource('climate-overview',{type:'raster',tiles:[assetUrl(config.value.layers.climate_overview!)],tileSize:512,minzoom:0,maxzoom:0})
   if(!map.getLayer('climate-overview'))map.addLayer({id:'climate-overview',type:'raster',source:'climate-overview',layout:{visibility:'visible'},paint:{'raster-fade-duration':0}},'result-line')
   if(!map.getSource('climate-ocean'))map.addSource('climate-ocean',{type:'raster',tiles:[OCEAN_TILE],tileSize:256,minzoom:0,maxzoom:0})
   if(!map.getLayer('climate-ocean'))map.addLayer({id:'climate-ocean',type:'raster',source:'climate-ocean',layout:{visibility:'none'}},'result-line')
   if(!map.getSource('climate'))map.addSource('climate',{type:'geojson',data:assetUrl(config.value.layers.climate!),tolerance:0.25,maxzoom:9})
   if(!map.getLayer('climate')){
    const color=['match',['get','code'],...(config.value.climate_classes??[]).flatMap(c=>[c.code,c.color]),'#081b2d'] as unknown as ExpressionSpecification
    map.addLayer({id:'climate',type:'fill',source:'climate',layout:{visibility:'visible'},paint:{'fill-color':color,'fill-antialias':true}},'result-line')
   }
   checkClimateReady()
  }catch{climateError.value=true;climateReady.value=false;overviewReady.value=false}
 }
 mode.value=next
 setCountryLabelFilter();applyLayers()
}
const liveEox=computed(()=>!climateDisplayed.value&&!!sources.value&&!sources.value.imageryCustom&&networkReady.value&&!offline.value)
const cnmapsMode=computed(()=>['operator_vectors_configured','cnmaps_local_preview'].includes(config.value?.status??''))
const officialMode=computed(()=>['official_configured','official_cached_configured','official_vectors_configured'].includes(config.value?.status??''))
// The explanatory source and license text lives in the README. Keep only
// map attribution and short operational messages next to the active map.
const compactBoundaryCredit=computed(()=>{
 if(cnmapsMode.value)return 'cnmaps-data · 高德 / 世界银行（社区矢量）'
 if(officialMode.value)return sources.value?.overlayCredit??'天地图'
 return administrativeAvailable.value?sources.value?.overlayCredit??'Natural Earth':'国界暂不可用'
})
const credit=computed(()=>{
 if(error.value)return error.value
 if(climateDisplayed.value)return 'Köppen–Geiger · Beck et al. (2023) · CC BY 4.0'
 const s=sources.value,parts:string[]=[]
 if(!s)return '正在载入地图…'
 if(networkReady.value&&!offline.value){if(s.imageryCustom)parts.push(s.imageryCredit);if(tileIssue.value)parts.push('缺图：NASA Blue Marble')}
 else parts.push(config.value?.layers.satellite_fallback?'NASA Blue Marble（离线）':'NOAA ETOPO1（离线）')
 if(overlay.value){
  if(adminZoomLimited.value)parts.push('缩小地图查看国界')
  else if(layerError.value)parts.push('国界加载失败')
  else {
   parts.push(compactBoundaryCredit.value)
   if(!overlayReady.value)parts.push('加载中')
   if(s.overlayLabelsRaster&&labelError.value)parts.push('地名暂不可用')
  }
 }
 if(mode.value==='climate')parts.push(climateError.value?'气候图加载失败，显示卫星图':'气候图加载中')
 return parts.join(' · ')
})
</script>
<template>
 <div class="earth" ref="mapEl" :aria-label="space.center?'地图中心 ' + space.center.latitude.toFixed(4) + '°, ' + space.center.longitude.toFixed(4) + '°；拖动地图，滚轮缩放':'拖动地图，滚轮缩放'" :data-latitude="space.center?.latitude" :data-longitude="space.center?.longitude" :data-zoom="camera.zoom" :data-bearing="camera.bearing" :data-pitch="camera.pitch" :data-satellite-online="networkReady&&!offline" :data-overlay-ready="overlayReady" :data-map-mode="mode" :data-locate-verdict="locating&&space.locationResult?(space.locationResult.inside?'inside':'outside'):undefined" :data-climate-ready="climateDisplayed" :data-climate-detail="climateDetailed" :class="{'map-locked':!mapAllowed}" :inert="!mapAllowed"></div>
 <div v-if="gameMapRoute(route.path)" class="layers map-layer-toggle">
  <button class="glass disc map-mode-cycle" aria-label="切换地图图层" :title="modeLabel+' · 点击切换下一种地图'" :aria-description="'当前 '+modeLabel+'，点击切换下一种地图'" :disabled="!space.ready||!layerAllowed" @click="cycleMode"><Layers/><span class="mode-index">{{modeNumber}}</span></button>
 </div>
 <footer v-if="route.path==='/'" class="home-source-footer" aria-label="地图数据来源">
  <div class="home-source-line">
   <div class="home-source-active">
    <span>卫星：<template v-if="sources?.imageryCustom">{{sources.imageryCredit}}</template><template v-else><a href="https://cloudless.eox.at" target="_blank" rel="noopener noreferrer">EOxCloudless https://cloudless.eox.at</a> by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2025)</template><span v-if="config&&(!networkReady||offline||tileIssue)"> / {{config?.layers.satellite_fallback?'NASA Blue Marble':'NOAA ETOPO1'}}（回退）</span></span>
    <span>国界：<a v-if="cnmapsMode" href="https://github.com/cnmetlab/cnmaps-data" target="_blank" rel="noopener noreferrer">cnmaps-data</a><template v-if="cnmapsMode">（高德 / 世界银行社区矢量）</template><template v-else>{{compactBoundaryCredit}}</template></span>
    <span>气候：<a href="https://doi.org/10.1038/s41597-023-02549-6" target="_blank" rel="noopener noreferrer">Köppen–Geiger · Beck et al. (2023)</a></span>
   </div>
   <nav class="home-source-links" aria-label="项目与来源"><a href="https://github.com/ForMallory/Geolens#数据来源与许可" target="_blank" rel="noopener noreferrer">GitHub ↗</a></nav>
  </div>
 </footer>
 <small v-else class="credit map-credit" role="status">
  <div v-if="climateDisplayed" class="climate-legend" aria-label="气候30类图例">
   <div class="climate-current"><b>{{legendFocus?'图例':'地图中心'}}</b><span v-if="climateSelection"><i :style="{background:climateSelection.color}"/>{{climateSelection.code}} · {{climateSelection.label}}</span><span v-else>{{climateDetailed?(centerSampled?'海洋 / 无分类数据':'正在读取当前区域…'):(camera.zoom>=3?'正在加载矢量细分类…':'全球概览 · 放大查看中心细分类')}}</span></div>
   <div class="climate-groups" aria-label="全部气候分类" role="group"><div v-for="group in climateGroups" :key="group.id" class="climate-group"><b>{{group.id}} {{group.label}}</b><span class="climate-swatches"><button v-for="entry in group.classes" :key="entry.code" :aria-label="entry.code+' '+entry.label" :title="entry.code+' · '+entry.label" :aria-pressed="legendFocus===entry.code" @mouseenter="legendFocus=entry.code" @mouseleave="legendFocus=''" @focus="legendFocus=entry.code" @blur="legendFocus=''" @click.stop="legendFocus=entry.code"><i :style="{background:entry.color}"/>{{entry.code}}</button></span></div></div>
  </div>
  
  <span v-if="liveEox"><a href="https://cloudless.eox.at" target="_blank" rel="noopener noreferrer">EOxCloudless https://cloudless.eox.at</a> by <a href="https://eox.at" target="_blank" rel="noopener noreferrer">EOX IT Services GmbH</a> (Contains modified Copernicus Sentinel data 2025)<span v-if="credit"> · </span></span>{{credit}}
 </small>
</template>
<style scoped>
.map-layer-toggle{display:flex;flex-direction:column;align-items:center;gap:7px;z-index:5}
 .map-mode-cycle{position:relative}.mode-index{position:absolute;top:1px;left:1px;padding:1px 3px;background:#f5f4ec;color:#121314;font:900 10px Consolas,monospace;border:1px solid #121314}
.climate-legend{margin-bottom:4px;color:#f5f4ec;font-size:12px;font-weight:700;max-width:min(620px,calc(100vw - 90px));pointer-events:auto}
.climate-current{display:flex;flex-wrap:wrap;gap:6px;align-items:center;font-size:12px;color:#f5f4ec;margin-bottom:3px}
.climate-current b{color:#f0c779}.climate-current span,.climate-swatches button{display:inline-flex;align-items:center;gap:4px}.climate-legend i{display:inline-block;width:11px;height:11px;border:1px solid #f5f4ec;flex-shrink:0}
.climate-groups{display:flex;flex-wrap:wrap;gap:2px 8px;max-height:105px;overflow:auto}.climate-group{display:flex;align-items:center;gap:4px;flex-wrap:wrap}.climate-group>b{font-size:11px;white-space:nowrap;color:#deded6}.climate-swatches{display:inline-flex;flex-wrap:wrap;gap:1px}.climate-swatches button{border:1px solid transparent;background:transparent;color:#f5f4ec;font:600 10px Consolas,monospace;padding:2px;min-height:23px;cursor:pointer}.climate-swatches button:hover,.climate-swatches button[aria-pressed=true],.climate-swatches button:focus-visible{border-color:#f0c779}
@media(max-width:600px){.climate-groups{max-height:66px;gap:2px 6px}.climate-current{font-size:11px}.climate-group>b{font-size:10px}.climate-swatches button{font-size:10px;min-height:28px}.climate-legend i{width:9px;height:9px}}
.map-layer-toggle button:disabled{opacity:.42;cursor:not-allowed}
.map-credit{padding:5px 8px;max-width:calc(100vw - 80px);white-space:normal;line-height:1.35;border-radius:7px;background:#081525b5;text-shadow:0 1px 3px #000;z-index:3;bottom:max(6px,env(safe-area-inset-bottom))}
.home-source-footer{position:fixed;left:max(10px,env(safe-area-inset-left));right:max(10px,env(safe-area-inset-right));bottom:max(6px,env(safe-area-inset-bottom));z-index:8;color:#edf5ff;font-size:11px;line-height:1.4;pointer-events:none}
.home-source-line{display:flex;align-items:flex-end;justify-content:space-between;gap:6px}
.home-source-active,.home-source-links{background:#081525d9;padding:5px 8px;border-radius:7px;pointer-events:auto}
.home-source-active{display:flex;flex-wrap:wrap;gap:3px 14px;min-width:0;overflow-wrap:anywhere;text-shadow:0 1px 2px #000}
.home-source-active>span{min-width:0}
.home-source-links{flex-shrink:0}
.home-source-footer a{color:inherit;text-decoration:underline;text-underline-offset:2px}
.home-source-footer a:focus-visible{outline:2px solid #f0c779;outline-offset:3px}
@media(max-width:600px){.home-source-footer{font-size:10px}.home-source-line{gap:4px}.home-source-active{display:grid;gap:2px;padding:5px 7px}.home-source-links{padding:5px 7px}.home-source-links a{display:inline-flex;min-height:32px;align-items:center}}
.map-credit a{color:#eaf7ff;text-decoration:underline;pointer-events:auto}.map-locked{pointer-events:none}
</style>
