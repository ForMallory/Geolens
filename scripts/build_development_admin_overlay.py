"""Prepare an explicitly unreviewed development overlay using Natural Earth.
Natural Earth data is public domain; its China-POV product is *not* a Chinese
government standard map or legal approval. Its provided classification fields,
not hand-drawn borders, determine line styles and label eligibility.
"""
from pathlib import Path
import argparse, hashlib, json, gzip, urllib.request
import shapefile

ROOT=Path(__file__).resolve().parents[1]
FILES={
 "countries":"https://naturalearth.s3.amazonaws.com/10m_cultural/ne_10m_admin_0_countries_chn.zip",
 "borders":"https://naturalearth.s3.amazonaws.com/10m_cultural/ne_10m_admin_0_boundary_lines_land.zip",
 "admin1":"https://naturalearth.s3.amazonaws.com/10m_cultural/ne_10m_admin_1_states_provinces_lines.zip",
}
EXCLUDE_COUNTRY={"HKG","MAC","TWN","HK","MO","TW"}

def geo(geom):
    # Preserve every vertex and source feature; six decimals are ~0.11m.
    def coords(value):
        if isinstance(value,(tuple,list)):
            return [coords(x) for x in value]
        return round(value,6) if isinstance(value,float) else value
    return {"type":geom["type"],"coordinates":coords(geom["coordinates"])}

def feature(geom,props):
    return {"type":"Feature","geometry":geo(geom),"properties":props}

def write(path,features,gz=False):
    content=json.dumps({"type":"FeatureCollection","features":features},ensure_ascii=False,separators=(",",":")).encode()
    path.write_bytes(gzip.compress(content,compresslevel=9,mtime=0) if gz else content)
    return {"count":len(features),"bytes":path.stat().st_size,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}

def build(source,output):
    output.mkdir(exist_ok=True,parents=True)
    boundaries=[]; states=[]; labels=[]
    for sr in shapefile.Reader(str(source/"borders.zip")).iterShapeRecords():
        r=sr.record.as_dict()
        if sr.shape.shapeType==0: continue
        category=r.get("FCLASS_CN") or r["FEATURECLA"]
        if category in {"International boundary (verify)","Disputed (please verify)","Indefinite (please verify)","Line of control (please verify)","Indeterminant frontier"}:
            boundaries.append(feature(sr.shape.__geo_interface__,{"kind":"international" if category=="International boundary (verify)" else "uncertain"}))
        elif category in {"Admin-1 boundary","Map unit boundary"}:
            states.append(feature(sr.shape.__geo_interface__,{"kind":"internal"}))
    for sr in shapefile.Reader(str(source/"admin1.zip")).iterShapeRecords():
        r=sr.record.as_dict()
        if sr.shape.shapeType==0: continue
        category=r.get("FCLASS_CN") or r["FEATURECLA"]
        if category in {"Admin-1 boundary","Admin-1 region boundary","Admin-1 statistical boundary","Admin-1 boundary indicator"}:
            states.append(feature(sr.shape.__geo_interface__,{"kind":"internal"}))
    for r in shapefile.Reader(str(source/"countries.zip")).records():
        code=str(r["ADM0_A3_CN"])
        if code in EXCLUDE_COUNTRY or code in ("","-99") or r["FCLASS_CN"] in ("Admin-1 region","Unrecognized") or r["TYPE"] not in ("Sovereign country","Country","Sovereignty"):continue
        x,y=r["LABEL_X"],r["LABEL_Y"]
        if not isinstance(x,(int,float)) or not isinstance(y,(int,float)) or not -180<=x<=180 or not -90<=y<=90: continue
        labels.append(feature({"type":"Point","coordinates":[x,y]},{"level":"country","code":code,"name":r["NAME_ZH"] or r["NAME"],"rank":int(r["LABELRANK"] or 5),"minzoom":max(0,float(r["MIN_LABEL"] or 0))}))
    result={
        "dev_world_borders.geojson.gz":write(output/"dev_world_borders.geojson.gz",boundaries,True),
        "dev_admin1.geojson.gz":write(output/"dev_admin1.geojson.gz",states,True),
        "dev_country_labels.geojson":write(output/"dev_country_labels.geojson",labels),
    }
    metadata={"status":"development_placeholder_not_reviewed","source":"Natural Earth 1:10m; China POV source and source FCLASS_CN line classifiers","license":"https://www.naturalearthdata.com/about/terms-of-use/","source_archives":{key:{"url":url,"sha256":hashlib.sha256((source/(key+".zip")).read_bytes()).hexdigest()} for key,url in FILES.items()},"outputs":result,"note":"For local interactive testing only. Not an MNR-approved map; no map review number. No new border geometries authored; unrecognized and non-admin line categories omitted. Not exhaustive, legal borders and admin1 coverage not certified."}
    (output/"dev_admin_overlay.sources.json").write_text(json.dumps(metadata,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    p=output/"config.json"
    if p.exists():
        config=json.loads(p.read_text(encoding="utf-8"))
        config["status"]="development_preview"
        config["notice"]="仅本机试验：Natural Earth China POV 数据，未审图，非中国政府官方图层。禁止直接公开部署。"
        config["layers"].update({
            "boundary":"/api/v1/maps/assets/dev_world_borders.geojson.gz",
            "admin1":"/api/v1/maps/assets/dev_admin1.geojson.gz",
            "country_labels":"/api/v1/maps/assets/dev_country_labels.geojson",
        })
        config["attribution"]="Natural Earth China POV · 本地开发预览，非官方审图"
        (output/"dev_config.json").write_text(json.dumps(config,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,indent=2))
if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--source",type=Path,required=True);parser.add_argument("--output",type=Path,default=ROOT/"storage/maps");parser.add_argument("--download",action="store_true");parser.add_argument("--local-only",action="store_true",help="acknowledge this is an unreviewed local preview, not for public deployment")
    args=parser.parse_args()
    if not args.local_only:parser.error("Unreviewed boundary data is optional and strictly local; pass --local-only for local testing. Do not publish the result.")
    if args.download:
        args.source.mkdir(parents=True,exist_ok=True)
        for key,url in FILES.items():
            with urllib.request.urlopen(url,timeout=60) as response:
                (args.source/(key+".zip")).write_bytes(response.read())
    build(args.source,args.output)
