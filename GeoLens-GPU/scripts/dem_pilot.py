"""Public Copernicus DEM local-only pilot. No simulated elevations or global outlines."""
from __future__ import annotations
import argparse,json,math,time,hashlib,os,urllib.request
from pathlib import Path
import numpy as np
import rasterio
from rasterio.crs import CRS
from rasterio.transform import from_origin
from rasterio.warp import reproject,Resampling,transform_bounds
P=Path(__file__).resolve().parents[1]
CACHE=P/'dem_cache';CACHE.mkdir(exist_ok=True)
OUT=P/os.environ.get('GEOLENS_OUTPUT','results')
def tileurl(lat,lon,res):
 code=10 if res==30 else 30
 ns=f"{'N' if lat>=0 else 'S'}{abs(lat):02d}";ew=f"{'E' if lon>=0 else 'W'}{abs(lon):03d}"
 stem=f"Copernicus_DSM_COG_{code}_{ns}_00_{ew}_00_DEM"
 return f"https://copernicus-dem-{res}m.s3.amazonaws.com/{stem}/{stem}.tif"
def fetch(url):
 dest=CACHE/url.rsplit('/',1)[-1]
 if not dest.is_file():
  tmp=dest.with_suffix('.part')
  try:
   with urllib.request.urlopen(url,timeout=45) as r, tmp.open('wb') as f:
    while b:=r.read(1024*1024):f.write(b)
   if tmp.stat().st_size<1024:raise ValueError('short GeoTIFF')
   tmp.replace(dest)
  finally:tmp.unlink(missing_ok=True)
 return dest
def run(row):
 qid=row['group_id'];o=OUT/qid;o.mkdir(parents=True,exist_ok=True);meta=o/'terrain.json'
 if meta.exists():
  prev=json.loads(meta.read_text())
  if prev.get('status')=='modelled_from_public_dem':return prev
 start=time.perf_counter();lat=float(row['latitude']);lon=float(row['longitude'])
 extent=5000 if row['category']=='mountain' else 3000
 # Azimuthal equidistant centered at the *provisional* public geotag.
 crs=CRS.from_proj4(f'+proj=aeqd +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=m +no_defs')
 bounds=transform_bounds(crs,CRS.from_epsg(4326),-extent/2,-extent/2,extent/2,extent/2,densify_pts=21)
 west,south,east,north=bounds
 tiles=[]
 if west>east:raise ValueError('cross-dateline crop requires explicit split')
 for a in range(math.floor(south),math.floor(north)+1):
  for b in range(math.floor(west),math.floor(east)+1):
   if -90<=a<90 and -180<=b<180:tiles.append((a,b))
 failure=[]
 for res in [30,90]:
  n=max(2,math.ceil(extent/res));spacing=extent/n
  tr=from_origin(-extent/2,extent/2,spacing,spacing);out=np.full((n,n),np.nan,dtype=np.float32);used=[]
  for a,b in tiles:
   url=tileurl(a,b,res)
   try:
    path=fetch(url)
    part=np.full((n,n),np.nan,dtype=np.float32)
    with rasterio.open(path) as ds:
     reproject(rasterio.band(ds,1),part,src_transform=ds.transform,src_crs=ds.crs,src_nodata=ds.nodata,dst_crs=crs,dst_transform=tr,dst_nodata=np.nan,resampling=Resampling.bilinear)
    valid=np.isfinite(part);out[valid]=part[valid];used.append({'url':url,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'valid_pixels':int(valid.sum())})
   except Exception as e:failure.append({'url':url,'error':str(e)[:220]})
  valid=np.isfinite(out);coverage=float(valid.mean())
  if coverage>=0.9 or (res==90 and coverage>0):
   # Signed float32 meters, explicit valid mask. This intermediate must be adapted
   # to the game's future local-only signed/offset elevation contract.
   np.savez_compressed(o/'terrain_local.npz',height_m=out,valid=valid,spacing_m=np.float32(spacing))
   d={'group_id':qid,'status':'modelled_from_public_dem','source':'Copernicus DEM GLO-'+str(res)+' public DSM','source_terms':'https://registry.opendata.aws/copernicus-dem/','extent_m':extent,'horizontal_source_res_m':res,'grid_spacing_m':spacing,'width':n,'height':n,'height_format':'float32_m_with_valid_mask','valid_fraction':coverage,'min_m':float(np.nanmin(out)),'max_m':float(np.nanmax(out)),'sources':used,'failed_sources':failure,'elapsed_s':time.perf_counter()-start,'geotag_unverified':True,'review_required':coverage<.98}
   meta.write_text(json.dumps(d,ensure_ascii=False,indent=2));return d
 d={'group_id':qid,'status':'no_public_coverage_or_fetch_failed','failed_sources':failure,'elapsed_s':time.perf_counter()-start,'geotag_unverified':True}
 meta.write_text(json.dumps(d,ensure_ascii=False,indent=2));return d
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--group');a.add_argument('--limit',type=int);args=a.parse_args()
 rows=[json.loads(s) for s in (P/'data'/os.environ.get('GEOLENS_MANIFEST','pilot25.jsonl')).read_text().splitlines()]
 rows=[r for r in rows if r.get('role','question_candidate')!='reference_candidate']
 if args.group:rows=[r for r in rows if r['group_id']==args.group]
 if args.limit:rows=rows[:args.limit]
 for r in rows:
  try:d=run(r);print(json.dumps({k:v for k,v in d.items() if k not in ['sources','failed_sources']},ensure_ascii=False),flush=True)
  except Exception as e:print(json.dumps({'group_id':r['group_id'],'status':'error','error':repr(e)},ensure_ascii=False),flush=True)
