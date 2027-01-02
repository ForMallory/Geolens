<script setup lang="ts">
import { ref,computed,watch,onMounted,onBeforeUnmount,nextTick } from 'vue'
import { ZoomIn,ZoomOut,RotateCcw,Hand,ScanLine } from 'lucide-vue-next'
import type {ImageAsset,Geometry,Target,Point} from '../types'
import {useAsset} from '../composables/useAsset'
import {clamp,hits} from '../composables/geometry'
const props=withDefaults(defineProps<{image:ImageAsset;token?:string;targets?:Target[];selectedId?:string|null;fixedGeometry?:Geometry|null;keypoints?:Point[];showAll?:boolean;showKeypoints?:boolean;interactive?:boolean;label?:string;subLabel?:string;overlayImages?:string[];frameless?:boolean;selectable?:boolean}>(),{targets:()=>[],keypoints:()=>[],interactive:true,selectable:true,frameless:false,label:'现场照片',overlayImages:()=>[]})
const emit=defineEmits<{select:[Target];positions:[Point[],{left:number;top:number;right:number;bottom:number}];hover:[Target|null];change:[]}>()
const viewport=ref<HTMLElement>(), size=ref({w:1,h:1}),zoom=ref(1),pan=ref<Point>([0,0]),hover=ref<Target|null>(null),overlap=ref<Target[]>([]),hoverIndex=ref(0),dragging=ref(false)
const panStart=ref<{x:number;y:number;px:number;py:number;id:number}|null>(null)
const {src,loading,error,refresh}=useAsset(()=>props.image.url??props.image.path,()=>props.token)
const fit=computed(()=>Math.min(size.value.w/Math.max(props.image.width,1),size.value.h/Math.max(props.image.height,1)))
const scale=computed(()=>fit.value*zoom.value)
const left=computed(()=>(size.value.w-props.image.width*scale.value)/2+pan.value[0])
const top=computed(()=>(size.value.h-props.image.height*scale.value)/2+pan.value[1])
const selection=computed(()=>props.targets.find(t=>t.target_id===props.selectedId))
const active=computed(()=>props.showAll?props.targets:[...new Map([selection.value,props.frameless?null:hover.value].filter((x):x is Target=>!!x).map(x=>[x.target_id,x])).values()])
const keyboardPoint=ref<Point|null>(null)
const coordStyle=computed(()=>({width:props.image.width+'px',height:props.image.height+'px',transform:'translate3d('+left.value+'px,'+top.value+'px,0) scale('+scale.value+')'}))
let obs:ResizeObserver
function measure(){if(viewport.value?.clientWidth&&viewport.value.clientHeight){size.value={w:viewport.value.clientWidth,h:viewport.value.clientHeight};report()}}
function report(){nextTick(()=>{const b=viewport.value?.getBoundingClientRect();if(!b)return;emit('positions',props.keypoints.map(([x,y])=>[b.left+left.value+x*scale.value,b.top+top.value+y*scale.value]),{left:b.left,top:b.top,right:b.right,bottom:b.bottom});emit('change')})}
watch([zoom,pan,()=>props.keypoints,()=>props.image],report,{deep:true})
watch(()=>props.image.url,()=>{reset();hover.value=null;overlap.value=[]})
// Safari can emit its own gesture events in addition to pointer events.
// Suppress browser-page magnification only inside the image viewport.
function preventNativeGesture(e:Event){e.preventDefault()}
onMounted(()=>{obs=new ResizeObserver(measure);if(viewport.value){obs.observe(viewport.value);viewport.value.addEventListener('gesturestart',preventNativeGesture,{passive:false});viewport.value.addEventListener('gesturechange',preventNativeGesture,{passive:false})}measure();window.addEventListener('scroll',report,true)})
onBeforeUnmount(()=>{obs?.disconnect();viewport.value?.removeEventListener('gesturestart',preventNativeGesture);viewport.value?.removeEventListener('gesturechange',preventNativeGesture);window.removeEventListener('scroll',report,true)})
function reset(){zoom.value=1;pan.value=[0,0];report()}
function adjust(amount:number,anchor?:Point){
 const before=scale.value;const cursor=anchor??[size.value.w/2,size.value.h/2]
 const target:Point=[(cursor[0]-left.value)/before,(cursor[1]-top.value)/before]
 zoom.value=clamp(zoom.value*amount,1,7)
 const after=fit.value*zoom.value
 pan.value=bounded([cursor[0]-target[0]*after-(size.value.w-props.image.width*after)/2,cursor[1]-target[1]*after-(size.value.h-props.image.height*after)/2],after)
 if(zoom.value===1)pan.value=[0,0]
}
function bounded(p:Point,s=scale.value):Point{let maxX=Math.max(0,(props.image.width*s-size.value.w)/2),maxY=Math.max(0,(props.image.height*s-size.value.h)/2);return [clamp(p[0],-maxX,maxX),clamp(p[1],-maxY,maxY)]}
function pointer(e:PointerEvent|WheelEvent):Point{let r=viewport.value!.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top]}
function pixel(e:PointerEvent):Point{let [x,y]=pointer(e);return[(x-left.value)/scale.value,(y-top.value)/scale.value]}
function updateHover(e:PointerEvent){if(!props.interactive||props.frameless)return;const targets=hits(pixel(e),props.targets);if(targets.map(t=>t.target_id).join()!==overlap.value.map(t=>t.target_id).join()){overlap.value=targets;hoverIndex.value=0}hover.value=targets[hoverIndex.value]??null;emit('hover',hover.value)}
// Touch pinch uses the same image-space coordinates as mouse-wheel zoom.
const pointers=new Map<number,Point>()
let multiTouch=false
function touchPair(){
 const [a,b]=[...pointers.values()]
 if(!a||!b)return null
 return {center:[(a[0]+b[0])/2,(a[1]+b[1])/2] as Point,distance:Math.max(1,Math.hypot(a[0]-b[0],a[1]-b[1]))}
}
function down(e:PointerEvent){
 if(e.pointerType!=='touch'&&e.button!==0)return
 keyboardPoint.value=null
 if(e.pointerType==='touch'){
  if(!pointers.size)multiTouch=false
  pointers.set(e.pointerId,pointer(e));viewport.value?.setPointerCapture(e.pointerId)
  if(pointers.size>1){multiTouch=true;panStart.value=null;dragging.value=true;hover.value=null;return}
 }
 panStart.value={x:e.clientX,y:e.clientY,px:pan.value[0],py:pan.value[1],id:e.pointerId};dragging.value=false;viewport.value?.focus({preventScroll:true})
}
function move(e:PointerEvent){
 if(e.pointerType==='touch'&&pointers.has(e.pointerId)){
  const before=touchPair();pointers.set(e.pointerId,pointer(e));const after=touchPair()
  if(before&&after){
   // Preserve the image pixel under the old centroid at the new centroid.
   const px=(before.center[0]-left.value)/scale.value,py=(before.center[1]-top.value)/scale.value
   zoom.value=clamp(zoom.value*after.distance/before.distance,1,7)
   const s=fit.value*zoom.value
   pan.value=bounded([after.center[0]-px*s-(size.value.w-props.image.width*s)/2,after.center[1]-py*s-(size.value.h-props.image.height*s)/2],s)
   return
  }
  if(multiTouch&&!panStart.value)return
 }
 let st=panStart.value
 if(st&&st.id===e.pointerId&&(Math.hypot(e.clientX-st.x,e.clientY-st.y)>5||dragging.value)){
 dragging.value=true;viewport.value?.setPointerCapture(e.pointerId);pan.value=bounded([st.px+e.clientX-st.x,st.py+e.clientY-st.y]);hover.value=null;return
 }
 if(e.pointerType!=='touch')updateHover(e)
}
let lastPicked:Point|null=null,lastPickedId:string|null=null
function choosePixel(p:Point){if(!props.interactive||!props.selectable)return
 const[x,y]=p;if(x<0||y<0||x>=props.image.width||y>=props.image.height)return
 const candidates=hits(p,props.targets);const repeat=lastPicked&&Math.hypot(p[0]-lastPicked[0],p[1]-lastPicked[1])<5;const ix=repeat?candidates.findIndex(t=>t.target_id===lastPickedId):-1;const t=candidates[(ix+1)%Math.max(1,candidates.length)];lastPicked=p;lastPickedId=t?.target_id??null
 if(t)emit('select',t)
 else {const d=12/Math.max(.001,scale.value);emit('select',{target_id:'manual:'+x+':'+y,geometry_type:'bbox',bbox:[x-d,y-d,x+d,y+d],inspect_available:false,match_available:false})}
}
function finishPointer(e:PointerEvent,cancelled=false){
 if(e.pointerType==='touch'){
  pointers.delete(e.pointerId)
  if(multiTouch){
   panStart.value=null
   if(pointers.size===1){
    const [id,p]=[...pointers.entries()][0]
    const r=viewport.value!.getBoundingClientRect()
    panStart.value={x:p[0]+r.left,y:p[1]+r.top,px:pan.value[0],py:pan.value[1],id}
   }
   if(!pointers.size){multiTouch=false;dragging.value=false}
   if(viewport.value?.hasPointerCapture(e.pointerId))viewport.value.releasePointerCapture(e.pointerId)
   return
  }
 }
 const st=panStart.value;if(!st||st.id!==e.pointerId)return
 panStart.value=null
 if(viewport.value?.hasPointerCapture(e.pointerId))viewport.value.releasePointerCapture(e.pointerId)
 if(!cancelled&&!dragging.value&&props.interactive&&props.selectable){
  if(props.frameless||e.pointerType==='touch')choosePixel(pixel(e))
  else{updateHover(e);if(hover.value)emit('select',hover.value);else choosePixel(pixel(e))}
 }
 dragging.value=false
}
function up(e:PointerEvent){finishPointer(e)}
function cancel(e:PointerEvent){finishPointer(e,true)}
function leave(){if(pointers.size)return;if(!dragging.value){hover.value=null;overlap.value=[];emit('hover',null)}if(panStart.value&&!dragging.value)panStart.value=null}
function cycle(){if(overlap.value.length>1){hoverIndex.value=(hoverIndex.value+1)%overlap.value.length;hover.value=overlap.value[hoverIndex.value];emit('hover',hover.value)}}
function key(e:KeyboardEvent){
 if(props.frameless&&props.interactive&&props.selectable&&['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Enter'].includes(e.key)&&!e.shiftKey){
  const p=keyboardPoint.value??[props.image.width/2,props.image.height/2] as Point
  if(e.key==='Enter')choosePixel(p)
  else{const dx=(e.key==='ArrowLeft'?-1:e.key==='ArrowRight'?1:0)*Math.max(1,props.image.width*.025),dy=(e.key==='ArrowUp'?-1:e.key==='ArrowDown'?1:0)*Math.max(1,props.image.height*.025);keyboardPoint.value=[clamp(p[0]+dx,0,props.image.width-1),clamp(p[1]+dy,0,props.image.height-1)]}
  e.preventDefault();e.stopPropagation();return
 }
 switch(e.key){case '+':case '=':adjust(1.25);break;case '-':adjust(.8);break;case '0':reset();break;case 'ArrowLeft':pan.value=bounded([pan.value[0]+45,pan.value[1]]);break;case'ArrowRight':pan.value=bounded([pan.value[0]-45,pan.value[1]]);break;case'ArrowUp':pan.value=bounded([pan.value[0],pan.value[1]+45]);break;case'ArrowDown':pan.value=bounded([pan.value[0],pan.value[1]-45]);break;case'Enter':if(hover.value&&props.interactive&&props.selectable)emit('select',hover.value);break;case' ':if(!props.interactive||props.frameless)return;cycle();break; default:return;}e.preventDefault();e.stopPropagation()
}
function pts(poly:Point[]){return poly.map(p=>p.join(',')).join(' ')}
defineExpose({reset})
</script>
<template>
  <div class="photo-view" :class="{frameless}">
    <div v-if="!frameless" class="photo-top"><div class="photo-label"><ScanLine :size="15"/>{{label}} <span v-if="subLabel">{{subLabel}}</span></div><span class="mono dim photo-resolution">{{image.width}} × {{image.height}}</span></div>
    <div ref="viewport" class="photo-viewport" :class="{dragging,interactive}" tabindex="0"  :aria-label="frameless?'照片，双指或加减号缩放，方向键移动选择光标，Enter 选择，同处连续点击切换重叠实例，Shift 加方向键平移，0 重置':'图像观察区，可使用加减号缩放、方向键移动、0重置'" @keydown="key" @wheel.prevent="adjust($event.deltaY<0?1.15:1/1.15,pointer($event))" @pointerdown="down" @pointermove="move" @pointerup="up" @pointerleave="leave" @pointercancel="cancel">
      <div v-if="loading" class="asset-state"><span class="loader"/>正在载入图像…</div><div v-else-if="error" class="asset-state">{{error}}<button class="btn ghost" @pointerdown.stop @click="refresh">重试</button></div>
      <div v-else-if="src" class="photo-plane" :style="coordStyle">
        <img :src="src" :width="image.width" :height="image.height" :alt="label" draggable="false"/>
        <img v-for="overlay in overlayImages" :key="overlay" class="pixel-overlay" :src="overlay" :width="image.width" :height="image.height" alt="" draggable="false"/>
        <svg class="photo-overlay" :viewBox="'0 0 '+image.width+' '+image.height" :width="image.width" :height="image.height" aria-hidden="true">
          <g v-for="(g,i) in [...active,...(fixedGeometry?[fixedGeometry]:[])]" :key="i" :class="[(g as Target).target_id===selectedId?'selected':'',showAll?'review-geometry':'']">
            <polygon v-if="g.polygon?.length" :points="pts(g.polygon)" class="target-shape"/>
            <polygon v-else-if="g.polygons?.length" v-for="(p,j) in g.polygons" :key="j" :points="pts(p)" class="target-shape"/>
            <rect v-else :x="g.bbox[0]" :y="g.bbox[1]" :width="g.bbox[2]-g.bbox[0]" :height="g.bbox[3]-g.bbox[1]" class="target-shape"/>
            <template v-if="showAll && (g as Target).target_id">
              <rect :x="g.bbox[0]" :y="Math.max(0,g.bbox[1]-23/scale)" :width="Math.min(140/scale,image.width-g.bbox[0])" :height="22/scale" fill="#172637"/>
              <text :x="g.bbox[0]+5/scale" :y="Math.max(0,g.bbox[1]-6/scale)" :font-size="12/scale" fill="#c4e0f6">{{(g as Target).label??(g as Target).target_id}}</text>
            </template>
          </g>
          <g v-if="frameless&&keyboardPoint&&!showAll" class="keyboard-target"><circle :cx="keyboardPoint[0]" :cy="keyboardPoint[1]" :r="9/scale" fill="none" stroke="white" stroke-width="2" vector-effect="non-scaling-stroke"/><path :d="'M'+(keyboardPoint[0]-15/scale)+' '+keyboardPoint[1]+'h'+30/scale+' M'+keyboardPoint[0]+' '+(keyboardPoint[1]-15/scale)+'v'+30/scale" stroke="white" stroke-width="1.4" vector-effect="non-scaling-stroke"/></g>
          <g v-if="showKeypoints!==false"><circle v-for="(p,i) in keypoints" :key="i" :cx="p[0]" :cy="p[1]" :r="4/scale" fill="#ffd169" stroke="#261d10" stroke-width="1.2" vector-effect="non-scaling-stroke"/></g>
        </svg>
      </div>
      <div v-if="hover&&!showAll&&!frameless" class="hover-tip"><span class="blue-dot"/>目标 <span v-if="overlap.length>1">· {{hoverIndex+1}}/{{overlap.length}}</span><button v-if="overlap.length>1" class="btn tiny" @pointerdown.stop @click.stop="cycle">切换</button><span v-else> · 点击选择</span></div>
    </div>
    <div v-if="!frameless" class="photo-controls">
      <div class="control-group"><button class="icon-btn" type="button" aria-label="缩小图像" title="缩小（-）" @click="adjust(.8)"><ZoomOut :size="17"/></button><span class="mono zoom-readout">{{Math.round(zoom*100)}}%</span><button class="icon-btn" type="button" aria-label="放大图像" title="放大（+）" @click="adjust(1.25)"><ZoomIn :size="17"/></button><span class="divider"/><button class="icon-btn" type="button" aria-label="重置图像" title="重置（0）" @click="reset"><RotateCcw :size="16"/></button></div>
      <span class="photo-hint"><Hand :size="13"/> 拖动 · 滚轮 / 双指缩放</span>
      <select v-if="interactive&&targets.length" class="target-select" aria-label="键盘选择目标" :value="selectedId??''" @change="e=>{const t=targets.find(t=>t.target_id===(e.target as HTMLSelectElement).value);if(t)emit('select',t)}"><option value="" disabled>选择目标</option><option v-for="(t,i) in targets" :key="t.target_id" :value="t.target_id">目标 {{i+1}}</option></select>
    </div>
  </div>
</template>
