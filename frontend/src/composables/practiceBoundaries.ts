import boundaryIndex from '../data/practiceBoundaryIndex.json' with {type:'json'}
import type {Position} from '../types'

type Ring=number[][]
export type CountryGeometry={type:'MultiPolygon';coordinates:Ring[][]}
export type BoundaryVerdict={inside:boolean;distance:number;nearest:Position}
export type BoundaryCollection={type:'FeatureCollection';features:{type:'Feature';properties:{id:string};geometry:CountryGeometry}[]}
export const countryBoundaryIndex:Readonly<Record<string,string>>=boundaryIndex
const RAD=Math.PI/180,EARTH_KM=6371.0088

// Natural Earth country polygons are cut at the antimeridian. Rings retain
// original vertices and holes; evaluate in the source lon/lat coordinate space.
function ringRelation(x:number,y:number,ring:Ring):number{
 let inside=false
 for(let i=0,j=ring.length-1;i<ring.length;j=i++){
  const [ax,ay]=ring[j],[bx,by]=ring[i],dx=bx-ax,dy=by-ay
  if(dx!==0||dy!==0){
   const dot=(x-ax)*dx+(y-ay)*dy
   if(dot>=-1e-12&&dot<=dx*dx+dy*dy+1e-12&&Math.abs((x-ax)*dy-(y-ay)*dx)<=1e-9*Math.hypot(dx,dy))return 0
  }else if(Math.abs(x-ax)<1e-9&&Math.abs(y-ay)<1e-9)return 0
  if((ay>y)!==(by>y)&&x<(bx-ax)*(y-ay)/(by-ay)+ax)inside=!inside
 }
 return inside?1:-1
}
export function containsPosition(g:CountryGeometry,p:Position):boolean{
 const x=((p.longitude+180)%360+360)%360-180,y=p.latitude
 // ±180 are the same meridian; check both representations on that edge.
 const candidates=Math.abs(x+180)<1e-9?[x,180]:[x]
 return candidates.some(lon=>g.coordinates.some(poly=>{
  const outer=ringRelation(lon,y,poly[0]);if(outer<0)return false;if(outer===0)return true
  for(let i=1;i<poly.length;i++){const hole=ringRelation(lon,y,poly[i]);if(hole===0)return true;if(hole===1)return false}
  return true
 }))
}
type Vec=[number,number,number]
const dot=(a:Vec,b:Vec)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2]
const cross=(a:Vec,b:Vec):Vec=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
const norm=(a:Vec)=>Math.hypot(...a)
const scale=(a:Vec,k:number):Vec=>[a[0]*k,a[1]*k,a[2]*k]
function vector(lon:number,lat:number):Vec{const l=lon*RAD,t=lat*RAD,c=Math.cos(t);return [c*Math.cos(l),c*Math.sin(l),Math.sin(t)]}
function point(v:Vec):Position{return {longitude:Math.atan2(v[1],v[0])/RAD,latitude:Math.atan2(v[2],Math.hypot(v[0],v[1]))/RAD}}
export function assessBoundary(g:CountryGeometry,guess:Position):BoundaryVerdict{
 if(!g.coordinates.length)throw Error('缺少目标国家边界')
 if(containsPosition(g,guess))return {inside:true,distance:0,nearest:guess}
 const p=vector(guess.longitude,guess.latitude)
 let best:Vec|null=null,bestDot=-Infinity
 function consider(q:Vec){const d=dot(p,q);if(d>bestDot){bestDot=d;best=q}}
 // Nearest point on each minor great-circle segment. Compare endpoints as
 // well as an orthogonal projection that falls within the actual segment.
 for(const poly of g.coordinates)for(const ring of poly){
  if(!ring.length)continue
  let a=vector(ring[0][0],ring[0][1]);consider(a)
  for(let j=1;j<ring.length;j++){
   const b=vector(ring[j][0],ring[j][1]);consider(b)
   const n=cross(a,b),length=norm(n)
   if(length>1e-12){
    const nh=scale(n,1/length),d=dot(p,nh)
    const projected:Vec=[p[0]-d*nh[0],p[1]-d*nh[1],p[2]-d*nh[2]]
    const m=norm(projected)
    if(m>1e-12){
     const q=scale(projected,1/m)
     const angle=Math.atan2(length,dot(a,b))
     const along=Math.atan2(dot(cross(a,q),nh),dot(a,q))
     if(along>=-1e-10&&along<=angle+1e-10)consider(q)
    }
   }
   a=b
  }
 }
 if(!best)throw Error('目标国家没有可用边界')
 // atan2 is stable near zero and at antipodal points.
 const q:Vec=best
 return {inside:false,distance:EARTH_KM*Math.atan2(norm(cross(p,q)),dot(p,q)),nearest:point(q)}
}
