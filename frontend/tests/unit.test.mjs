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

test('satellite and administrative providers require source metadata, with low-resolution default disclosed',async()=>{
 const {resolveMapSources}=await import('../src/composables/mapSources.ts')
 const config={status:'development_placeholder',layers:{boundary:'/world.geojson',terrain:'/terrain.png'},notice:'unreviewed'}
 const fallback=resolveMapSources(config,{imagery:'https://example.test/{z}/{x}/{y}.jpg',overlay:'https://example.test/{z}/{x}/{y}.png'})
 assert.equal(fallback.imageryCustom,false)
 assert.equal(fallback.imageryMaxZoom,14)
 assert.equal(fallback.imageryInvalid,true)
 assert.equal(fallback.overlayInvalid,true)
 assert.equal(fallback.overlayApproved,false)
 const custom=resolveMapSources(config,{imagery:'https://example.test/{z}/{x}/{y}.jpg',imageryMaxZoom:'14',imageryNativeResolution:'10',imageryCredit:'Authorized test provider',overlay:'https://example.test/{z}/{x}/{y}.png',overlayCredit:'Approved source'})
 assert.equal(custom.imageryMaxZoom,14)
 assert.equal(custom.imageryCredit,'Authorized test provider')
 assert.equal(custom.overlayRaster,'https://example.test/{z}/{x}/{y}.png')
 const overspec=resolveMapSources(config,{imagery:'https://example.test/{z}/{x}/{y}.jpg',imageryMaxZoom:'18',imageryNativeResolution:'0.3',imageryCredit:'Not safe for this preview'})
 assert.equal(overspec.imageryCustom,false)
 assert.equal(overspec.imageryResolution,10)
 const local=resolveMapSources({...config,status:'development_preview',layers:{...config.layers,admin1:'/admin1.geojson',country_labels:'/labels.geojson'},attribution:'Local preview only'}, {})
 assert.equal(local.vectorLayers,true)
 assert.equal(local.overlayApproved,false)
 const open=resolveMapSources({...config,status:"public_domain_educational",layers:{...config.layers,admin1:"/open_admin1.geojson.gz",country_labels:"/open_country_labels.geojson"},attribution:"Natural Earth public domain"},{})
 assert.equal(open.vectorLayers,true)
 assert.equal(open.overlayApproved,false)
 assert.equal(open.overlayCredit,"Natural Earth public domain")
})
