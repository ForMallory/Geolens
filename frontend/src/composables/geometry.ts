import type {Point,Geometry,Target} from '../types'
export const clamp=(v:number,min:number,max:number)=>Math.min(max,Math.max(min,v))
export const polygonContains=(p:Point,poly:Point[])=>{
 let inside=false;for(let i=0,j=poly.length-1;i<poly.length;j=i++){
  const [xi,yi]=poly[i], [xj,yj]=poly[j]
  if((yi>p[1])!==(yj>p[1])&&p[0]<(xj-xi)*(p[1]-yi)/(yj-yi)+xi)inside=!inside
 }
 return inside
}
export function contains(p:Point,t:Geometry){const [x0,y0,x1,y1]=t.bbox;if(p[0]<x0||p[0]>x1||p[1]<y0||p[1]>y1)return false;if(t.mask_runs?.length){const x=Math.floor(p[0]),y=Math.floor(p[1]);if(x<x0||y<y0||x>=x1||y>=y1)return false;const k=(y-y0)*(x1-x0)+x-x0;const runs=t.mask_runs;let lo=0,hi=runs.length/2-1;while(lo<=hi){const mid=(lo+hi)>>1,st=runs[mid*2],end=st+runs[mid*2+1];if(k<st)hi=mid-1;else if(k>=end)lo=mid+1;else return true}return false}if(t.polygon?.length)return polygonContains(p,t.polygon);if(t.polygons?.length)return t.polygons.some(poly=>polygonContains(p,poly));return true}
export function hits(p:Point,targets:Target[]){return targets.filter(t=>contains(p,t)).sort((a,b)=>{const area=(t:Target)=>t.area_pixels??(t.bbox[2]-t.bbox[0])*(t.bbox[3]-t.bbox[1]);return area(a)-area(b)||(b.priority??0)-(a.priority??0)})}
