<script setup lang="ts">
import {ref,watch,nextTick,onBeforeUnmount} from 'vue'
import { AlertCircle, X } from 'lucide-vue-next'
const props=defineProps<{open:boolean;title:string;message:string;confirmText:string;busy?:boolean;error?:string}>()
const emit=defineEmits<{cancel:[];confirm:[]}>()
const dialog=ref<HTMLDialogElement>();let previous:HTMLElement|null=null
watch(()=>props.open,async v=>{await nextTick();if(v&&!dialog.value?.open){previous=document.activeElement as HTMLElement;dialog.value?.showModal()}else if(!v&&dialog.value?.open){dialog.value.close();previous?.focus()}},{immediate:true})
function cancel(e:Event){e.preventDefault();if(!props.busy)emit('cancel')}
onBeforeUnmount(()=>dialog.value?.close())
</script>
<template><dialog ref="dialog" class="confirm-dialog" aria-labelledby="confirm-title" @cancel="cancel">
 <div class="dialog-heading"><AlertCircle :size="21"/><h2 id="confirm-title">{{title}}</h2><button class="icon-btn" aria-label="关闭" :disabled="busy" @click="emit('cancel')"><X :size="19"/></button></div>
 <p>{{message}}</p><slot/><p class="error" role="alert" v-if="error">{{error}}</p>
 <div class="dialog-actions"><button class="btn ghost" :disabled="busy" @click="emit('cancel')">取消</button><button class="btn primary" :disabled="busy" @click="emit('confirm')">{{busy?'处理中…':confirmText}}</button></div>
 </dialog></template>
