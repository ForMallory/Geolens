"""GeoLens v1 offline dataset validator and transaction-safe importer.

No model or CUDA dependencies. The API must only expose protected resources
after session authorization; this module is for trusted offline operators.
"""
from __future__ import annotations
import hashlib
import json
import math
import os
import re
import shutil
from contextlib import closing
import sqlite3
import struct
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from PIL import Image

SCHEMA_VERSION = "1.0"
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")
FILES = {
    "detections": "annotations/detection.json",
    "instances": "annotations/instances.json",
    "semantic": "annotations/semantic.png",
    "semantic_classes": "annotations/semantic_classes.json",
    "ocr": "annotations/ocr.json",
    "classification": "annotations/classification.json",
    "knowledge": "knowledge/clues.json",
    "matching": "matching/matches.json",
    "terrain": "terrain/scales.json",
    "answer": "answer.json",
    "sources": "sources.json",
}
MAX_FILE = 32 * 1024 * 1024
MAX_PIXELS = 12_000_000

class DatasetError(ValueError):
    pass

def require(ok: bool, message: str) -> None:
    if not ok:
        raise DatasetError(message)

def ensure_id(value: Any, where: str) -> str:
    require(isinstance(value, str) and bool(ID.fullmatch(value)), f"{where}: invalid ID")
    return value

def object_(v: Any, where: str) -> dict:
    require(isinstance(v, dict), f"{where}: expected object")
    return v

def array_(v: Any, where: str) -> list:
    require(isinstance(v, list), f"{where}: expected array")
    return v

def text_(v: Any, where: str) -> str:
    require(isinstance(v, str) and bool(v.strip()), f"{where}: nonempty string required")
    return v

def boolean(v: Any, where: str) -> bool:
    require(type(v) is bool, f"{where}: expected boolean")
    return v

def finite(v: Any, where: str, lo: float, hi: float) -> float:
    require(type(v) in (int, float) and math.isfinite(v) and lo <= v <= hi, f"{where}: outside [{lo}, {hi}]")
    return float(v)

def integer(v: Any, where: str, lo: int, hi: int) -> int:
    require(type(v) is int and lo <= v <= hi, f"{where}: expected integer in [{lo}, {hi}]")
    return v

def safe_path(root: Path, ref: Any, where: str) -> Path:
    require(isinstance(ref, str) and bool(ref) and not ref.startswith("/") and "\\" not in ref,
            f"{where}: invalid relative file path")
    parts = ref.split("/")
    require(all(p and p not in {".", ".."} and re.fullmatch(r"[A-Za-z0-9_.-]+", p) for p in parts),
            f"{where}: path traversal or unsafe filename")
    path = root / ref
    require(path.is_file() and not path.is_symlink() and root.resolve() in path.resolve().parents,
            f"{where}: missing or invalid file {ref}")
    require(path.stat().st_size <= MAX_FILE, f"{where}: oversized file")
    return path

def load_json(root: Path, ref: Any, where: str) -> Any:
    path = safe_path(root, ref, where)
    try:
        def reject_pairs(pairs):
            obj = {}
            for k, v in pairs:
                if k in obj:
                    raise DatasetError(f"{where}: duplicate JSON key {k}")
                obj[k] = v
            return obj
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=reject_pairs,
                          parse_constant=lambda x: (_ for _ in ()).throw(DatasetError(f"{where}: non-finite number")))
    except (OSError, UnicodeError, json.JSONDecodeError) as e:
        raise DatasetError(f"{where}: invalid JSON ({e})") from e

def image_dimensions(root: Path, asset: dict, where: str, *, allow_modes=("RGB","RGBA","L")) -> tuple[int,int]:
    asset = object_(asset, where)
    path = safe_path(root, asset.get("path"), where)
    width = integer(asset.get("width"), where + ".width", 1, 10000)
    height = integer(asset.get("height"), where + ".height", 1, 10000)
    require(width * height <= MAX_PIXELS, f"{where}: too many image pixels")
    try:
        with Image.open(path) as im:
            require(im.size == (width, height), f"{where}: image dimensions differ")
            require(im.mode in allow_modes, f"{where}: unsupported image mode {im.mode}")
            require(not im.getexif(), f"{where}: image retains EXIF")
            require(not any(k.lower().startswith(("exif","xmp","iptc")) for k in im.info), f"{where}: metadata not stripped")
            require(im.format in ("WEBP", "PNG", "JPEG"), f"{where}: unsupported image encoding")
            im.load()
        with Image.open(path) as check:
            check.verify()
    except (OSError, SyntaxError, Image.DecompressionBombError) as e:
        raise DatasetError(f"{where}: unreadable image ({e})") from e
    return width, height

def point(p: Any, w: int, h: int, where: str) -> None:
    require(isinstance(p, list) and len(p) == 2, f"{where}: point must contain x,y")
    finite(p[0], where+".x", 0, w-1); finite(p[1], where+".y", 0, h-1)

def bbox(b: Any, w: int, h: int, where: str) -> None:
    require(isinstance(b, list) and len(b) == 4, f"{where}: bbox must contain four values")
    x1 = finite(b[0],where+".xmin",0,w-1); y1=finite(b[1],where+".ymin",0,h-1)
    x2 = finite(b[2],where+".xmax",1,w); y2=finite(b[3],where+".ymax",1,h)
    require(x1<x2 and y1<y2, f"{where}: empty/inverted bbox")

def polygon(poly: Any, w:int, h:int, where:str) -> None:
    require(isinstance(poly, list) and 3 <= len(poly) <= 10000, f"{where}: polygon requires at least 3 vertices")
    for i,p in enumerate(poly): point(p,w,h,f"{where}[{i}]")
    area=abs(sum(poly[i][0]*poly[(i+1)%len(poly)][1]-poly[(i+1)%len(poly)][0]*poly[i][1] for i in range(len(poly))))/2
    require(area>0, f"{where}: degenerate polygon")

def validate_runs(obj: dict, where: str) -> None:
    if "mask_runs" not in obj:
        return
    x1,y1,x2,y2=obj["bbox"]
    require(all(type(v) is int for v in obj["bbox"]),where+": mask bbox integer")
    total=(x2-x1)*(y2-y1);runs=obj["mask_runs"]
    require(isinstance(runs,list) and len(runs)%2==0 and len(runs)>0,where+": invalid mask runs")
    last=0;area=0
    for start,length in zip(runs[::2],runs[1::2]):
        require(type(start) is int and type(length) is int and start>=last and length>0 and start+length<=total,where+": invalid mask run")
        last=start+length;area+=length
    if "area_pixels" in obj: require(area==obj["area_pixels"],where+": mask area mismatch")

def geometry(obj: dict,w:int,h:int,where:str) -> None:
    kind=obj.get("geometry_type")
    require(kind in ("bbox","polygon"), f"{where}: unsupported geometry_type")
    bbox(obj.get("bbox"),w,h,where+".bbox")
    validate_runs(obj,where)
    for poly in obj.get("polygons",[]): polygon(poly,w,h,where+".polygons")
    if kind=="polygon":
        poly=obj.get("polygon")
        polygon(poly,w,h,where+".polygon")
        x1,y1,x2,y2=obj["bbox"]
        require(all(x1<=x<x2 and y1<=y<y2 for x,y in poly), f"{where}: polygon outside bbox")

def indexed(items: Any, field: str, where: str) -> dict[str,dict]:
    out={}
    for i,obj in enumerate(array_(items,where)):
        obj=object_(obj,f"{where}[{i}]")
        key=ensure_id(obj.get(field),f"{where}[{i}].{field}")
        require(key not in out, f"{where}: duplicate {key}")
        out[key]=obj
    return out

def score(s: Any, where: str) -> None:
    finite(s,where,0,1)

def validate_manifest(root: Path) -> tuple[dict,str]:
    require(root.is_dir() and not root.is_symlink(), f"{root}: invalid directory")
    # Check every candidate file before reading or copying; no symlink, special
    # file, metadata sidecar or arbitrary executable may enter protected storage.
    allowed={".json",".png",".webp",".jpg",".jpeg",".u16",".f32",".glb"}
    total=0
    count=0
    for p in root.rglob("*"):
        require(not p.is_symlink(), f"{root}: symlink disallowed")
        require(p.is_file() or p.is_dir(), f"{root}: special files disallowed")
        require(all(re.fullmatch(r"[A-Za-z0-9_.-]+",s) and s not in (".","..") for s in p.relative_to(root).parts),f"{root}: unsafe member path")
        if p.is_file():
            require(p.suffix.lower() in allowed and p.stat().st_size<=MAX_FILE,f"{root}: unsupported or oversized file")
            total+=p.stat().st_size; count+=1
    require(count<=1600 and total<=150*1024*1024,f"{root}: package size/file count limit exceeded")

    m=object_(load_json(root,"manifest.json","manifest"),"manifest")
    require(m.get("schema_version")==SCHEMA_VERSION,"manifest: unsupported schema_version")
    qid=ensure_id(m.get("question_id"),"manifest.question_id")
    require(qid==root.name,"manifest: directory name must equal question_id")
    boolean(m.get("is_tutorial"),"manifest.is_tutorial")
    boolean(m.get("terrain_available"),"manifest.terrain_available")
    require(m.get("data_type") in {"demo","model_inference","human_verified"},"manifest: invalid data_type")
    require(m.get("data_mode",m["data_type"])==m["data_type"],"manifest: data_mode disagrees with data_type")
    if m.get("dataset_revision")=="v3":
        require(re.fullmatch(r"v3_[0-9]+",qid) and m["data_type"]=="model_inference" and not m["is_tutorial"],"V3 question identity invalid")
        require(m.get("v3_source_group_id")=="raw_"+qid[3:] and re.fullmatch(r"[a-f0-9]{64}",m.get("v3_source_sha256","")),"V3 source identity invalid")
    cr=object_(m.get("image_credit"),"manifest.image_credit")
    for f in ("author","license","license_url"): text_(cr.get(f),"manifest.image_credit."+f)
    w,h=image_dimensions(root,m.get("image"),"manifest.image")
    refs=object_(m.get("files"),"manifest.files")
    require(set(FILES)<=set(refs),"manifest.files: required refs absent")
    for k in FILES: safe_path(root,refs[k],"manifest.files."+k)
    targets=indexed(m.get("interactive_targets"),"target_id","interactive_targets")
    require(bool(targets),"interactive_targets: no targets")
    for target_id,t in targets.items():
        geometry(t,w,h,"interactive_targets."+target_id)
        boolean(t.get("inspect_available"),"inspect_available")
        boolean(t.get("match_available"),"match_available")
        integer(t.get("priority",0),"priority",0,100)
        if t["inspect_available"]: ensure_id(t.get("knowledge_id"),"target.knowledge_id")
        if t["match_available"]: ensure_id(t.get("match_id"),"target.match_id")

    def read(k): return load_json(root,refs[k],k)
    detections=indexed(read("detections"),"detection_id","detections")
    instances=indexed(read("instances"),"instance_id","instances")
    ocr=indexed(read("ocr"),"ocr_id","ocr")
    classification=indexed(read("classification"),"classification_id","classification")
    knowledge=indexed(read("knowledge"),"knowledge_id","knowledge")
    matching=indexed(read("matching"),"match_id","matching")

    for k,d in detections.items():
        require(d.get("target_id") in targets or (m["data_type"]!="demo" and d.get("target_id") is None and d.get("interactive") is False),f"detections.{k}: target not found")
        bbox(d.get("bbox"),w,h,"detection.bbox")
        score(d.get("score"),"detection.score")
        integer(d.get("class_id"),"detection.class_id",0,65535)
        for fld in ("class_name","score_type","model_name","model_version"): text_(d.get(fld),"detection."+fld)
        boolean(d.get("interactive"),"detection.interactive")
        if d.get("knowledge_id") is not None: require(d["knowledge_id"] in knowledge,"detection unknown knowledge")
        if d.get("feature_match_id") is not None: require(d["feature_match_id"] in matching,"detection unknown feature match")
    for k,i in instances.items():
        require(i.get("target_id") in targets,f"instances.{k}: target not found")
        bbox(i.get("bbox"),w,h,"instance.bbox")
        require((i.get("image_width"),i.get("image_height"))==(w,h),"instance image size mismatch")
        score(i.get("score"),"instance.score")
        for fld in ("class_name","model_name","model_version"): text_(i.get(fld),"instance."+fld)
        if i.get("mask_format")=="polygon":
            polygon(i.get("mask"),w,h,"instance.mask")
            x1,y1,x2,y2=i["bbox"]
            require(all(x1<=x<x2 and y1<=y<y2 for x,y in i["mask"]),"instance mask outside bbox")
        elif i.get("mask_format")=="png":
            p=safe_path(root,i.get("mask"),"instance.mask")
            with Image.open(p) as im:
                require(im.format=="PNG" and im.size==(w,h) and im.mode in ("L","1"),"instance PNG encoding/dimensions mismatch")
                require(not im.getexif(),"instance PNG metadata")
                im.load()
                require(im.getbbox() is not None,"instance PNG empty")
        elif i.get("mask_format")=="rle":
            validate_runs(i,"instance.mask");require(bool(i.get("mask_runs")),"instance mask runs missing")
        else: raise DatasetError("instance mask_format must be polygon, png or rle")
    sem=object_(read("semantic_classes"),"semantic_classes")
    require((sem.get("image_width"),sem.get("image_height"))==(w,h),"semantic image size mismatch")
    ensure_id(sem.get("segmentation_id"),"semantic.segmentation_id")
    require(sem.get("mask_format")=="indexed_png","semantic mask format")
    require(sem.get("mask")==refs["semantic"],"semantic resource disagreement")
    if sem.get("overlay_path"):
        image_dimensions(root,{"path":sem["overlay_path"],"width":w,"height":h},"semantic overlay",allow_modes=("RGBA",))
    classes=sem.get("classes")
    seen=set()
    for cls in array_(classes,"semantic.classes"):
        cls=object_(cls,"semantic.class")
        n=integer(cls.get("class_id"),"semantic.class_id",0,255)
        require(n not in seen,"semantic duplicate class ID")
        seen.add(n); text_(cls.get("class_name"),"semantic.class_name")
        require(isinstance(cls.get("color"),str) and bool(re.fullmatch(r"#[0-9A-Fa-f]{6}",cls["color"])),"semantic color invalid")
    for fld in ("model_name","model_version"): text_(sem.get(fld),"semantic."+fld)
    with Image.open(safe_path(root,refs["semantic"],"semantic")) as im:
        require(im.size==(w,h) and im.mode in ("L","P") and im.format=="PNG","semantic PNG size/encoding mismatch")
        require(not im.getexif(),"semantic PNG retains metadata")
        bins=im.histogram()[:256]
        require(set(i for i,n in enumerate(bins) if n)<=seen,"semantic PNG contains unknown class index")
    for reg in array_(sem.get("interactive_regions",[]),"semantic.regions"):
        require(reg.get("target_id") in targets,"semantic region target unknown")
        if reg.get("polygon"): polygon(reg["polygon"],w,h,"semantic.region")
    for k,o in ocr.items():
        require(o.get("target_id") in targets or (m["data_type"]!="demo" and o.get("target_id") is None),"ocr target unknown")
        polygon(o.get("polygon"),w,h,"ocr.polygon")
        for fld in ("recognized_text","language","translation","model_name","model_version"): text_(o.get(fld),"ocr."+fld)
        for fld in ("detection_score","recognition_score","language_score"):
            if m["data_type"]=="demo" or o.get(fld) is not None: score(o.get(fld),"ocr."+fld)
    for k,c in classification.items():
        require(c.get("target_id") in targets,"classification target unknown")
        for fld in ("category","predicted_label","score_type","model_name","model_version"): text_(c.get(fld),"classification."+fld)
        array_(c.get("candidate_labels"),"classification.candidate_labels"); score(c.get("score"),"classification.score")
    for k,c in knowledge.items():
        for fld in ("category","label","title","description","uncertainty","knowledge_source","review_status","score_type"):
            text_(c.get(fld),"knowledge."+fld)
        if m["data_type"]=="demo" or c.get("score") is not None: score(c.get("score"),"knowledge.score")
        object_(c.get("professional_attributes"),"knowledge.professional_attributes")
        for fld in ("methods","related_methods"):
            require(bool(array_(c.get(fld),"knowledge."+fld)),"knowledge: missing methods")
    for k,f in matching.items():
        tid=f.get("source_target_id")
        require(tid in targets,f"matching.{k}: unknown target")
        ensure_id(f.get("reference_image_id"),"matching.reference_image_id")
        rw,rh=image_dimensions(root,f.get("reference_image"),"matching.reference_image")
        geometry(object_(f.get("source_target_geometry"),"matching.source"),w,h,"matching.source")
        geometry(object_(f.get("reference_target_geometry"),"matching.reference"),rw,rh,"matching.reference")
        src=array_(f.get("source_keypoints"),"matching.source_keypoints")
        ref=array_(f.get("reference_keypoints"),"matching.reference_keypoints")
        for n,p in enumerate(src): point(p,w,h,f"source_keypoints[{n}]")
        for n,p in enumerate(ref): point(p,rw,rh,f"reference_keypoints[{n}]")
        pairs=array_(f.get("matches"),"matching.matches")
        seen_match=set()
        for p in pairs:
            require(isinstance(p,list) and len(p)==2,"matching index must be pair")
            require(len(src)>0 and len(ref)>0,"matching keypoint arrays empty")
            a,b=integer(p[0],"source match index",0,len(src)-1),integer(p[1],"reference match index",0,len(ref)-1)
            require((a,b) not in seen_match,"duplicate matching pair")
            seen_match.add((a,b))
        lc=integer(f.get("local_match_count"),"matching.local_match_count",0,1000000)
        ic=integer(f.get("inlier_count"),"matching.inlier_count",0,lc)
        require(ic==len(pairs) if f.get("geometric_verification") else not pairs,"matching: lines require verified inlier pairs")
        ratio=finite(f.get("inlier_ratio"),"matching.inlier_ratio",0,1)
        require(abs(ratio-(ic/lc if lc else 0))<0.015,"matching inlier ratio inconsistent")
        verified=boolean(f.get("geometric_verification"),"matching.geometric_verification")
        require((verified and ic>=4) or (not verified and not pairs),"matching: lines require reliable geometric verification")
        finite(f.get("similarity_score"),"matching.similarity_score",-1 if m["data_type"]!="demo" else 0,1)
        for fld in ("similarity_metric","matching_method","model_name","model_version"): text_(f.get(fld),"matching."+fld)
    for tid,t in targets.items():
        if t["inspect_available"]: require(t["knowledge_id"] in knowledge,f"{tid}: unknown clue")
        if t["match_available"]:
            require(t["match_id"] in matching,f"{tid}: unknown match")
            require(matching[t["match_id"]]["source_target_id"]==tid,f"{tid}: match target mismatch")
            if m.get("dataset_revision")=="v3":
                f=matching[t["match_id"]]
                require(f.get("reference_is_crop") is True,"V3 reference must be cropped")
                require(all(f["source_target_geometry"].get(k)==t.get(k) for k in ("bbox","mask_runs","area_pixels","polygons")),"V3 matching source geometry mismatch")

    terrain=object_(read("terrain"),"terrain")
    scales=indexed(terrain.get("scales"),"scale_id","terrain.scales")
    if m["terrain_available"]: require(({"local","regional","macro"} if m["data_type"]=="demo" else {"regional"})<=set(scales),"terrain scales missing")
    if terrain.get("photo_mesh"):
        pm=object_(terrain["photo_mesh"],"photo_mesh");raw=safe_path(root,pm.get("resource"),"photo_mesh").read_bytes();require(len(raw)>=28 and struct.unpack_from("<4sII",raw)==(b"glTF",2,len(raw)),"invalid GLB header")
    for sid,s in scales.items():
        tw=integer(s.get("width"),"terrain.width",2,1024); th=integer(s.get("height"),"terrain.height",2,1024)
        fmt=s.get("heightmap_format");require(fmt in ("uint16_le","float32_le"),"terrain format must be little-endian uint16 or float32 meters")
        require(s.get("elevation_unit")=="m" and ((fmt=="uint16_le" and s.get("nodata_value")==65535) or (fmt=="float32_le" and s.get("nodata_value") is None)),"terrain unit/nodata mismatch")
        ew=finite(s.get("extent_width_m"),"terrain.extent_width_m",1,1000000)
        eh=finite(s.get("extent_height_m"),"terrain.extent_height_m",1,1000000)
        res=finite(s.get("resolution_m"),"terrain.resolution_m",0.01,1000000)
        denw,denh=(tw-1,th-1) if fmt=="uint16_le" else (tw,th)
        require(abs(res-ew/denw)<max(.01,res*.02) and abs(res-eh/denh)<max(.01,res*.02),"terrain resolution mismatch")
        raw=safe_path(root,s.get("heightmap_resource"),"terrain.heightmap").read_bytes()
        require(len(raw)==tw*th*(2 if fmt=="uint16_le" else 4),"terrain binary length mismatch")
        elev=[i[0] for i in struct.iter_unpack("<H" if fmt=="uint16_le" else "<f",raw) if (i[0]!=65535 if fmt=="uint16_le" else math.isfinite(i[0]))]
        require(bool(elev),"terrain has no valid elevation")
        require(abs(min(elev)-s.get("elevation_min"))<.001 and abs(max(elev)-s.get("elevation_max"))<.001,"terrain min/max mismatch")
        for fld in ("mesh_parameters","color_mapping"):
            object_(s.get(fld),"terrain."+fld)
        finite(s.get("vertical_exaggeration"),"terrain.vertical_exaggeration",0.1,100)
        require(s.get("local_coordinate_system")=="local_xyz","terrain must use local coordinate system")
        ensure_id(s.get("terrain_id"),"terrain.terrain_id")

    ans=object_(read("answer"),"answer")
    finite(ans.get("latitude"),"answer.latitude",-90,90); finite(ans.get("longitude"),"answer.longitude",-180,180)
    text_(ans.get("label"),"answer.label");text_(ans.get("explanation"),"answer.explanation")
    sources=object_(read("sources"),"sources")
    prov=sources.get("data_provenance")
    require(prov==m["data_type"],"sources provenance differs from manifest")
    for fld in ("image","references","dem","maps","models"): require(fld in sources,"sources."+fld+" missing")
    src=object_(sources["image"],"sources.image")
    for fld in ("source_url","license","author","processing"): text_(src.get(fld),"sources.image."+fld)
    require(bool(array_(sources["references"],"sources.references")) or m["data_type"]!="demo","sources references empty")
    for s in sources["references"]:
        s=object_(s,"sources.reference")
        for fld in ("source_url","license","author","processing"): text_(s.get(fld),"sources.reference."+fld)
    for fld in ("dem","maps"):
        s=object_(sources[fld],"sources."+fld)
        for f in ("source","license","generation"): text_(s.get(f),"sources."+fld+"."+f)
    require(bool(array_(sources["models"],"sources.models")),"sources model status missing")
    text_(sources.get("review_status"),"sources.review_status")
    sha=hashlib.sha256(safe_path(root,m["image"]["path"],"image").read_bytes()).hexdigest()
    return m,sha

def validate_source(source: Path) -> list[tuple[Path,dict,str]]:
    require(not source.is_symlink(),"source symlink disallowed")
    source=source.resolve()
    require(source.is_dir(),"source directory not found")
    roots=[source] if (source/"manifest.json").is_file() else sorted(p for p in source.iterdir() if p.is_dir() and not p.name.startswith("."))
    require(bool(roots),"no question packages found")
    results=[]; ids=set(); hashes=set(); errors=[]
    for root in roots:
        try:
            manifest,sha=validate_manifest(root)
            qid=manifest["question_id"]
            require(qid not in ids,f"duplicate question ID {qid}")
            require(sha not in hashes,f"duplicate source image {qid}")
            ids.add(qid);hashes.add(sha)
            results.append((root,manifest,sha))
        except (DatasetError, OSError, KeyError, TypeError, ValueError) as e:
            errors.append(f"{root.name}: {e}")
    if errors: raise DatasetError("\n".join(errors))
    require(sum(int(m["is_tutorial"]) for _,m,_ in results)<=1,"multiple tutorials in batch")
    return results

CREATE_SQL = """
CREATE TABLE IF NOT EXISTS dataset_questions (
  question_id TEXT PRIMARY KEY,
  package_dir TEXT NOT NULL UNIQUE,
  manifest_json TEXT NOT NULL,
  is_tutorial INTEGER NOT NULL CHECK(is_tutorial IN (0,1)),
  imported_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS dataset_image_hashes (
  image_sha256 TEXT PRIMARY KEY,
  question_id TEXT NOT NULL UNIQUE REFERENCES dataset_questions(question_id)
);
"""

def import_dataset(source: Path, storage: Path, *, dry_run: bool=False, allow_v3_upgrade: bool=False, trusted_private_stage: bool=False) -> list[dict]:
    validated=validate_source(source)
    storage=storage.resolve()
    db=storage/"geolens.sqlite3"
    protected=storage/"protected"/"questions"
    # Dry run opens existing DB immutable/read-only and never creates directories.
    # Existing IDs and identical image bytes are rejected; production imports do not overwrite.
    def check_conflicts(conn):
        tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        ids=set(); hashes=set(); legacy=set(); nonlegacy=set()
        if "dataset_questions" in tables:
            ids={r[0] for r in conn.execute("SELECT question_id FROM dataset_questions")}
            existing_tutorial=conn.execute("SELECT COUNT(*) FROM dataset_questions WHERE is_tutorial=1").fetchone()[0]
            require(not(existing_tutorial and any(m["is_tutorial"] for _,m,_ in validated)),"tutorial already exists")
            # New importer hashes exist; calculate old imported row image hashes if absent.
            for row in conn.execute("SELECT package_dir,manifest_json FROM dataset_questions"):
                old=json.loads(row[1]); p=protected/row[0]/old["image"]["path"]
                if p.is_file():
                    oldsha=hashlib.sha256(p.read_bytes()).hexdigest(); hashes.add(oldsha)
                    (legacy if old["question_id"].startswith("pilot_") else nonlegacy).add(oldsha)
        if "dataset_image_hashes" in tables:
            hashes.update(r[0] for r in conn.execute("SELECT image_sha256 FROM dataset_image_hashes"))
        for _,m,sha in validated:
            qid=m["question_id"]
            require(qid not in ids and not(protected/qid).exists(),f"duplicate imported question ID {qid}")
            require(sha not in hashes or (allow_v3_upgrade and m.get("dataset_revision")=="v3" and sha in legacy and sha not in nonlegacy), f"duplicate imported image {qid}")
    if dry_run:
        if db.exists():
            with closing(sqlite3.connect(f"file:{db}?mode=ro",uri=True)) as c, c: check_conflicts(c)
        else:
            for _,m,_ in validated: require(not(protected/m["question_id"]).exists(),"existing orphan protected package")
        return [m for _,m,_ in validated]

    protected.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".import-",dir=protected))
    conn=None; moved=[]
    try:
        # Normal imports copy bytes. V3 installer owns its 0700 temporary
        # source tree and may safely reuse hardlinks to reduce duplicate crops.
        # Cross-volume installations transparently fall back to copying.
        def private_link(src,dst):
            try: os.link(src,dst); return dst
            except OSError:return shutil.copy2(src,dst)
        require(not trusted_private_stage or allow_v3_upgrade,"trusted staging limited to V3")
        # Validate the staged snapshot again.
        for src,m,sha in validated:
            target=stage/m["question_id"]
            shutil.copytree(src,target,symlinks=False,copy_function=private_link if trusted_private_stage else shutil.copy2)
            mm,ss=validate_manifest(target)
            require(mm==m and ss==sha,"dataset changed while staging")
        conn=sqlite3.connect(db,timeout=15,isolation_level=None)
        conn.execute("PRAGMA foreign_keys=ON")
        conn.executescript(CREATE_SQL)
        conn.execute("BEGIN IMMEDIATE")
        check_conflicts(conn)
        for _,m,sha in validated:
            qid=m["question_id"]
            conn.execute("INSERT INTO dataset_questions VALUES (?,?,?,?,?)",(qid,qid,json.dumps(m,ensure_ascii=False,separators=(",",":")),int(m["is_tutorial"]),datetime.now(timezone.utc).isoformat()))
            conn.execute("INSERT OR IGNORE INTO dataset_image_hashes VALUES (?,?)",(sha,qid))
            dest=protected/qid
            require(not dest.exists(),f"destination collision {qid}")
            os.replace(stage/qid,dest)
            moved.append(dest)
        conn.execute("COMMIT")
    except Exception:
        if conn is not None and conn.in_transaction: conn.execute("ROLLBACK")
        for p in reversed(moved): shutil.rmtree(p,ignore_errors=True)
        raise
    finally:
        if conn is not None: conn.close()
        shutil.rmtree(stage,ignore_errors=True)
    return [m for _,m,_ in validated]
