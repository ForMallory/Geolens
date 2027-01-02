import type {MapConfig} from '../types'

// User deliberately chose urban-group texture, not roof-level imagery.
// EOX's public non-commercial Sentinel-2 RGB WMTS has ~10m source pixels.
// Service terms: https://cloudless.eox.at/license-non-commercial
export const EOX_URL='https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2025_3857/default/GoogleMapsCompatible/{z}/{y}/{x}.jpg'
export const EOX_CREDIT='EOxCloudless https://cloudless.eox.at by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2025)'
export const MAX_SATELLITE_TILE_ZOOM=14
export const MAX_OFFICIAL_BOUNDARY_TILE_ZOOM=5
export const MAX_OFFICIAL_ADMIN_VIEW_ZOOM=4 // 256px source Z5 on MapLibre 512px camera
export const MAX_OFFICIAL_LABEL_TILE_ZOOM=4
export const MAX_OFFICIAL_LABEL_VIEW_ZOOM=5
export const MAX_MAP_ZOOM=13 // MapLibre 512 CSS tile convention vs 256px WMTS tiles
export type SourceOptions={
 imagery?:string; imageryMaxZoom?:string; imageryCredit?:string; imageryNativeResolution?:string
 overlay?:string; overlayMaxZoom?:string; overlayCredit?:string
}
function zoom(value:string|undefined,fallback:number){const n=Number(value);return value&&Number.isInteger(n)&&n>=0&&n<=MAX_SATELLITE_TILE_ZOOM?n:fallback}
function validURL(value:string|undefined){return !!value&&/^https:\/\//i.test(value)&&['{z}','{x}','{y}'].every(t=>value.includes(t))}
export function resolveMapSources(c:MapConfig,options:SourceOptions){
 // Require source native resolution, not just overscaled zoom. This validates
 // the operator's declaration, NOT legal/map-review compliance.
 const resolution=Number(options.imageryNativeResolution)
 const custom=validURL(options.imagery)&&!!options.imageryCredit&&Number.isFinite(resolution)&&resolution>=10&&options.imageryMaxZoom!==undefined&&Number.isInteger(Number(options.imageryMaxZoom))&&Number(options.imageryMaxZoom)>=0&&Number(options.imageryMaxZoom)<=MAX_SATELLITE_TILE_ZOOM
 // A public deployment must not read a stale Vite overlay variable or
 // a bundled Natural Earth vector. Trust only the runtime's configured
 // national-platform service and its operator-supplied review number.
 const publicProfile=c.map_profile==='official'
 const tdt=c.layers.administrative_raster
 const runtimeOfficial=publicProfile&&c.status==='official_configured'&&!!c.map_review_number&&validURL(tdt)&&/^https:\/\/t[0-7]\.tianditu\.gov\.cn\/ibo_w\/wmts\?/i.test(tdt!)
 const labels=c.layers.administrative_labels_raster
 const runtimeLabels=runtimeOfficial&&validURL(labels)&&/^https:\/\/t[0-7]\.tianditu\.gov\.cn\/cia_w\/wmts\?/i.test(labels!)
 const cachedOfficial=publicProfile&&c.status==='official_cached_configured'&&!!c.map_review_number&&typeof tdt==='string'&&/^\/(?:[a-zA-Z0-9_-]+\/)*api\/v1\/maps\/tdt-tiles\/ibo\/\{z\}\/\{x\}\/\{y\}\.png$/.test(tdt)
 const cachedLabels=cachedOfficial&&typeof labels==='string'&&/^\/(?:[a-zA-Z0-9_-]+\/)*api\/v1\/maps\/tdt-tiles\/cia\/\{z\}\/\{x\}\/\{y\}\.png$/.test(labels)
 const officialRaster=runtimeOfficial||cachedOfficial
 const official=!publicProfile&&validURL(options.overlay)&&!!options.overlayCredit
 const approvedLocalVectors=publicProfile&&c.status==='official_vectors_configured'&&!!c.map_review_number&&['boundary','admin1','country_labels','maritime','island_labels'].every(name=>{const value=c.layers[name as keyof MapConfig['layers']];return typeof value==='string'&&value.endsWith('/api/v1/maps/official-overlay/'+name)})
 const cnmapsPreview=!publicProfile&&c.status==='cnmaps_local_preview'&&['boundary','country_labels','maritime'].every(name=>{const value=c.layers[name as keyof MapConfig['layers']];return typeof value==='string'&&value.endsWith('/api/v1/maps/cnmaps-preview/'+name+'.geojson.gz')})
 const operatorVectors=publicProfile&&c.status==='operator_vectors_configured'&&['boundary','country_labels','maritime'].every(name=>{const value=c.layers[name as keyof MapConfig['layers']];return typeof value==='string'&&value.endsWith('/api/v1/maps/cnmaps-operator/'+name+'.geojson.gz')})
 const approvedVectors=!publicProfile&&c.status==='authorized'&&!!c.layers.boundary&&!!c.layers.admin1&&!!c.layers.country_labels&&!!c.attribution
 const localVectors=!publicProfile&&['development_preview','public_domain_educational'].includes(c.status)&&!!c.layers.boundary&&!!c.layers.admin1&&!!c.layers.country_labels&&!!c.attribution
 return {
  imagery:custom?options.imagery!:EOX_URL,
  imageryMaxZoom:custom?zoom(options.imageryMaxZoom,MAX_SATELLITE_TILE_ZOOM):MAX_SATELLITE_TILE_ZOOM,
  imageryCredit:custom?options.imageryCredit!:EOX_CREDIT,
  imageryResolution:custom?resolution:10,
  imageryCustom:custom,
  imageryInvalid:!!options.imagery&&!custom,
  overlayRaster:officialRaster?tdt:official?options.overlay:undefined,
  overlayLabelsRaster:runtimeLabels||cachedLabels?labels:undefined,
  officialRaster:!!officialRaster,
  overlayMaxZoom:officialRaster?MAX_OFFICIAL_BOUNDARY_TILE_ZOOM:zoom(options.overlayMaxZoom,MAX_SATELLITE_TILE_ZOOM),
  overlayLabelMaxZoom:MAX_OFFICIAL_LABEL_TILE_ZOOM,
  overlayLabelViewMaxZoom:MAX_OFFICIAL_LABEL_VIEW_ZOOM,
  overlayCredit:officialRaster?'国家地理信息公共服务平台·天地图 · '+c.map_review_number:approvedLocalVectors?(c.attribution??'官方地理信息数据')+' · '+c.map_review_number:operatorVectors?(c.attribution??'cnmaps-data 社区矢量参考'):publicProfile?'官方行政区图层未配置':cnmapsPreview?(c.attribution??'cnmaps 本机候选图层'):official?options.overlayCredit!:(approvedVectors||localVectors)?c.attribution!:'Natural Earth · 国界开发占位（一级区划、国家名待授权接入）',
  overlayApproved:!!officialRaster||!!approvedLocalVectors||!!official||approvedVectors,
  overlayAvailable:!!operatorVectors||!!cnmapsPreview||!!officialRaster||!!approvedLocalVectors||!!official||approvedVectors||localVectors||(!publicProfile&&!!c.layers.boundary),
  vectorLayers:!!operatorVectors||!!cnmapsPreview||!!approvedLocalVectors||!!approvedVectors||!!localVectors,
  overlayInvalid:!publicProfile&&!!options.overlay&&!official
 }
}

// Keep previously viewed tiles in MapLibre's bounded, per-source memory cache.
// The browser's HTTP cache and provider expiration headers remain authoritative;
// never force immutable or offline storage of third-party tiles.
export function mapCacheOptions(width:number,height:number){
 const compact=Math.min(width,height)<600
 return {
  maxTileCacheZoomLevels:compact?8:10,
  maxTileCacheSize:compact?128:256,
  refreshExpiredTiles:true,
  cancelPendingTileRequestsWhileZooming:true
 }
}

// Independently cap the official raster layers. Never change the map camera
// or the source's original tiles in order to economize requests.
export function officialOverlayVisibility(zoom:number){
 return {boundary:zoom<MAX_OFFICIAL_BOUNDARY_TILE_ZOOM,labels:zoom<MAX_OFFICIAL_LABEL_VIEW_ZOOM}
}

// Keep the global satellite/climate camera ranges; the official administrative
// overview intentionally cannot zoom into street-scale imagery.
export function modeMaxZoom(mode:string,officialRaster:boolean){
 return mode==='administrative'&&officialRaster?MAX_OFFICIAL_ADMIN_VIEW_ZOOM:MAX_MAP_ZOOM
}
