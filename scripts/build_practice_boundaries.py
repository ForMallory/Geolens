"""Build the 195-country practice polygon cache from the existing map's NE China POV archive.

Public domain Natural Earth 1:10m; generalised teaching geometry, not an official
or legally reviewed border. Preserve source rings, islands and holes, round only
to five decimal degrees. Group special administrative regions under China.
"""
from __future__ import annotations
import argparse, gzip, hashlib, json
from pathlib import Path
import shapefile
ROOT=Path(__file__).resolve().parents[1]
URL="https://naturalearth.s3.amazonaws.com/10m_cultural/ne_10m_admin_0_countries_chn.zip"
SHA="16e7589083527d01208b9f645fc8643c767170258e9d13b59d37bc5a1f6a8758"
MAX_SHARD=460_000

def compact(value):
    return json.dumps(value,ensure_ascii=False,separators=(",",":")).encode()
def compressed(features):
    return gzip.compress(compact({"type":"FeatureCollection","features":features}),compresslevel=9,mtime=0)
def rounded(value):
    if isinstance(value,(tuple,list)):return [rounded(v) for v in value]
    return round(float(value),5)

def build(source:Path):
    assert hashlib.sha256(source.read_bytes()).hexdigest()==SHA,"Unexpected map source version"
    data=json.loads((ROOT/"frontend/src/data/capitalQuestions.json").read_text())
    assert len(data)==195 and len({x["id"] for x in data})==195
    mapping={q["mapCode"]:q["id"] for q in data}
    # These administrative units are not independent questions.
    mapping.update({"PSX":"PS","HKG":"CN","MAC":"CN"})
    countries={q["id"]:[] for q in data}
    for sr in shapefile.Reader(str(source)).iterShapeRecords():
        code=sr.record["ADM0_A3_CN"]
        if code not in mapping:continue
        g=sr.shape.__geo_interface__
        if g["type"]=="Polygon":polygons=[g["coordinates"]]
        elif g["type"]=="MultiPolygon":polygons=g["coordinates"]
        else:raise ValueError((code,g["type"]))
        countries[mapping[code]].extend(rounded(polygons))
    assert all(countries.values()),[k for k,v in countries.items() if not v]
    mapping_out={}; outputs={}; pending=[]; sizes=0
    dest=ROOT/"storage/maps"
    def flush():
        nonlocal pending,sizes
        if not pending:return
        filename=f"open_practice_boundary_v1_{len(outputs):02d}.geojson.gz"
        payload=compressed(pending)
        assert len(payload)<600_000,(filename,len(payload))
        (dest/filename).write_bytes(payload)
        outputs[filename]={"count":len(pending),"bytes":len(payload),"sha256":hashlib.sha256(payload).hexdigest()}
        for feature in pending:mapping_out[feature["properties"]["id"]]=filename
        pending=[];sizes=0
    for k,polys in sorted(countries.items()):
        assert all(len(r)>=4 and r[0]==r[-1] for p in polys for r in p),k
        f={"type":"Feature","properties":{"id":k},"geometry":{"type":"MultiPolygon","coordinates":polys}}
        n=len(compressed([f]))
        if pending and sizes+n>MAX_SHARD:flush()
        pending.append(f);sizes+=n
    flush()
    (ROOT/"frontend/src/data/practiceBoundaryIndex.json").write_text(json.dumps(mapping_out,indent=2)+"\n")
    meta={"source":URL,"source_sha256":SHA,"license":"https://www.naturalearthdata.com/about/terms-of-use/","status":"public_domain_educational_not_reviewed","country_count":len(countries),"precision_decimal_degrees":5,"outputs":outputs,"note":"Same China POV country polygons underlying the existing teaching map; not official legal boundaries. Source rings and islands retained, Hong Kong and Macao mapped to China; Palestine source PSX to PS. Non-question dependencies excluded."}
    (dest/"open_practice_boundary_v1.sources.json").write_text(json.dumps(meta,indent=2)+"\n")
    print(json.dumps(meta,indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source",type=Path,required=True);build(p.parse_args().source)
