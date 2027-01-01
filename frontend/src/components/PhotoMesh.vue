<script setup lang="ts">
import {ref,onMounted,onBeforeUnmount,watch} from 'vue'
import * as THREE from 'three'
import {OrbitControls} from 'three/addons/controls/OrbitControls.js'
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js'
import {ArrowLeft,Box,ZoomIn,ZoomOut,RotateCcw,Info} from 'lucide-vue-next'
import {fetchAsset} from '../api/client'
import type {PhotoMesh} from '../types'
const props=defineProps<{mesh:PhotoMesh;token?:string}>()
defineEmits<{back:[]}>()
const canvas=ref<HTMLCanvasElement>(),stage=ref<HTMLElement>(),loading=ref(true),error=ref('')
let renderer:THREE.WebGLRenderer|undefined,scene:THREE.Scene|undefined,camera:THREE.PerspectiveCamera|undefined,controls:OrbitControls|undefined,observer:ResizeObserver|undefined,abort:AbortController|undefined,frame=0,epoch=0
function draw(){if(renderer&&scene&&camera)renderer.render(scene,camera)}
function schedule(){if(!frame)frame=requestAnimationFrame(()=>{frame=0;const moved=controls?.update();draw();if(moved)schedule()})}
function release(){abort?.abort();observer?.disconnect();controls?.dispose();cancelAnimationFrame(frame);frame=0;if(scene)scene.traverse(o=>{const m=o as THREE.Mesh;m.geometry?.dispose();if(m.material)for(const v of Array.isArray(m.material)?m.material:[m.material])v.dispose()});renderer?.dispose();renderer?.forceContextLoss();scene=undefined;renderer=undefined;camera=undefined;controls=undefined}
function zoom(f:number){if(!controls||!camera)return;const v=camera.position.clone().sub(controls.target);v.setLength(Math.max(controls.minDistance,Math.min(controls.maxDistance,v.length()*f)));camera.position.copy(controls.target).add(v);controls.update();draw()}
async function load(){const n=++epoch;release();loading.value=true;error.value='';abort=new AbortController()
 try{
  const blob=await fetchAsset(props.mesh.resource,props.token,abort.signal);const buffer=await blob.arrayBuffer();if(n!==epoch||!canvas.value||!stage.value)return
  const gltf=await new GLTFLoader().parseAsync(buffer,'');if(n!==epoch)return
  renderer=new THREE.WebGLRenderer({canvas:canvas.value,antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio,1.5));renderer.setClearColor('#15191c');scene=new THREE.Scene();gltf.scene.traverse(o=>{const geo=(o as THREE.Mesh).geometry;const col=geo?.getAttribute('color');if(col){const linear=new Float32Array(col.count*3);const c=new THREE.Color();for(let i=0;i<col.count;i++){c.setRGB(col.getX(i),col.getY(i),col.getZ(i)).convertSRGBToLinear();linear.set([c.r,c.g,c.b],i*3)}geo.setAttribute('color',new THREE.BufferAttribute(linear,3))}});scene.add(gltf.scene);scene.add(new THREE.AmbientLight(0xffffff,1))
  const box=new THREE.Box3().setFromObject(gltf.scene),center=box.getCenter(new THREE.Vector3()),size=box.getSize(new THREE.Vector3());if(!Number.isFinite(size.length())||size.length()<=0)throw Error('网格无有效顶点')
  camera=new THREE.PerspectiveCamera(42,1,.01,100);const aspect=Math.max(1,stage.value.clientWidth)/Math.max(1,stage.value.clientHeight);const half=Math.tan(THREE.MathUtils.degToRad(42/2));const dist=1.12*Math.max(size.y/(2*half),size.x/(2*half*aspect))+size.z/2;camera.position.copy(center).add(new THREE.Vector3(0,0,dist));controls=new OrbitControls(camera,canvas.value);controls.target.copy(center);controls.enableDamping=true;controls.enablePan=false;controls.minDistance=Math.max(size.z*.65,dist*.45);controls.maxDistance=dist*2.5;controls.minAzimuthAngle=-Math.PI/12;controls.maxAzimuthAngle=Math.PI/12;controls.minPolarAngle=Math.PI/2-Math.PI/12;controls.maxPolarAngle=Math.PI/2+Math.PI/12;controls.update();controls.saveState()
  function resize(){if(!renderer||!camera||!stage.value)return;renderer.setSize(stage.value.clientWidth,stage.value.clientHeight,false);camera.aspect=Math.max(1,stage.value.clientWidth)/Math.max(1,stage.value.clientHeight);camera.updateProjectionMatrix();schedule()}
  observer=new ResizeObserver(resize);observer.observe(stage.value);resize();loading.value=false
  controls.addEventListener('change',schedule);schedule()
 }catch(e){if(n===epoch){error.value=e instanceof Error?e.message:'照片网格载入失败';loading.value=false;release()}}
}
function key(e:KeyboardEvent){if(e.key==='+'||e.key==='=')zoom(.8);else if(e.key==='-')zoom(1.25);else if(e.key==='0')controls?.reset();else if(controls&&camera&&['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)){const s=new THREE.Spherical().setFromVector3(camera.position.clone().sub(controls.target));s.theta+=e.key==='ArrowLeft'?-.08:e.key==='ArrowRight'?.08:0;s.phi+=e.key==='ArrowUp'?-.08:e.key==='ArrowDown'?.08:0;camera.position.copy(controls.target).add(new THREE.Vector3().setFromSpherical(s));controls.update();draw()}else return;e.preventDefault()}
onMounted(load);onBeforeUnmount(()=>{epoch++;release()});watch(()=>props.mesh.resource,load)
</script>
<template><section class="result-pane terrain-pane"><div class="result-heading"><button class="btn ghost" @click="$emit('back')"><ArrowLeft :size="16"/>返回原图</button><h2><Box :size="18"/>照片相对深度 3D</h2><span class="tag">真实模型输出</span></div>
 <div ref="stage" class="terrain-stage"><canvas ref="canvas" class="three-canvas" tabindex="0" aria-label="照片相对深度模型；方向键旋转，加减键缩放" @keydown="key"/>
 <div v-if="loading" class="asset-state">载入真实照片网格…</div><div v-else-if="error" class="asset-state">{{error}}<button class="btn ghost" @click="load">重试</button></div>
 <div v-else class="terrain-orbit"><button class="icon-btn" aria-label="放大照片网格" @click="zoom(.8)"><ZoomIn :size="17"/></button><button class="icon-btn" aria-label="缩小照片网格" @click="zoom(1.25)"><ZoomOut :size="17"/></button><button class="icon-btn" aria-label="重置照片网格" @click="controls?.reset()"><RotateCcw :size="17"/></button></div></div>
 <p class="inline-note"><Info :size="15"/>Depth Anything V2 · {{mesh.vertices.toLocaleString()}} 个顶点 · {{mesh.triangles.toLocaleString()}} 个三角面。鼠标拖动可小角度旋转，滚轮缩放；不重建不可见背面，不代表真实尺寸。</p></section></template>
