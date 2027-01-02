import data from '../data/capitalQuestions.json' with {type:'json'}
import type {Position} from '../types'
export interface CapitalQuestion extends Position {
 id:string; country:string; city:string; mapCode:string; continent:string; source:string; coordinateSource:string; note?:string; administrativeSource?:string
}
// Whitelist of 193 UN members + 2 observers, named against the MFA's country index; no inference
// from map boundaries, ISO territories, or the country labels of a map provider.
export const capitalQuestions:readonly CapitalQuestion[]=data
export const countryMapCodes=[...new Set(capitalQuestions.map(q=>q.mapCode))]
/** A fresh shuffled deck each visit; exhaust the catalogue before reuse.
 *  A new shuffle cannot immediately repeat the last question. */
export function createCapitalDeck(random:()=>number=Math.random){
 let pool:CapitalQuestion[]=[],last=''
 return {next():CapitalQuestion{
  if(!pool.length){
   pool=[...capitalQuestions]
   for(let i=pool.length-1;i>0;i--){const j=Math.floor(random()*(i+1));[pool[i],pool[j]]=[pool[j],pool[i]]}
   if(pool.length>1&&pool[pool.length-1].id===last){[pool[0],pool[pool.length-1]]=[pool[pool.length-1],pool[0]]}
  }
  const q=pool.pop()!;last=q.id;return q
 }}
}
export function distanceKm(a:Position,b:Position){
 const rad=Math.PI/180
 const dLat=(b.latitude-a.latitude)*rad,dLon=(b.longitude-a.longitude)*rad
 const h=Math.sin(dLat/2)**2+Math.cos(a.latitude*rad)*Math.cos(b.latitude*rad)*Math.sin(dLon/2)**2
 return 6371.0088*2*Math.asin(Math.sqrt(Math.max(0,Math.min(1,h))))
}
