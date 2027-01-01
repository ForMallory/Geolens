"""Real 15x15 km coarse public DSM, 167x167 approximate 90m output.
Never reconstructs imagery, rooftops or maps of an entire country."""
import argparse,json,math,time,hashlib,os
from pathlib import Path
import numpy as np
import rasterio
from rasterio.crs import CRS
from rasterio.transform import from_origin
from rasterio.warp import reproject,Resampling,transform_bounds
import dem_pilot as base
P=Path(__file__).resolve().parents[1]
OUT=P/os.environ.get('GEOLENS_OUTPUT','results/pilot')
base.CACHE=Path(os.environ.get('DEM_CACHE_DIR',str(P/'dem_cache')));base.CACHE.mkdir(parents=True,exist_ok=True)
def run(r):
 d=OUT/r['group_id'];d.mkdir(parents=True,exist_ok=True)
 meta=d/'terrain_15km.json';npz=d/'terrain_15km.npz'
 if meta.exists() and npz.exists():
  m=json.loads(meta.read_text())
  if m.get('status')=='modelled_from_public_dem' and m.get('extent_m')==15000:return m
 start=time.perf_counter();extent=15000;n=math.ceil(extent/90);spacing=extent/n
 lat,lon=float(r['latitude']),float(r['longitude'])
 crs=CRS.from_proj4(f'+proj=aeqd +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=m +no_defs')
 w,s,e,north=transform_bounds(crs,CRS.from_epsg(4326),-extent/2,-extent/2,extent/2,extent/2,densify_pts=21)
 if w>e:raise ValueError('cross-dateline crop requires separate handling')
 tr=from_origin(-extent/2,extent/2,spacing,spacing)
 out=np.full((n,n),np.nan,np.float32);sources=[];fail=[]
 for a in range(math.floor(s),math.floor(north)+1):
  for b in range(math.floor(w),math.floor(e)+1):
   # Prefer already cached 30m tiles, otherwise get 90m tiles. In both cases
   # output is downsampled to approx 90m, not individual-building geometry.
   url30=base.tileurl(a,b,30);url90=base.tileurl(a,b,90)
   urls=[url30,url90] if (base.CACHE/url30.rsplit('/',1)[-1]).exists() else [url90]
   for url in urls:
    try:
     if os.environ.get('DEM_OFFLINE_ONLY')=='1':
      path=base.CACHE/url.rsplit('/',1)[-1]
      if not path.exists():raise FileNotFoundError('tile not cached')
     else:path=base.fetch(url)
     part=np.full_like(out,np.nan)
     with rasterio.open(path) as src:
      reproject(rasterio.band(src,1),part,src_transform=src.transform,src_crs=src.crs,src_nodata=src.nodata,dst_crs=crs,dst_transform=tr,dst_nodata=np.nan,resampling=Resampling.average)
     valid=np.isfinite(part);out[valid]=part[valid]
     sources.append({'url':url,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'source_resolution_m':30 if url==url30 else 90,'valid_pixels':int(valid.sum())})
     break
    except Exception as exc:fail.append({'url':url,'error':str(exc)[:180]})
 valid=np.isfinite(out);fraction=float(valid.mean())
 info={'group_id':r['group_id'],'source':'Copernicus public DSM, coarse 15 km crop','source_terms':'https://registry.opendata.aws/copernicus-dem/','extent_m':extent,'grid_spacing_m':spacing,'width':n,'height':n,'height_format':'float32_m_with_valid_mask','valid_fraction':fraction,'horizontal_source_res_m':max((x['source_resolution_m'] for x in sources),default=None),'source_resolutions_m':sorted({x['source_resolution_m'] for x in sources}),'sources':sources,'failed_sources':fail,'elapsed_s':time.perf_counter()-start,'geotag_unverified':True,'review_required':fraction<.98,'no_labels_no_coordinates_before_answer':True}
 if fraction>=.9:
  np.savez_compressed(npz,height_m=out,valid=valid,spacing_m=np.float32(spacing))
  info.update(status='modelled_from_public_dem',min_m=float(np.nanmin(out)),max_m=float(np.nanmax(out)))
 else:info.update(status='insufficient_public_coverage_or_fetch_failed')
 meta.write_text(json.dumps(info,ensure_ascii=False,indent=2))
 return info
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--limit',type=int);args=parser.parse_args()
 rows=[json.loads(s) for s in (P/'data'/os.environ.get('GEOLENS_MANIFEST','pilot25.jsonl')).read_text().splitlines()]
 rows=[r for r in rows if r.get('role')!='reference_candidate']
 if args.limit:rows=rows[:args.limit]
 failed=[]
 for r in rows:
  try:
   m=run(r);print(r['group_id'],m['status'],m['valid_fraction'],flush=True)
   if m['status']!='modelled_from_public_dem':failed.append(r['group_id'])
  except Exception as e:print(r['group_id'],repr(e),flush=True);failed.append(r['group_id'])
 print('regional terrain unavailable',failed,flush=True)
 raise SystemExit(bool(failed))
