import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {gunzipSync} from 'node:zlib'
import {capitalQuestions,distanceKm} from '../src/composables/capitalPractice.ts'
import {countryBoundaryIndex,containsPosition,assessBoundary} from '../src/composables/practiceBoundaries.ts'
const features=new Map()
for(const filename of new Set(Object.values(countryBoundaryIndex))){
 const data=JSON.parse(gunzipSync(readFileSync(new URL('../../storage/maps/'+filename,import.meta.url))))
 for(const f of data.features){assert.ok(!features.has(f.properties.id));features.set(f.properties.id,f.geometry)}
}
const p=(latitude,longitude)=>({latitude,longitude})
const verdict=(id,a)=>assessBoundary(features.get(id),a)
test('country geometry exact whitelist, all 195 have polygons, no dependency questions',()=>{
 assert.deepEqual([...features.keys()].sort(),capitalQuestions.map(x=>x.id).sort())
 assert.deepEqual(Object.keys(countryBoundaryIndex).sort(),[...features.keys()].sort())
 // The source groups Taiwan and the special administrative regions within
 // China; they never appear as independent question/geometry identifiers.
 for(const a of [p(39.9,116.4),p(25.04,121.56),p(22.3,114.17),p(22.19,113.54)])assert.equal(verdict('CN',a).distance,0)
 for(const q of capitalQuestions){
  const v=verdict(q.id,q)
  if(q.id==='NR'){assert.ok(v.distance<.25,'Generalised shoreline around Yaren reference');continue}
  assert.equal(v.inside,true,q.country+' '+q.city)
 }
})
test('Mexico country interior: zero, outside: distance to nearby border rather than capital',()=>{
 const a=p(25,-101),b=p(32.8,-117.02),inside=verdict('MX',a),outside=verdict('MX',b)
 assert.equal(inside.inside,true);assert.equal(inside.distance,0)
 assert.equal(outside.inside,false);assert.ok(outside.distance>25&&outside.distance<35)
 assert.ok(Math.abs(distanceKm(b,outside.nearest)-outside.distance)<1e-6)
 assert.ok(distanceKm(b,capitalQuestions.find(x=>x.id==='MX'))>outside.distance*10)
})
test('islands, enclaves, holes and antimeridian do not become bounding-box false positives',()=>{
 assert.equal(verdict('US',p(21.3,-157.85)).inside,true) // Hawaii
 assert.equal(verdict('ZA',p(-29.31,27.48)).inside,false) // Lesotho hole
 assert.equal(verdict('LS',p(-29.31,27.48)).inside,true)
 assert.equal(verdict('NR',p(-.53,166.93)).inside,true)
 const synthetic={type:'MultiPolygon',coordinates:[[[[179,-1],[180,-1],[180,1],[179,1],[179,-1]]],[[[-180,-1],[-179,-1],[-179,1],[-180,1],[-180,-1]]]]}
 assert.equal(containsPosition(synthetic,p(0,179.5)),true)
 assert.equal(containsPosition(synthetic,p(0,-179.5)),true)
 assert.equal(containsPosition(synthetic,p(0,180)),true)
 assert.equal(containsPosition(synthetic,p(0,0)),false)
 assert.ok(Math.abs(assessBoundary(synthetic,p(0,178)).distance-111.195)<.1)
})
test('boundary itself is included and segment projection measures perpendicular distance',()=>{
 const g={type:'MultiPolygon',coordinates:[[[[0,0],[2,0],[2,2],[0,2],[0,0]],[[.5,.5],[1.5,.5],[1.5,1.5],[.5,1.5],[.5,.5]]]]}
 assert.equal(assessBoundary(g,p(1,0)).distance,0)
 assert.equal(assessBoundary(g,p(.5,1)).distance,0)
 assert.equal(assessBoundary(g,p(1,1)).inside,false)
 const v=assessBoundary(g,p(-1,1))
 assert.equal(v.inside,false)
 assert.ok(Math.abs(v.distance-111.195)<.1)
 assert.ok(Math.abs(v.nearest.longitude-1)<1e-5&&Math.abs(v.nearest.latitude)<1e-5)
})
