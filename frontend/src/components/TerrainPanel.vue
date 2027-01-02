<script setup lang="ts">
import {ref,computed,watch,onMounted,onBeforeUnmount,nextTick} from 'vue'
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { ArrowLeft, RotateCcw, Mountain, Box, Map as MapIcon, Move, ZoomIn, ZoomOut, Info } from 'lucide-vue-next'
import type {Terrain,TerrainScale,ColorStop} from '../types'
import {fetchAsset} from '../api/client'
import {terrainNorthAngle} from '../composables/terrainOrientation'
const props=defineProps<{terrain:Terrain;token?:string;demo?:boolean}>()
defineEmits<{back:[]}>()
const id=ref(props.terrain.scales[0]?.scale_id??'local'),mode=ref<'2d'|'3d'>('3d'),lighting=ref(true),enhance=ref(false),canvas=ref<HTMLCanvasElement>(),stage=ref<HTMLElement>(),loading=ref(true),error=ref(''),grid=ref<Uint16Array|Float32Array|null>(null),raster=ref<HTMLCanvasElement>()
const scale=computed(()=>props.terrain.scales.find(x=>x.scale_id===id.value)??props.terrain.scales[0])
const names:Record<string,string>={local:'局部',regional:'区域',macro:'宏观'}
const defaultStops:ColorStop[]=[{elevation_m:-6000,color:'#112437'},{elevation_m:-1,color:'#24465b'},{elevation_m:0,color:'#3a584d'},{elevation_m:200,color:'#5c7655'},{elevation_m:500,color:'#8a916a'},{elevation_m:1000,color:'#a49a7b'},{elevation_m:2000,color:'#8e7771'},{elevation_m:3500,color:'#b7b5ad'},{elevation_m:5500,color:'#dededb'}]
const stops=computed<ColorStop[]>(()=>{const mapping=scale.value?.color_mapping;const list=Array.isArray(mapping)?mapping:mapping?.stops;return list?.length?list.slice().sort((a,b)=>a.elevation_m-b.elevation_m):defaultStops})
const extent=computed(()=>scale.value?Math.round(scale.value.extent_width_m/1000)+' × '+Math.round(scale.value.extent_height_m/1000)+' km':'')
const enhancementFactor=computed(()=>{const s=scale.value;if(!s)return 1;const normalHeight=(s.elevation_max-s.elevation_min)*120/s.extent_width_m*(s.vertical_exaggeration||1);return Math.max(1,Math.min(8,26/Math.max(.001,normalHeight)))})
const northAngle=ref(0)
const useReduced=matchMedia('(prefers-reduced-motion: reduce)').matches
let renderer:THREE.WebGLRenderer|undefined,scene:THREE.Scene|undefined,camera:THREE.PerspectiveCamera|undefined,controls:OrbitControls|undefined,mesh:THREE.Mesh|undefined,light:THREE.DirectionalLight|undefined,animation=0,observer:ResizeObserver|undefined,abort:AbortController|undefined,generation=0, requestDraw:(()=>void)|undefined
function colorAt(v:number){
 const list=stops.value
 if(v<=list[0].elevation_m)return new THREE.Color(list[0].color)
 for(let i=1;i<list.length;i++){const lo=list[i-1],hi=list[i];if(v<=hi.elevation_m){const t=(v-lo.elevation_m)/(hi.elevation_m-lo.elevation_m);const a=new THREE.Color(lo.color).convertLinearToSRGB(),b=new THREE.Color(hi.color).convertLinearToSRGB();return a.lerp(b,t).convertSRGBToLinear()}}
 return new THREE.Color(list[list.length-1].color)
}
function destroy(){northAngle.value=0;if(animation)cancelAnimationFrame(animation);animation=0;requestDraw=undefined;observer?.disconnect();observer=undefined;controls?.dispose();controls=undefined
 if(scene){scene.traverse(obj=>{const m=obj as THREE.Mesh;if(m.geometry)m.geometry.dispose();if(m.material){for(const mat of Array.isArray(m.material)?m.material:[m.material])mat.dispose()}})}
 renderer?.dispose();renderer?.forceContextLoss();renderer=undefined;scene=undefined;camera=undefined;mesh=undefined;light=undefined}
function resource(s:TerrainScale){return typeof s.heightmap_resource==='string'?s.heightmap_resource:s.heightmap_resource?.url}
async function load(){const n=++generation;abort?.abort();abort=new AbortController();destroy();error.value='';loading.value=true;grid.value=null;const s=scale.value;if(!s){loading.value=false;error.value='没有可用高程数据';return}
 try{const raw=await fetchAsset(resource(s),props.token,abort.signal);const bin=await raw.arrayBuffer();if(n!==generation)return;const floats=s.heightmap_format==='float32_le',bytes=floats?4:2;if(bin.byteLength!==s.width*s.height*bytes)throw Error('高程数据尺寸不一致');const v=new DataView(bin);const arr=floats?new Float32Array(s.width*s.height):new Uint16Array(s.width*s.height);for(let i=0;i<arr.length;i++)arr[i]=floats?v.getFloat32(i*4,true):v.getUint16(i*2,true);grid.value=arr;loading.value=false;await nextTick();render()}
 catch(e){if(n===generation&&!(e instanceof DOMException&&e.name==='AbortError')){error.value=e instanceof Error?e.message:'地形加载失败';loading.value=false}}
}
function validElevation(v:number,s:TerrainScale){return Number.isFinite(v)&&v!==s.nodata_value}
function render2d(){let s=scale.value,a=grid.value,c=raster.value;if(!s||!a||!c)return;c.width=s.width;c.height=s.height;let ctx=c.getContext('2d');if(!ctx)return;const data=ctx.createImageData(s.width,s.height);for(let i=0;i<a.length;i++){let col=colorAt(validElevation(a[i],s)?a[i]:s.elevation_min);col.convertLinearToSRGB();data.data[i*4]=Math.round(col.r*255);data.data[i*4+1]=Math.round(col.g*255);data.data[i*4+2]=Math.round(col.b*255);data.data[i*4+3]=validElevation(a[i],s)?255:0}ctx.putImageData(data,0,0)}
function setup3d(){
 let s=scale.value,a=grid.value,c=canvas.value,el=stage.value;if(!s||!a||!c||!el)return
 try{renderer=new THREE.WebGLRenderer({canvas:c,antialias:true,alpha:false,powerPreference:'low-power'});renderer.setPixelRatio(Math.min(devicePixelRatio,1.5));renderer.setClearColor('#101923');renderer.shadowMap.enabled=true;renderer.shadowMap.type=THREE.PCFSoftShadowMap
 scene=new THREE.Scene();camera=new THREE.PerspectiveCamera(42,1,.1,2000);camera.position.set(112,95,125);controls=new OrbitControls(camera,c);controls.enableDamping=true;controls.dampingFactor=.12;controls.target.set(0,6,0);controls.minDistance=32;controls.maxDistance=600;controls.maxPolarAngle=Math.PI/2-.03;controls.saveState()
 const baseW=120, baseH=baseW*s.extent_height_m/s.extent_width_m,step=Math.max(1,Math.ceil(Math.max(s.width,s.height)/200)), cols=Math.ceil((s.width-1)/step)+1, rows=Math.ceil((s.height-1)/step)+1
 let geo=new THREE.PlaneGeometry(baseW,baseH,cols-1,rows-1);geo.rotateX(-Math.PI/2)
 const pos=geo.attributes.position as THREE.BufferAttribute;const heights=new Float32Array(pos.count);const colors=new Float32Array(pos.count*3);const valid=new Uint8Array(pos.count)
 const mScale=baseW/s.extent_width_m;const exaggerated=Math.min(Math.max(s.vertical_exaggeration||1,1),14)
 for(let j=0;j<rows;j++)for(let i=0;i<cols;i++){
  const point=j*cols+i;const x=Math.min(i*step,s.width-1),y=Math.min(j*step,s.height-1);let h=a[y*s.width+x];valid[point]=validElevation(h,s)?1:0;if(!valid[point])h=s.elevation_min||0
  heights[point]=Math.max(0,(h-s.elevation_min)*mScale*exaggerated);const color=colorAt(h);colors.set([color.r,color.g,color.b],point*3);pos.setY(point,useReduced?heights[point]:0)
 }
 const original=geo.index?.array; if(original){const indices:number[]=[];for(let i=0;i<original.length;i+=3){const a=original[i],b=original[i+1],c=original[i+2];if(valid[a]&&valid[b]&&valid[c])indices.push(a,b,c)}geo.setIndex(indices)}
 geo.setAttribute('color',new THREE.BufferAttribute(colors,3));geo.computeVertexNormals()
 const material=new THREE.MeshStandardMaterial({vertexColors:true,roughness:1,metalness:0,side:THREE.DoubleSide,flatShading:false});mesh=new THREE.Mesh(geo,material);mesh.castShadow=true;mesh.receiveShadow=true;mesh.scale.y=enhance.value?enhancementFactor.value:1;scene.add(mesh)
 const gridHelper=new THREE.GridHelper(Math.max(baseW,baseH)*1.2,12,'#34465b','#34465b');gridHelper.position.y=-.3;scene.add(gridHelper)
 const ambient=new THREE.HemisphereLight('#d6e9fb','#334c42',1.6);scene.add(ambient)
 light=new THREE.DirectionalLight('#fff1d8',2.4);light.position.set(-85,120,50);light.castShadow=true;light.shadow.mapSize.set(1024,1024);light.shadow.camera.left=-95;light.shadow.camera.right=95;light.shadow.camera.top=95;light.shadow.camera.bottom=-95;scene.add(light)
 light.visible=lighting.value
 const resize=()=>{if(!renderer||!camera||!el)return;renderer.setSize(el.clientWidth,el.clientHeight,false);camera.aspect=Math.max(el.clientWidth,1)/Math.max(el.clientHeight,1);camera.updateProjectionMatrix();requestDraw?.()};observer=new ResizeObserver(resize);observer.observe(el);resize()
 let start=performance.now(),last=-1
 const tick=(now:number)=>{animation=0;if(!renderer||!camera||!controls||!scene)return;const t=useReduced?1:Math.min(1,(now-start)/760);if(t!==last){let ease=t*t*(3-2*t);for(let i=0;i<pos.count;i++)pos.setY(i,heights[i]*ease);pos.needsUpdate=true;geo.computeVertexNormals();last=t}
 const changed=controls.update();northAngle.value=terrainNorthAngle(camera.position.x-controls.target.x,camera.position.z-controls.target.z);renderer.render(scene,camera);if(t<1||changed)requestDraw?.()};requestDraw=()=>{if(!animation)animation=requestAnimationFrame(tick)};controls.addEventListener('change',requestDraw);requestDraw()
 }catch(e){destroy();mode.value='2d';error.value='WebGL 不可用，已切换到二维高程图。';nextTick(render2d)}
}
function render(){destroy();mode.value==='3d'?setup3d():render2d()}
function moveCamera(dir:number){if(camera&&controls){const d=camera.position.clone().sub(controls.target);const len=Math.max(controls.minDistance,Math.min(controls.maxDistance,d.length()*dir));camera.position.copy(controls.target.clone().add(d.setLength(len)));controls.update();requestDraw?.()}}
function keyTerrain(e:KeyboardEvent){if(!camera||!controls)return
 if(e.key==='+'||e.key==='=')moveCamera(.8)
 else if(e.key==='-')moveCamera(1.25)
 else if(e.key==='0')controls.reset()
 else if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)){
 if(e.shiftKey){const forward=camera.getWorldDirection(new THREE.Vector3());forward.y=0;forward.normalize();const right=forward.clone().cross(new THREE.Vector3(0,1,0));const d=(e.key==='ArrowLeft'?right.clone().negate():e.key==='ArrowRight'?right:e.key==='ArrowUp'?forward:forward.clone().negate()).multiplyScalar(6);camera.position.add(d);controls.target.add(d)}
 else {const s=new THREE.Spherical().setFromVector3(camera.position.clone().sub(controls.target));if(e.key==='ArrowLeft'||e.key==='ArrowRight')s.theta+=(e.key==='ArrowLeft'?-1:1)*.12;else s.phi=Math.max(.1,Math.min(Math.PI/2-.03,s.phi+(e.key==='ArrowUp'?-.11:.11)));camera.position.copy(controls.target.clone().add(new THREE.Vector3().setFromSpherical(s)))}
 controls.update()
 }else return;e.preventDefault();requestDraw?.()
}

watch([id,()=>props.terrain],load,{deep:false});watch(mode,async()=>{await nextTick();if(grid.value)render()});watch(lighting,x=>{if(light){light.visible=x;requestDraw?.()}});watch(enhance,x=>{if(mesh){mesh.scale.y=x?enhancementFactor.value:1;requestDraw?.()}})
onMounted(load);onBeforeUnmount(()=>{generation++;abort?.abort();destroy()})
</script>
<template>
 <div class="result-pane terrain-pane">
  <div class="result-heading"><button class="btn ghost" @click="$emit('back')"><ArrowLeft :size="16"/>返回原图</button><h2><Mountain :size="19"/> 立体地形</h2><span class="tag demo-tag" v-if="demo">程序生成 DEM 示例</span><span v-else class="tag">真实 Copernicus DSM</span></div>
  <div class="terrain-controls"><div v-if="terrain.scales.length>1" class="segmented"><button v-for="s in terrain.scales" :key="s.scale_id" :aria-pressed="id===s.scale_id" :class="{active:id===s.scale_id}" @click="id=s.scale_id">{{names[s.scale_id]??s.scale_id}} {{Math.round(s.extent_width_m/1000)}} km</button></div><div class="segmented"><button :aria-pressed="mode==='2d'" :class="{active:mode==='2d'}" @click="mode='2d'"><MapIcon :size="15"/>二维</button><button :aria-pressed="mode==='3d'" :class="{active:mode==='3d'}" @click="mode='3d'"><Box :size="15"/>三维</button></div><button v-if="mode==='3d'" class="relief-toggle" :class="{active:enhance}" :aria-pressed="enhance" @click="enhance=!enhance"><Mountain :size="17"/><span>增强起伏</span><strong>{{enhance?'开启':'关闭'}}</strong></button></div>
  <div ref="stage" class="terrain-stage">
    <div v-if="loading" class="asset-state"><span class="loader"/>按需读取高程数据…</div>
    <div v-else-if="!grid" class="asset-state">{{error}} <button class="btn ghost" @click="load">重试</button></div>
    <canvas v-if="!loading && grid && mode==='3d'" ref="canvas" class="three-canvas" aria-label="三维高程网格，方向键旋转，Shift 加方向键平移，+/- 缩放，0 重置" tabindex="0" @keydown="keyTerrain"/>
    <div v-if="!loading && grid && mode==='2d'" class="raster-wrap"><canvas ref="raster" class="raster-canvas" aria-label="二维高程热力图"/></div>
    <div class="north terrain-north" role="img" :aria-label="mode==='3d'?'指北针，随三维视角旋转':'指北针，正北朝上'">
      <svg viewBox="0 0 64 64" width="58" height="58" aria-hidden="true">
        <circle cx="32" cy="32" r="30" fill="#151719" stroke="#d5d5cb" stroke-width="1.5"/>
        <g :transform="'rotate('+(mode==='3d'?northAngle:0)+' 32 32)'">
          <path d="M32 11 L24 33 L32 29 L40 33 Z" fill="#f6f6ed" stroke="#f6f6ed"/>
          <path d="M32 53 L24 31 L32 35 L40 31 Z" fill="#777970" stroke="#a5a69d"/>
          <text x="32" y="10" text-anchor="middle" fill="#f6f6ed" font-weight="900" font-size="10">N</text>
        </g>
      </svg>
    </div><div class="scale-mark"><span/>{{extent}}</div>
    <div v-if="mode==='3d'&&grid" class="terrain-orbit"><button class="icon-btn" title="放大" aria-label="放大三维地形" @click="moveCamera(.8)"><ZoomIn :size="17"/></button><button class="icon-btn" title="缩小" aria-label="缩小三维地形" @click="moveCamera(1.25)"><ZoomOut :size="17"/></button><button class="icon-btn" aria-label="重置三维视角" title="重置视角" @click="controls?.reset()"><RotateCcw :size="17"/></button></div>
    <span v-if="error&&grid" class="map-notice">{{error}}</span>
  </div>
  <div class="terrain-footer"><div class="legend"><span v-for="s in stops" :key="s.elevation_m"><i :style="{background:s.color}"/>{{s.elevation_m}}m</span></div><label class="toggle" v-if="mode==='3d'"><input type="checkbox" v-model="lighting"/>光照 / 阴影</label><span class="small dim"><Move :size="13"/> 左键旋转 · 右键平移 · 滚轮</span></div>
  <p class="inline-note"><Info :size="15"/>高程范围 {{Math.round(scale?.elevation_min??0)}}–{{Math.round(scale?.elevation_max??0)}} m · 网格间距 {{Math.round(scale?.resolution_m||0)}} m<span v-if="scale?.source_resolution_m"> · 原始数据 {{scale.source_resolution_m}} m</span>。垂直夸张 ×{{((scale?.vertical_exaggeration||1)*(enhance?enhancementFactor:1)).toFixed(1)}}（仅显示高度）。局部坐标系；照片拍摄点不一定在中心，不是单目重建。</p>
 </div>
</template>

<style scoped>
.terrain-north{top:10px;left:10px;filter:drop-shadow(2px 2px 0 #0009)}
.relief-toggle{display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:44px;padding:0 13px;border:2px solid #dddcd1;background:#202224;color:#f2f2e9;border-radius:2px;font-size:13px;font-weight:800;box-shadow:3px 3px 0 #0009;cursor:pointer}
.relief-toggle strong{background:#454743;color:#f4f4ec;padding:3px 7px;border-radius:1px;font-size:11px}
.relief-toggle.active{background:#f2f2e9;color:#171819;border-color:#171819}
.relief-toggle.active strong{background:#171819;color:#f2f2e9}
.relief-toggle:focus-visible{outline:2px solid #fff;outline-offset:2px}
@media(max-width:600px){.relief-toggle{flex:1 0 100%;min-height:44px}.terrain-north svg{width:50px;height:50px}}
</style>
