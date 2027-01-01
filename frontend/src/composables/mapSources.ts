import type {MapConfig} from '../types'

// User deliberately chose urban-group texture, not roof-level imagery.
// EOX's public non-commercial Sentinel-2 RGB WMTS has ~10m source pixels.
// Service terms: https://cloudless.eox.at/license-non-commercial
export const EOX_URL='https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2025_3857/default/GoogleMapsCompatible/{z}/{y}/{x}.jpg'
export const EOX_CREDIT='EOxCloudless https://cloudless.eox.at by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2025)'
export const MAX_SATELLITE_TILE_ZOOM=14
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
 const official=validURL(options.overlay)&&!!options.overlayCredit
 const approvedVectors=c.status==='authorized'&&!!c.layers.boundary&&!!c.layers.admin1&&!!c.layers.country_labels&&!!c.attribution
 const localVectors=['development_preview','public_domain_educational'].includes(c.status)&&!!c.layers.boundary&&!!c.layers.admin1&&!!c.layers.country_labels&&!!c.attribution
 return {
  imagery:custom?options.imagery!:EOX_URL,
  imageryMaxZoom:custom?zoom(options.imageryMaxZoom,MAX_SATELLITE_TILE_ZOOM):MAX_SATELLITE_TILE_ZOOM,
  imageryCredit:custom?options.imageryCredit!:EOX_CREDIT,
  imageryResolution:custom?resolution:10,
  imageryCustom:custom,
  imageryInvalid:!!options.imagery&&!custom,
  overlayRaster:official?options.overlay:undefined,
  overlayMaxZoom:zoom(options.overlayMaxZoom,MAX_SATELLITE_TILE_ZOOM),
  overlayCredit:official?options.overlayCredit!:(approvedVectors||localVectors)?c.attribution!:'Natural Earth · 国界开发占位（一级区划、国家名待授权接入）',
  overlayApproved:!!official||approvedVectors,
  vectorLayers:!!approvedVectors||!!localVectors,
  overlayInvalid:!!options.overlay&&!official
 }
}
