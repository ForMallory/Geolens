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
test('V3 clue reward is stripped from drafts and shown only with verified gate',async()=>{
 const {clueText,uniqueReward,UNIQUE_REWARD}=await import('../src/composables/evidenceText.ts')
 const base={description:'实际视觉线索',game_hint:'观测线索 '+UNIQUE_REWARD,unique_marker_verified:false}
 assert.equal(clueText(base),'观测线索')
 assert.equal(uniqueReward(base),'')
 assert.equal(uniqueReward({...base,unique_marker_verified:true}),UNIQUE_REWARD)
 assert.equal(uniqueReward({...base,unique_marker_verified:'true'}),'')
})
test('V3 references distinguish missing and verified geometry without coercing values',async()=>{
 const {matchState,matchStatusText,unavailableMatchText,formatMetric}=await import('../src/composables/evidenceText.ts')
 const match={reference_image:{url:'/crop'},similarity_score:0.71,matches:[[0,0]],geometric_verification:false}
 assert.equal(matchState(match),'visual')
 assert.equal(matchState({...match,geometric_verification:'true'}),'visual')
 assert.equal(matchState({...match,geometric_verification:true}),'geometry')
 assert.equal(matchState({...match,reference_image:null,similarity_score:null}),'none')
 assert.match(matchStatusText(match),/不绘制连线/)
 assert.match(unavailableMatchText('too_small_for_feature_crop'),/过小/)
 assert.equal(formatMetric(null),'—')
 assert.equal(formatMetric(0),'0.000')
})

test('V3 clue distinguishes model text, editorial completion, and low-information fallback',async()=>{
 const {clueProvenance}=await import('../src/composables/evidenceText.ts')
 assert.match(clueProvenance({text_source:'curated_evidence',game_hint:'石质拱券'}),/非模型生成/)
 assert.match(clueProvenance({text_source:'vlm_visual_draft',game_hint:'石质拱券'}),/模型生成/)
 assert.match(clueProvenance({text_source:'vlm_visual_draft',game_hint:'该特征缺乏可靠的地理辨识信息'}),/保守提示/)
 assert.match(clueProvenance({text_source:'deterministic_evidence_template',game_hint:'图像纹理'}),/保守模板/)
 assert.equal(clueProvenance({description:'旧版'}),'')
})

test('public map profile does not enable legacy or unreviewed overlays',async()=>{
 const {resolveMapSources}=await import('../src/composables/mapSources.ts')
 const c={map_profile:'official',status:'official_pending',layers:{boundary:'/legacy',admin1:'/legacy',country_labels:'/legacy'},attribution:'legacy'}
 const options={overlay:'https://example.test/{z}/{x}/{y}.png',overlayCredit:'legacy'}
 assert.equal(resolveMapSources(c,options).overlayAvailable,false)
 const layers=Object.fromEntries(['boundary','admin1','country_labels','maritime','island_labels'].map(n=>[n,'/geolens/api/v1/maps/official-overlay/'+n]))
 const v={...c,status:'official_vectors_configured',map_review_number:'test-only metadata',layers}
 assert.equal(resolveMapSources(v,options).vectorLayers,true)
 assert.equal(resolveMapSources({...v,map_review_number:undefined},options).overlayAvailable,false)
})

test('local cnmaps preview permits country-only layers but never in official mode',async()=>{
 const {resolveMapSources}=await import('../src/composables/mapSources.ts')
 const layers=Object.fromEntries(['boundary','country_labels','maritime'].map(n=>[n,'/api/v1/maps/cnmaps-preview/'+n+'.geojson.gz']))
 const c={map_profile:'local',status:'cnmaps_local_preview',layers,attribution:'unreviewed'}
 assert.equal(resolveMapSources(c,{}).overlayAvailable,true)
 assert.equal(resolveMapSources(c,{}).vectorLayers,true)
 assert.equal(resolveMapSources({...c,map_profile:'official'},{}).overlayAvailable,false)
})

test('official imagery annotation is accepted only beside configured official boundary tiles',async()=>{
 const {resolveMapSources}=await import('../src/composables/mapSources.ts')
 const boundary='https://t0.tianditu.gov.cn/ibo_w/wmts?LAYER=ibo&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}'
 const labels='https://t0.tianditu.gov.cn/cia_w/wmts?LAYER=cia&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}'
 const config={status:'official_configured',map_profile:'official',map_review_number:'test fixture',layers:{administrative_raster:boundary,administrative_labels_raster:labels}}
 assert.equal(resolveMapSources(config,{}).overlayLabelsRaster,labels)
 assert.equal(resolveMapSources({...config,map_review_number:undefined},{}).overlayLabelsRaster,undefined)
 assert.equal(resolveMapSources({...config,status:'official_pending'},{}).overlayLabelsRaster,undefined)
 assert.equal(resolveMapSources({...config,layers:{...config.layers,administrative_labels_raster:'https://example.test/{z}/{x}/{y}.png'}},{}).overlayLabelsRaster,undefined)
 assert.equal(resolveMapSources({...config,layers:{administrative_labels_raster:labels}},{}).overlayLabelsRaster,undefined)
})

test('tile cache is bounded by source and screen size and respects provider expiration',async()=>{
 const {mapCacheOptions}=await import('../src/composables/mapSources.ts')
 const small=mapCacheOptions(390,844),large=mapCacheOptions(1440,900)
 assert.equal(small.maxTileCacheZoomLevels,8)
 assert.equal(small.maxTileCacheSize,128)
 assert.equal(large.maxTileCacheZoomLevels,10)
 assert.equal(large.maxTileCacheSize,256)
 for(const opts of [small,large]){
  assert.equal(opts.refreshExpiredTiles,true)
  assert.equal(opts.cancelPendingTileRequestsWhileZooming,true)
 }
})
test('official shared cache uses only fixed same-origin original tile routes',async()=>{
 const {resolveMapSources}=await import('../src/composables/mapSources.ts')
 const boundary='/geolens/api/v1/maps/tdt-tiles/ibo/{z}/{x}/{y}.png'
 const labels='/geolens/api/v1/maps/tdt-tiles/cia/{z}/{x}/{y}.png'
 const c={status:'official_cached_configured',map_profile:'official',map_review_number:'fixture',layers:{administrative_raster:boundary,administrative_labels_raster:labels}}
 const r=resolveMapSources(c,{})
 assert.equal(r.overlayRaster,boundary)
 assert.equal(r.overlayLabelsRaster,labels)
 assert.equal(r.overlayAvailable,true)
 assert.equal(resolveMapSources({...c,map_review_number:undefined},{}).overlayAvailable,false)
 assert.equal(resolveMapSources({...c,layers:{...c.layers,administrative_raster:'https://evil.test'+boundary}},{}).overlayAvailable,false)
 assert.equal(resolveMapSources({...c,layers:{...c.layers,administrative_raster:'/'+boundary}},{}).overlayAvailable,false)
})

test('official overlay limits tile requests independently of high-resolution satellite camera',async()=>{
 const {officialOverlayVisibility,MAX_MAP_ZOOM,resolveMapSources}=await import('../src/composables/mapSources.ts')
 assert.deepEqual(officialOverlayVisibility(4.5),{boundary:true,labels:true})
 assert.deepEqual(officialOverlayVisibility(5),{boundary:false,labels:false})
 assert.deepEqual(officialOverlayVisibility(6),{boundary:false,labels:false})
 assert.deepEqual(officialOverlayVisibility(8),{boundary:false,labels:false})
 assert.equal(MAX_MAP_ZOOM,13)
 const c={status:'official_cached_configured',map_profile:'official',map_review_number:'fixture',layers:{administrative_raster:'/api/v1/maps/tdt-tiles/ibo/{z}/{x}/{y}.png',administrative_labels_raster:'/api/v1/maps/tdt-tiles/cia/{z}/{x}/{y}.png'}}
 const r=resolveMapSources(c,{})
 assert.equal(r.overlayMaxZoom,5)
 assert.equal(r.overlayLabelMaxZoom,4)
 assert.equal(r.imageryMaxZoom,14)
})

test('official administrative camera locks to country overview without affecting other modes',async()=>{
 const {modeMaxZoom,MAX_OFFICIAL_BOUNDARY_TILE_ZOOM,MAX_OFFICIAL_LABEL_TILE_ZOOM}=await import('../src/composables/mapSources.ts')
 assert.equal(modeMaxZoom('administrative',true),4)
 assert.equal(modeMaxZoom('administrative',false),13)
 assert.equal(modeMaxZoom('satellite',true),13)
 assert.equal(modeMaxZoom('climate',true),13)
 const tileCount=max=>(4**(max+1)-1)/3
 assert.equal(tileCount(MAX_OFFICIAL_BOUNDARY_TILE_ZOOM)+tileCount(MAX_OFFICIAL_LABEL_TILE_ZOOM),1706)
})

test('operator-declared cnmaps public vectors opt in without pretending official review or applying raster zoom cap',async()=>{
 const {resolveMapSources,modeMaxZoom}=await import('../src/composables/mapSources.ts')
 const layers=Object.fromEntries(['boundary','country_labels','maritime'].map(n=>[n,'/geolens/api/v1/maps/cnmaps-operator/'+n+'.geojson.gz']))
 const c={map_profile:'official',status:'operator_vectors_configured',layers,attribution:'cnmaps-data reference'}
 const r=resolveMapSources(c,{})
 assert.equal(r.vectorLayers,true)
 assert.equal(r.overlayAvailable,true)
 assert.equal(r.overlayApproved,false)
 assert.equal(r.overlayCredit,c.attribution)
 assert.equal(modeMaxZoom('administrative',r.officialRaster),13)
 assert.equal(resolveMapSources({...c,status:'official_pending'},{}).overlayAvailable,false)
 assert.equal(resolveMapSources({...c,layers:{...layers,boundary:'/unrelated'}},{}).overlayAvailable,false)
})
