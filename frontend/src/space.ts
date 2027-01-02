import { reactive, markRaw } from 'vue'
import type {Position,Score} from './types'
import type {CountryGeometry} from './composables/practiceBoundaries'
// Shared by the persistent map and the route-specific workbench. The callback
// samples the exact pin tip at the moment of confirmation, not a previous drag.
export const space=reactive({
 ready:false, practiceMode:'unavailable' as 'local'|'official'|'cnmaps_preview'|'cnmaps_operator'|'unavailable', administrativeAvailable:false, center:null as Position|null, score:null as Score|null,
 locationResult:null as {player_position:Position;true_position:Position;inside:boolean;capital_position:Position;boundary:CountryGeometry}|null,
 tutorialAllowMap:true, tutorialAllowLayer:true, moveVersion:0,
 readCenter:null as (()=>Position|null)|null, fitResult:null as (()=>void)|null
})
export function setCenterReader(reader: (()=>Position|null)|null){space.readCenter=reader?markRaw(reader):null}

export function setResultFitter(fn:(()=>void)|null){space.fitResult=fn?markRaw(fn):null}
