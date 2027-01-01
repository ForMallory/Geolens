"""Pure region/corpus contracts for GeoLens feature retrieval (v3).

Categories are compatibility hints, not country or place classifications.
Authoritative retrieval still uses actual model embeddings; a tagged image is
not a model prediction or a verified location.
"""
from __future__ import annotations
import hashlib
import json
import re
from pathlib import Path
import numpy as np

REGION_SCHEMA_VERSION = 3
CATEGORY_LABELS = {
    "plate": ("license plate", "licence plate", "number plate", "registration plate", "vehicle plate"),
    "road_marking": ("road marking", "lane marking", "road paint", "lane line", "painted lane line", "crosswalk", "zebra crossing", "stop line", "road arrow"),
    "road_sign": ("road sign", "traffic sign", "street sign", "speed limit sign", "stop sign", "yield sign", "direction sign", "warning sign", "traffic signal"),
    "text": ("shop sign", "store sign", "lettering", "signboard", "sign", "poster", "banner", "vitrine", "billboard", "text", "logo"),
    "fire_hydrant": ("fire hydrant", "hydrant"),
    "utility_pole": ("utility pole", "telephone pole", "power pole", "electric pole", "power line", "electric wire", "overhead wire", "transmission tower", "pole"),
    "public_facility": ("street light", "lamppost", "lamp post", "street lamp", "streetlight", "traffic light", "bus stop", "bollard", "bench", "mailbox", "trash can", "telephone booth", "public facility", "street furniture", "fountain", "guardrail", "water tower"),
    "religious_architecture": ("church", "mosque", "temple", "pagoda", "cathedral", "shrine", "stupa", "monastery", "steeple", "minaret", "religious architecture"),
    "building": ("building", "edifice", "house", "roof", "window", "windowpane", "door", "facade", "skyscraper", "apartment", "balcony", "arch", "column", "wall", "building front", "awning", "shop", "tower", "architecture", "shed", "barn", "porch", "gate"),
    "road_surface": ("road", "road surface", "street", "asphalt", "pavement", "sidewalk", "path", "walkway", "highway", "dirt road", "roadway", "footpath", "runway"),
    "vegetation": ("tree", "conifer tree", "palm tree", "palm", "conifer", "pine", "spruce", "cactus", "succulent", "plant", "bush", "shrub", "grass", "forest", "woodland", "vegetation", "leaves", "hedge", "flower", "flowerpot"),
    "crop": ("crop", "field", "cultivated field", "plantation", "farm field", "rice paddy", "vineyard", "orchard", "terraced field", "farmland", "vegetable field"),
    "water_landform": ("water", "sea", "lake", "river", "ocean", "waterfall", "beach", "coast", "shore", "shoreline", "bay", "pond", "canal", "stream", "waterway", "coastal landform"),
    "geology": ("mountain", "hill", "cliff", "rock", "boulder", "soil", "sand", "earth", "desert", "canyon", "valley", "stone", "scree", "dune", "landform", "geology"),
    "snow_ice": ("snow", "ice", "glacier", "iceberg", "snowfield"),
    "railway": ("railway", "railroad", "train", "rail", "rail track", "railway track", "train tracks", "tram", "tramway", "railroad crossing"),
    "port": ("port", "harbor", "harbour", "dock", "pier", "lighthouse", "quay", "breakwater", "crane", "marina"),
    "transport": ("car", "bus", "truck", "van", "bicycle", "motorcycle", "vehicle", "boat", "ship", "ferry", "airplane"),
    "settlement_layout": ("bridge", "stairs", "stairway", "staircase", "fence", "village", "settlement", "cityscape", "courtyard", "plaza", "square", "urban scene", "street scene", "market street"),
}
# Ordered longest phrase first, deterministic, word-boundary exact matches.
LOOKUP = {label: category for category, labels in CATEGORY_LABELS.items() for label in labels}
PHRASES = sorted(LOOKUP, key=lambda item: (-len(item.split()), -len(item), item))
MEANINGFUL_CATEGORIES = frozenset(CATEGORY_LABELS)
# The following labels deliberately avoid names of countries/place names.
DETECTION_LABELS = [
    "license plate", "road marking", "lane marking", "crosswalk",
    "traffic sign", "street sign", "road sign", "speed limit sign",
    "signboard", "shop sign", "billboard", "text",
    "fire hydrant", "utility pole", "power line", "telephone pole",
    "street light", "traffic light", "bus stop", "bollard", "bench", "mailbox",
    "building", "house", "roof", "window", "door", "church", "mosque", "temple",
    "road", "sidewalk", "tree", "conifer tree", "palm tree", "cactus", "shrub", "grass",
    "field", "crop", "mountain", "hill", "cliff", "rock", "sand", "snow", "ice",
    "sea", "lake", "river", "beach", "waterfall",
    "railway", "train", "bridge", "fence", "stairs",
    "port", "lighthouse", "dock", "boat", "ship",
    "car", "bus", "truck", "bicycle", "motorcycle",
]
REFERENCE_ROLES = {"reference_candidate"}
QUESTION_ROLES = {"question_candidate", "question"}


def normalize_label(value) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[-_]+", " ", str(value or "").strip().casefold())).strip()


def category_for_label(value) -> str | None:
    label = normalize_label(value)
    if label in {normalize_label(x):x for x in MEANINGFUL_CATEGORIES}:
        return next(x for x in MEANINGFUL_CATEGORIES if normalize_label(x) == label)
    if not label:
        return None
    # ADE20K id2label can contain comma-separated synonyms.
    aliases = re.split(r"[,;/]", label)
    for alias in aliases:
        alias = alias.strip()
        if alias in LOOKUP:
            return LOOKUP[alias]
    # Grounding DINO can produce a phrase rather than a precise phrase.
    for phrase in PHRASES:
        if re.search(r"(?<![\w])" + re.escape(phrase) + r"(?![\w])", label):
            return LOOKUP[phrase]
    return None


def category_for_region(record: dict) -> tuple[str | None, str]:
    category = category_for_label(record.get("label"))
    if category:
        return category, str(record.get("label_source", "actual_region_label"))
    purity = float(record.get("semantic_purity") or 0)
    category = category_for_label(record.get("semantic_majority")) if purity >= 0.65 else None
    return (category, "SegFormer majority >=0.65; computed pixels, not truth") if category else (None, "unassigned_or_not_meaningful")


def read_manifest(path: Path, root: Path, role: str) -> list[dict]:
    """Read an explicitly-separated manifest; reject wrong role rather than fallback."""
    path = Path(path)
    rows = [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines() if s.strip()]
    if not rows:
        raise ValueError(f"empty {role} manifest: {path.name}")
    roles = REFERENCE_ROLES if role == "references" else QUESTION_ROLES
    ids, digests = set(), set()
    root = Path(root).resolve()
    for row in rows:
        gid = row.get("group_id")
        digest = row.get("sha256")
        if row.get("role") not in roles or not gid or not re.fullmatch(r"[A-Za-z0-9_-]+", gid):
            raise ValueError(f"invalid {role} role or identifier: {gid}")
        if gid in ids or not re.fullmatch(r"[0-9a-fA-F]{64}", str(digest or "")) or digest in digests:
            raise ValueError(f"duplicate or invalid manifest digest: {gid}")
        ids.add(gid); digests.add(digest)
        image = (root / str(row.get("image_path", ""))).resolve()
        if not image.is_relative_to(root) or not image.is_file():
            raise ValueError(f"invalid image path: {gid}")
        if not all(str(row.get(key, "")).strip() for key in ("source_page", "author", "license", "license_url")):
            raise ValueError(f"missing source/attribution: {gid}")
        # Only questions need candidate source coordinates.
        if role == "questions":
            lat, lon = row.get("latitude"), row.get("longitude")
            if not isinstance(lat,(int,float)) or not isinstance(lon,(int,float)) or not(-90<=lat<=90 and -180<=lon<=180):
                raise ValueError(f"question missing valid candidate coordinates: {gid}")
    return rows


def ensure_disjoint(questions, references):
    qids={x["group_id"] for x in questions}; rids={x["group_id"] for x in references}
    if qids & rids:
        raise ValueError(f"question/reference identifier collision: {sorted(qids & rids)}")
    qhash={x["sha256"] for x in questions}; rhash={x["sha256"] for x in references}
    if qhash & rhash:
        raise ValueError("question/reference exact image digest collision; remove the duplicate before retrieval")


def validate_image_digest(row:dict,root:Path) -> Path:
    path=(Path(root).resolve()/row["image_path"]).resolve()
    if not path.is_relative_to(Path(root).resolve()) or not path.is_file():
        raise ValueError(f"image path invalid: {row['group_id']}")
    if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
        raise ValueError(f"image changed since manifest: {row['group_id']}")
    return path


def box_iou(a,b):
    x1,y1,x2,y2=map(float,a); u1,v1,u2,v2=map(float,b)
    inter=max(0,min(x2,u2)-max(x1,u1))*max(0,min(y2,v2)-max(y1,v1))
    return inter/max(1,(x2-x1)*(y2-y1)+(u2-u1)*(v2-v1)-inter)


def area_bbox(mask):
    yy,xx=np.nonzero(mask)
    if not len(xx):
        return [0,0,0,0]
    return [int(xx.min()),int(yy.min()),int(xx.max()+1),int(yy.max()+1)]


def bbox_mask(bbox,w,h):
    x1,y1,x2,y2=bbox
    x1,y1=max(0,int(np.floor(x1))),max(0,int(np.floor(y1)))
    x2,y2=min(w,int(np.ceil(x2))),min(h,int(np.ceil(y2)))
    mask=np.zeros((h,w),bool)
    if x2>x1 and y2>y1:
        mask[y1:y2,x1:x2]=True
    return mask


def region_mask(region:dict,sam_masks:np.ndarray,semantic_ids:np.ndarray,w:int,h:int) -> np.ndarray:
    kind=region.get("region_type")
    if kind=="sam_instance":
        index=int(region.get("mask_index",-1))
        if not (0<=index<len(sam_masks)) or sam_masks[index].shape!=(h,w):
            raise ValueError("SAM mask index or dimensions invalid")
        return sam_masks[index]
    if kind=="semantic_connected_component_not_instance":
        if semantic_ids.shape!=(h,w) or not (int(region.get("region_id",0))>0):
            raise ValueError("semantic region map or ID invalid")
        return semantic_ids==int(region["region_id"])
    if kind=="detector_box_not_instance":
        return bbox_mask(region["bbox"],w,h)
    if kind=="curated_whole_reference_image_not_object":
        return np.ones((h,w),bool)
    raise ValueError("unknown region geometry")


def collect_regions(row, instances, detection_rows, semantic_records, w,h,is_reference):
    """Preserve SAM-only instances while adding non-instance fallback/box regions."""
    records=[]
    for index,raw in enumerate(instances):
        r={**raw,"region_type":"sam_instance","mask_index":int(raw.get("mask_index",index))}
        category,basis=category_for_region(r)
        r.update(feature_category=category,category_basis=basis)
        records.append(r)
    for raw in semantic_records:
        label=raw.get("label")
        r={"instance_id":f"sem_{raw['region_id']}","region_type":"semantic_connected_component_not_instance",
           "region_id":int(raw["region_id"]),"bbox":raw["bbox"],"area_pixels":int(raw["area_pixels"]),
           "area_fraction":float(raw["area_pixels"]/(w*h)),"label":label,
           "label_source":"SegFormer residual semantic connected component; not object instance",
           "semantic_majority":label,"semantic_purity":1.0,
           "semantic_purity_note":"Within the model-generated residual component; not ground-truth accuracy"}
        category,basis=category_for_region(r)
        r.update(feature_category=category,category_basis=basis)
        records.append(r)
    if not is_reference:
        return records
    # Detection-only regions are useful for a tiny plate/sign which SAM did not isolate.
    # They belong to reference candidates only, not scored questions.
    for d in detection_rows:
        category=category_for_label(d.get("label"))
        if not category:
            continue
        box=area_bbox(bbox_mask(d["bbox"],w,h))
        area=max(0,box[2]-box[0])*max(0,box[3]-box[1])
        if area<64 or min(box[2]-box[0],box[3]-box[1])<6:
            continue
        if any(x["feature_category"]==category and box_iou(x["bbox"],box)>=0.5 for x in records):
            continue
        records.append({"instance_id":f"box_{d['detection_id']}","region_type":"detector_box_not_instance",
           "bbox":box,"area_pixels":area,"area_fraction":area/(w*h),"label":d.get("label"),
           "label_source":"Grounding DINO box; no segmentation claim",
           "recognition_score":d.get("score"),"detection_id":d["detection_id"],"feature_category":category,
           "category_basis":"actual detector box label"})
    # A specifically curated new reference may lack a compatible detection. Preserve
    # one candidate whole image (not an object or precise crop), transparently.
    primary=row.get("feature_category")
    curated=(row.get("visual_review_status")=="accepted" and primary in MEANINGFUL_CATEGORIES)
    if curated and not any(r["feature_category"]==primary and int(r.get("area_pixels",0))>=64 and
                           min(r["bbox"][2]-r["bbox"][0],r["bbox"][3]-r["bbox"][1])>=6 for r in records):
        records.append({"instance_id":"ref_scene","region_type":"curated_whole_reference_image_not_object",
            "bbox":[0,0,w,h],"area_pixels":w*h,"area_fraction":1.0,"label":None,
            "label_source":"Manually screened image-level reference tag; no localized model detection or object mask",
            "feature_category":primary,"category_basis":"curated primary image-level category only"})
    return records


def reference_metadata(row):
    """Internal QA attribution; never copy precise reference coordinates."""
    keys=("source_page","file_title","author","license","license_url","feature_category","feature_tags",
          "region_label","region_label_basis","continent","source_dataset","source_asset_id","source_observation_page",
          "geography_verification","visual_review_status","review_status","limitations")
    return {**{k:row[k] for k in keys if k in row and row[k] is not None},
            "visibility":"offline_QA_metadata_not_player_input",
            "geographic_claim":"Source association or public geotag only; not a verified capture location, and not evidence of the query's country."}


def dependency_fingerprint(directory):
    """Hash all actual vision inputs to detect stale features after reprocessing."""
    d=Path(directory); h=hashlib.sha256()
    for name in ('sam_instances.json','sam_masks.npz','detections.json','semantic.png','semantic.json'):
        with (d/name).open("rb") as f:
            for block in iter(lambda:f.read(1024*1024),b""):h.update(block)
        h.update(name.encode())
    return h.hexdigest()
