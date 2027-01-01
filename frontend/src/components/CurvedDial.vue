<script setup lang="ts">
import { computed, ref, nextTick } from 'vue'
interface Item { id:string; label:string; detail?:string; icon?:string; disabled?:boolean; blocked?:boolean }
const props=withDefaults(defineProps<{items:Item[];modelValue:string;active?:string|null;label:string;disabled?:boolean}>(),{active:null,disabled:false})
const emit=defineEmits<{'update:modelValue':[string];activate:[string,boolean]}>()
const group=ref<HTMLElement>()
const focusIndex=computed(()=>Math.max(0,props.items.findIndex(x=>x.id===props.modelValue)))
function offset(i:number){let d=i-focusIndex.value;const n=props.items.length;if(n>2){if(d>n/2)d-=n;if(d< -n/2)d+=n}return d}
function select(i:number,focus=false){if(props.disabled)return;const item=props.items[i];if(!item||item.disabled)return;emit('update:modelValue',item.id);if(focus)nextTick(()=>group.value?.querySelector<HTMLElement>('[data-dial-id="'+item.id+'"]')?.focus({preventScroll:true}))}
function cycle(direction:number,focus=false){for(let n=1;n<=props.items.length;n++){const i=(focusIndex.value+direction*n+props.items.length*2)%props.items.length;if(!props.items[i]?.disabled){select(i,focus);break}}}
let wheelTime=0
function wheel(e:WheelEvent){e.preventDefault();e.stopPropagation();if(props.disabled||Math.abs(e.deltaY)<3)return;const now=performance.now();if(now-wheelTime<160)return;wheelTime=now;cycle(e.deltaY>0?1:-1)}
function key(e:KeyboardEvent){if(props.disabled)return;switch(e.key){case 'ArrowDown':case 'ArrowRight':cycle(1,true);break;case 'ArrowUp':case 'ArrowLeft':cycle(-1,true);break;case 'Home':select(0,true);break;case 'End':select(props.items.length-1,true);break;case 'Enter':case ' ': {const focused=(e.target as HTMLElement).dataset.dialId??props.modelValue;const item=props.items.find(x=>x.id===focused);if(item&&!item.disabled&&!item.blocked)emit('activate',item.id,true);break} default:return;}e.preventDefault();e.stopPropagation()}
let startY=0,startX=0,lastY=0,touchId:number|null=null,swiped=false,suppressUntil=0
function down(e:PointerEvent){if(e.pointerType==='mouse')return;touchId=e.pointerId;startY=lastY=e.clientY;startX=e.clientX;swiped=false}
function move(e:PointerEvent){if(touchId!==e.pointerId)return;const dy=e.clientY-startY;if(Math.abs(dy)>20&&Math.abs(dy)>Math.abs(e.clientX-startX)){swiped=true;group.value?.setPointerCapture(e.pointerId);if(Math.abs(e.clientY-lastY)>35){cycle(e.clientY<lastY?1:-1);lastY=e.clientY}}}
function end(e:PointerEvent){if(touchId!==e.pointerId)return;if(swiped){if(lastY===startY)cycle(e.clientY<startY?1:-1);suppressUntil=performance.now()+500}if(group.value?.hasPointerCapture(e.pointerId))group.value.releasePointerCapture(e.pointerId);touchId=null}
function activate(i:number){if(props.disabled||props.items[i].disabled||performance.now()<suppressUntil)return;const wasFocused=props.items[i].id===props.modelValue;select(i);if(!props.items[i].blocked)emit('activate',props.items[i].id,wasFocused)}
</script>
<template>
 <div ref="group" class="curved-dial" :style="{'--dial-count':items.length}" role="group" :aria-label="label" :aria-disabled="disabled" @wheel="wheel" @keydown="key" @pointerdown.stop="down" @pointermove.stop="move" @pointerup.stop="end" @pointercancel="touchId=null" @dblclick.stop>
  <button v-for="(item,i) in items" :key="item.id" type="button" class="dial-option" :class="{focused:item.id===modelValue,activated:item.id===active}" :style="{'--dial-offset':offset(i),'--dial-bend':Math.abs(offset(i))}" :data-dial-id="item.id" :aria-label="item.label" :aria-description="item.detail" :disabled="disabled||item.disabled" :tabindex="item.id===modelValue?0:-1" :aria-disabled="item.blocked||disabled||item.disabled" :aria-pressed="item.id===active" @click.stop="activate(i)"><span class="dial-number" aria-hidden="true">{{String(i+1).padStart(2,'0')}}</span><span class="dial-copy"><span class="dial-label">{{item.label}}</span><small v-if="item.detail" class="dial-detail">{{item.detail}}</small></span></button>
 </div>
</template>
