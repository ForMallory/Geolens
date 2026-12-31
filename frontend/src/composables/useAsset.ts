import { ref,watch,onBeforeUnmount,toValue,type MaybeRefOrGetter } from 'vue'
import {fetchAsset} from '../api/client'
export function useAsset(path:MaybeRefOrGetter<string|undefined>,token:MaybeRefOrGetter<string|undefined>){
 const src=ref(''), loading=ref(false),error=ref('');let controller:AbortController|undefined;let current=''
 const cleanup=()=>{controller?.abort();if(current)URL.revokeObjectURL(current);current=''}
 let version=0
 const refresh=async()=>{let k=++version;cleanup(); src.value='';error.value='';const p=toValue(path);if(!p)return;controller=new AbortController();loading.value=true
 try {const blob=await fetchAsset(p,toValue(token),controller.signal);if(k!==version)return; current=URL.createObjectURL(blob);src.value=current}
 catch(e){if(k===version&&!(e instanceof DOMException&&e.name==='AbortError'))error.value='图片暂不可用'}
 finally{if(k===version)loading.value=false}}
 watch([()=>toValue(path),()=>toValue(token)],refresh,{immediate:true})
 onBeforeUnmount(()=>{version++;cleanup()})
 return{src,loading,error,refresh}
}
