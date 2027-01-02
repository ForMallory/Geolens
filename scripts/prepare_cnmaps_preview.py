"""Prepare a strictly local, unreviewed country-only preview from cnmaps.

Do not publish generated boundary files or treat this preview as an approved map.
Source geoms are exported by cnmaps' documented WGS84 interface. Invalid
polygons are repaired for the local geometry exercise; no disputed territory
is added, no buffers are used. The original package remains unchanged.
"""
import argparse, gzip, hashlib, json, sqlite3
from pathlib import Path
from importlib.metadata import version
import pycountry
from cnmaps import get_adm_maps
import cnmaps_data
from shapely import make_valid, get_num_coordinates
from shapely.geometry import shape, mapping, MultiPolygon, LineString
from shapely.ops import unary_union

ROOT=Path(__file__).resolve().parents[1]
def polys(g):
    if g.geom_type=="Polygon": return [g]
    if hasattr(g,"geoms"): return [p for part in g.geoms for p in polys(part)]
    return []
def feature(geom,props):
    return {"type":"Feature","properties":props,"geometry":mapping(geom)}
def collection(fs):return {"type":"FeatureCollection","features":fs}
def quantize(coords):
    if isinstance(coords[0],(int,float)):return [round(x,5) for x in coords]
    return [quantize(x) for x in coords]

def write(root,name,obj,compressed=False):
    data=json.dumps(obj,ensure_ascii=False,separators=(",",":")).encode()
    if compressed:data=gzip.compress(data,mtime=0,compresslevel=6)
    (root/name).write_bytes(data)
    return hashlib.sha256(data).hexdigest()
# Publicly announced geographic reference; not a land polygon or a claim
# that the combined map has undergone review. Explicit coordinate order
# is that of the PRC government's statement of 10 November 2024.
HUANGYAN_BASELINE_SOURCE="https://www.fmprc.gov.cn/zyxw/202411/t20241110_11524120.shtml"
HUANGYAN_MINUTES=((50.9,8.1),(50.8,7.4),(50.6,7.0),(50.2,6.6),(49.5,6.1),
                  (44.2,6.3),(43.1,7.3),(42.6,12.7),(42.8,13.1),(43.3,13.4),
                  (43.9,13.5),(44.4,13.5),(49.7,9.6),(50.4,9.0),(50.8,8.5))
def huangyan_reference():
    coords=[(117+lon/60,15+lat/60) for lon,lat in HUANGYAN_MINUTES]
    return feature(LineString(coords+[coords[0]]),{
        "kind":"published_baseline","source":HUANGYAN_BASELINE_SOURCE,
        "name":"中国政府2024年公布的黄岩岛领海基线"
    })
def china_display(g):
    # Preserve every source island ring at its original resolution.
    # Do not draw around a point, alter political geometry, or quantify
    # the source accuracy merely from its printed coordinate precision.
    return feature(g.boundary,{"source":"高德","iso3":"CHN","detail":"source_full_resolution"})
def refresh_china(out):
    mf=out/"manifest.json";m=json.loads(mf.read_text(encoding="utf-8"))
    if m.get("profile")!="unreviewed_local_preview" or m.get("version")!="1.1.2" or m.get("country_count")!=195:
        raise ValueError("Generate the original cnmaps preview first")
    def load(name):
        b=(out/name).read_bytes()
        if hashlib.sha256(b).hexdigest()!=m["files"][name]:raise ValueError("Checksum mismatch: "+name)
        return json.loads(gzip.decompress(b))
    g=shape(load("CN.geojson.gz")["features"][0]["geometry"])
    old=load("boundary.geojson.gz")
    selected=[i for i,f in enumerate(old["features"]) if f["properties"].get("iso3")=="CHN" or f["properties"].get("source")=="高德"]
    if len(selected)!=1:raise ValueError("Expected exactly one China feature")
    old["features"][selected[0]]=china_display(g)
    marine=load("maritime.geojson.gz")
    marine["features"]=[f for f in marine["features"] if f["properties"].get("kind")!="published_baseline"]
    marine["features"].append(huangyan_reference())
    for name,value in (("boundary.geojson.gz",old),("maritime.geojson.gz",marine)):
        m["files"][name]=write(out,name,value,True)
    m["china_display"]="source_full_resolution"
    m["published_maritime_reference"]=HUANGYAN_BASELINE_SOURCE
    mf.write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding="utf-8")
    print("China source geometry unchanged; display detail and separate maritime reference refreshed.")
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=ROOT/"storage/maps/cnmaps_preview")
    p.add_argument("--refresh-china",action="store_true",help="refresh China display and maritime reference without re-exporting the 195 country files")
    args=p.parse_args();out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    if args.refresh_china:return refresh_china(out)
    if version("cnmaps")!="2.1.0" or version("cnmaps-data")!="1.1.2":raise RuntimeError("Use the pinned versions cnmaps==2.1.0 and cnmaps-data==1.1.2")
    db=sqlite3.connect(str(Path(cnmaps_data.__file__).parent/"data/index/administrative.db"))
    iso={name:code for code,name in db.execute("SELECT iso3,country FROM ADMINISTRATIVE WHERE level='国' AND kind='陆地'")}
    q=json.loads((ROOT/"frontend/src/data/capitalQuestions.json").read_text(encoding="utf-8"))
    wanted={pycountry.countries.get(alpha_2=x["id"]).alpha_3:x for x in q}
    records=get_adm_maps(level="国",wgs84=True,simplify=False)
    hashes={};borders=[];labels=[];maritime=[];repaired=[];country_count=0
    for r in records:
        g=shape(mapping(r.geometry))
        if r.kind=="海域":
            maritime.append(feature(g,{"source":r.source}));continue
        code=iso.get(r.country)
        if not code or g.is_empty:continue
        if not g.is_valid:
            fixed=make_valid(g)
            p=polys(fixed)
            if not p:raise ValueError("No valid polygon: "+code)
            fixed=unary_union(p)
            if not fixed.is_valid:raise ValueError("Still invalid: "+code)
            repaired.append(code);g=fixed
        # Map-only simplification, about 0.001 degree at the equator.
        # Country judging uses the unreduced (topology-valid) geometry.
        if code=="CHN":
            borders.append(china_display(g))
        else:
            display=g.simplify(.001,preserve_topology=True)
            line=display.boundary.simplify(.004,preserve_topology=False)
            if not line.is_empty:
                f=feature(line,{"source":r.source,"iso3":code})
                f["geometry"]["coordinates"]=quantize(f["geometry"]["coordinates"])
                borders.append(f)
        if code not in wanted:continue
        item=wanted[code];id=item["id"]
        g=MultiPolygon(polys(g))
        if g.is_empty or not g.is_valid:raise ValueError("Invalid local country: "+id)
        hashes[id+".geojson.gz"]=write(out,id+".geojson.gz",collection([feature(g,{"id":id})]),True)
        labels.append({"type":"Feature","properties":{"code":id,"level":"country","name":item["country"]},"geometry":{"type":"Point","coordinates":[item["longitude"],item["latitude"]]}})
        country_count+=1
    maritime.append(huangyan_reference())
    if country_count!=195 or len(hashes)!=195:raise ValueError("Missing country preview geometry")
    for name,features in [("boundary",borders),("country_labels",labels),("maritime",maritime)]:
        hashes[name+".geojson.gz"]=write(out,name+".geojson.gz",collection(features),True)
    manifest={"source":"https://github.com/cnmetlab/cnmaps-data","version":"1.1.2","profile":"unreviewed_local_preview","coordinate_system":"EPSG:4326","files":hashes,"country_count":country_count,"geometry_repaired":sorted(repaired),"china_display":"source_full_resolution","published_maritime_reference":HUANGYAN_BASELINE_SOURCE}
    (out/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({"country_count":country_count,"display_features":len(borders),"repaired":sorted(repaired),"bytes":sum((out/n).stat().st_size for n in hashes)},ensure_ascii=False))
if __name__=="__main__":main()
