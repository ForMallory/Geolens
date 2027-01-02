export type MapMode='satellite'|'administrative'|'climate'
export const MAP_MODES:readonly {id:MapMode;label:string}[]=[{id:'satellite',label:'卫星图原图'},{id:'administrative',label:'卫星图 + 行政区'},{id:'climate',label:'全球气候图'}]
/** Mode switching is deliberately visibility-only: no camera operations. */
export function mapVisibility(mode:MapMode,online:boolean,climateReady:boolean,adminError:boolean){
 const climate=mode==='climate'&&climateReady
 return {fallback:!climate,satellite:!climate&&online,admin:mode==='administrative'&&!adminError,climate}
}
export function gameMapRoute(path:string){return path==='/play'||path==='/tutorial'}

export function nextMapMode(current:MapMode,climateAvailable=true,administrativeAvailable=true):MapMode {
 const modes=MAP_MODES.filter(x=>(climateAvailable||x.id!=='climate')&&(administrativeAvailable||x.id!=='administrative'))
 const i=modes.findIndex(x=>x.id===current);return modes[(i+1)%modes.length].id
}
