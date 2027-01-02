import type {Position} from '../types'
export function resultBounds(a:Position,b:Position):[[number,number],[number,number]]{
 const bl=a.longitude+((b.longitude-a.longitude+540)%360-180)
 // MapLibre's Mercator camera has a finite latitude range.
 const clamp=(n:number)=>Math.max(-85.051129,Math.min(85.051129,n))
 return [[Math.min(a.longitude,bl),clamp(Math.min(a.latitude,b.latitude))],[Math.max(a.longitude,bl),clamp(Math.max(a.latitude,b.latitude))]]
}
export function resultPadding(w:number,h:number){
 return {top:Math.min(140,Math.round(h*.20)),left:Math.min(50,Math.round(w*.13)),right:w<=760?50:Math.min(285,Math.round(w*.25)),bottom:Math.round(h*(w<=760?.56:.49))}
}
