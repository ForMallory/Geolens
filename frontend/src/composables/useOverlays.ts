import { ref,watch,onBeforeUnmount,type MaybeRefOrGetter,toValue } from 'vue'
import {fetchAsset} from '../api/client'
export function useOverlays(paths:MaybeRefOrGetter<string[]>,token:MaybeRefOrGetter<string|undefined>){
 const urls=ref<string[]>([]);let controller:AbortController|undefined,epoch=0
 function release(){controller?.abort();for(const u of urls.value)URL.revokeObjectURL(u);urls.value=[]}
 watch([()=>toValue(paths),()=>toValue(token)],async()=>{const n=++epoch;release();controller=new AbortController();const signal=controller.signal,files=toValue(paths)
 for(const path of files){try{const blob=await fetchAsset(path,toValue(token),signal);if(n!==epoch)return;urls.value.push(URL.createObjectURL(blob))}catch(e){if(signal.aborted)return;console.warn('GeoLens overlay unavailable')}}},{immediate:true,deep:true})
 onBeforeUnmount(()=>{epoch++;release()})
 return urls
}
