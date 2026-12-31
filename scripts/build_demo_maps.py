"""Create development-only low-resolution world assets. No approved boundary claims.
Requires numpy Pillow pyshp. Data acquisition is explicit; local server never calls internet."""
from pathlib import Path
import argparse,csv,json,math,zipfile,urllib.request,io
import numpy as np
from PIL import Image
import shapefile
ROOT=Path(__file__).resolve().parents[1]
COUNTRIES="https://naturalearth.s3.amazonaws.com/110m_cultural/ne_110m_admin_0_countries.zip"
ROADS="https://naturalearth.s3.amazonaws.com/10m_cultural/ne_10m_roads.zip"
TOPO="https://coastwatch.pfeg.noaa.gov/erddap/griddap/etopo180.csv?altitude%5B(-85):60:(85)%5D%5B(-180):60:(180)%5D"
STOPS=[(-6000,'#112437'),(-1,'#24465b'),(0,'#3a584d'),(200,'#5c7655'),(500,'#8a916a'),(1000,'#a49a7b'),(2000,'#8e7771'),(3500,'#b7b5ad'),(5500,'#dededb')]
def read_archive(path,member):
    with zipfile.ZipFile(path) as z:
        return shapefile.Reader(shp=io.BytesIO(z.read(member+'.shp')),shx=io.BytesIO(z.read(member+'.shx')),dbf=io.BytesIO(z.read(member+'.dbf')))
def collection(features):
    return {"type":"FeatureCollection","features":features}
def write_json(path,val):
    path.write_text(json.dumps(val,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
def rdp(points,epsilon=.016):
    # Preserve road endpoints while reducing vertices, not country borders.
    if len(points)<3: return points
    a=np.array(points[0]); b=np.array(points[-1]); p=np.array(points)
    d=b-a
    t=np.clip((p-a)@d/max(float(d@d),1e-12),0,1)
    dist=np.linalg.norm(p-(a+t[:,None]*d),axis=1)
    i=int(np.argmax(dist))
    return rdp(points[:i+1],epsilon)[:-1]+rdp(points[i:],epsilon) if dist[i]>epsilon else [points[0],points[-1]]
def build(src,out):
    out.mkdir(parents=True,exist_ok=True)
    r=read_archive(src/'countries.zip','ne_110m_admin_0_countries')
    # Use supplied geometries without coordinate modification; no administrative labels.
    f=[{"type":"Feature","properties":{},"geometry":s.__geo_interface__} for s in r.iterShapes()]
    write_json(out/'world.geojson',collection(f))
    roads=[]
    rr=read_archive(src/'roads.zip','ne_10m_roads')
    for sr in rr.iterShapeRecords():
        rec=sr.record.as_dict(); typ=rec.get('type'); rank=int(rec.get('scalerank') or 10); length=rec.get('length_km') or 0
        if typ not in ('Major Highway','Secondary Highway','Beltway','Bypass','Road') or rank>6 or length<15:continue
        cls='motorway' if rec.get('expressway')==1 or (typ=='Major Highway' and rank<=4) else 'trunk' if typ=='Major Highway' else 'primary'
        g=sr.shape.__geo_interface__; lines=[g['coordinates']] if g['type']=='LineString' else g['coordinates']
        coords=[[[round(float(x),4),round(float(y),4)] for x,y in rdp(list(line))] for line in lines if len(line)>1]
        if not coords:continue
        geom={"type":"LineString","coordinates":coords[0]} if len(coords)==1 else {"type":"MultiLineString","coordinates":coords}
        roads.append({"type":"Feature","properties":{"class":cls,"minzoom":{"motorway":2,"trunk":4,"primary":6}[cls]},"geometry":geom})
    write_json(out/'roads.geojson',collection(roads))
    # NOAA ETOPO1 grid sampled at one degree. Web Mercator row sampling with bilinear interpolation.
    grid=np.full((171,361),np.nan,dtype=np.float32)
    with (src/'topo.csv').open(newline='',encoding='utf-8') as stream:
        data=csv.reader(stream);next(data);next(data)
        for lat,lon,h in data: grid[round(float(lat)+85),round(float(lon)+180)]=float(h)
    if not np.isfinite(grid).all():raise ValueError('Missing elevation cells')
    size=1024
    y=(np.arange(size)+.5)/size
    limit=math.asinh(math.tan(math.radians(85)))
    lat=np.degrees(np.arctan(np.sinh(limit*(1-2*y))))+85
    lon=(np.arange(size)+.5)/size*360
    cols=np.floor(lon).astype(int); rows=np.floor(lat).astype(int); x=lon-cols; v=lat-rows
    elev=(grid[rows[:,None],cols[None,:]]*(1-v[:,None])*(1-x[None,:])+grid[rows[:,None]+1,cols[None,:]]*v[:,None]*(1-x[None,:])+grid[rows[:,None],cols[None,:]+1]*(1-v[:,None])*x[None,:]+grid[rows[:,None]+1,cols[None,:]+1]*v[:,None]*x[None,:])
    vals=np.array([v for v,c in STOPS]); colors=np.array([[int(c[i:i+2],16) for i in (1,3,5)] for _,c in STOPS])
    img=np.stack([np.interp(elev,vals,colors[:,i]) for i in range(3)],axis=-1).astype(np.uint8)
    Image.fromarray(img).save(out/'terrain.png',optimize=True)
    config={"status":"development_placeholder","notice":"开发占位地图 · 未经自然资源主管部门审图，不可作为合规地图或导航使用。边界采用 Natural Earth 原始低精度数据；道路为简化示例，高程为 1° 采样。",
            "layers":{"boundary":"/api/v1/maps/assets/world.geojson","roads":"/api/v1/maps/assets/roads.geojson","terrain":"/api/v1/maps/assets/terrain.png"},
            "terrain_bounds":[[-180,85],[180,85],[180,-85],[-180,-85]],
            "color_mapping":[{"elevation_m":v,"color":c} for v,c in STOPS],
            "sources":[{"name":"Natural Earth Admin 0 Countries 1:110m","url":"https://www.naturalearthdata.com/downloads/110m-cultural-vectors/110m-admin-0-countries/","license":"Public domain","compliance":"development placeholder; not reviewed in China"},
                       {"name":"Natural Earth roads 1:10m","url":"https://www.naturalearthdata.com/downloads/10m-cultural-vectors/roads/","license":"Public domain","notes":"Filtered rank, type and length; simplified lines and coarse categories; not navigation"},
                       {"name":"NOAA NCEI ETOPO1","url":"https://coastwatch.pfeg.noaa.gov/erddap/griddap/etopo180.html","license":"NOAA public environmental data","notes":"Sampled 1 degree, bilinear color interpolation on Web Mercator; no location inference"}]}
    write_json(out/'config.json',config)
    print(f'countries={len(f)}, roads={len(roads)}, elevation_grid={grid.shape}, raster={img.shape}, range={grid.min()}…{grid.max()} m')
    print([(p.name,p.stat().st_size) for p in out.iterdir()])
def main():
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,default=ROOT/'storage'/'map-source');p.add_argument('--output',type=Path,default=ROOT/'storage'/'maps');p.add_argument('--download',action='store_true')
    a=p.parse_args()
    if a.download:
        a.source.mkdir(parents=True,exist_ok=True)
        for url,name in [(COUNTRIES,'countries.zip'),(ROADS,'roads.zip'),(TOPO,'topo.csv')]:
            with urllib.request.urlopen(url,timeout=120) as req: (a.source/name).write_bytes(req.read())
    build(a.source,a.output)
if __name__=='__main__':main()
