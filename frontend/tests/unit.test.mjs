import test from 'node:test'
import assert from 'node:assert/strict'
import {contains,hits,clamp} from '../src/composables/geometry.ts'
test('pixel coordinates use bbox geometry and polygon point-inclusion',()=>{
  const g={target_id:'box',geometry_type:'bbox',bbox:[20,30,90,100]}
  assert.equal(contains([20,30],g),true)
  assert.equal(contains([19,30],g),false)
  const tri={target_id:'tri',geometry_type:'polygon',bbox:[0,0,10,10],polygon:[[0,0],[10,0],[0,10]]}
  assert.equal(contains([2,2],tri),true)
  assert.equal(contains([9,9],tri),false)
})
test('overlapping targets prefer smaller geometry',()=>{
  let targets=[{target_id:'wide',bbox:[0,0,100,100],geometry_type:'bbox'},{target_id:'small',bbox:[10,10,20,20],geometry_type:'bbox'}]
  assert.deepEqual(hits([15,15],targets).map(t=>t.target_id),['small','wide'])
  assert.equal(clamp(8,1,7),7)
})
test('asset path prefix exactly once under production subpath',async()=>{
 globalThis.location={pathname:'/geolens/'}
 const {assetUrl}=await import('../src/api/client.ts?subpath')
 assert.equal(assetUrl('/api/v1/tutorial'),'/geolens/api/v1/tutorial')
 assert.equal(assetUrl('/geolens/api/v1/maps/assets/world.geojson'),'/geolens/api/v1/maps/assets/world.geojson')
 assert.equal(assetUrl('/geolens/api/v1/sessions/id/assets/img.webp'),'/geolens/api/v1/sessions/id/assets/img.webp')
})
test('root deployment asset path correct',async()=>{
 globalThis.location={pathname:'/'}
 const {assetUrl}=await import('../src/api/client.ts?root')
 assert.equal(assetUrl('/api/v1/tutorial'),'/api/v1/tutorial')
 assert.equal(assetUrl('https://example.test/sample.webp'),'https://example.test/sample.webp')
 assert.equal(assetUrl('blob:foo'),'blob:foo')
})
