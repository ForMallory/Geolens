"""Read validated offline packages without exposing their file tree."""
import json
import re
from copy import deepcopy
from functools import lru_cache
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import quote
from ..core.config import Settings
from ..core.errors import fail
from ..core.v3_policy import marker_reward, clean_reward, REWARD, license_credit, MATCH_CAVEAT, NOT_RECOGNIZED

ASSET_KEYS = {"path","url","mask","mask_path","image_path","resource","heightmap_resource","semantic_resource","overlay_path"}
ASSET_SUFFIXES = {".webp",".png",".jpeg",".jpg",".gif",".bin",".u16",".npy",".rle",".tif",".tiff",".f32",".glb"}
BLOCKED_FILENAMES = {"answer.json","sources.json","manifest.json"}

def safe_relative(root: Path, relative: str) -> Path:
    if not isinstance(relative,str) or not relative or "\\" in relative or "\x00" in relative:
        fail(404,"asset_not_found","资源不存在或无权访问。")
    relative_path = Path(relative)
    if relative_path.is_absolute() or any(part in ("..",".") for part in relative.split("/")):
        fail(404,"asset_not_found","资源不存在或无权访问。")
    result = (root / relative_path).resolve()
    if not result.is_relative_to(root.resolve()):
        fail(404,"asset_not_found","资源不存在或无权访问。")
    return result

def local_asset(value: Any) -> bool:
    return isinstance(value,str) and "://" not in value and not value.startswith("/") and Path(value).suffix.lower() in ASSET_SUFFIXES

def asset_paths(obj: Any) -> set[str]:
    paths = set()
    if isinstance(obj, dict):
        for k,v in obj.items():
            if k in ASSET_KEYS and local_asset(v):
                paths.add(v)
            else:
                paths.update(asset_paths(v))
    elif isinstance(obj,list):
        for val in obj:
            paths.update(asset_paths(val))
    return paths

def urls(obj: Any, base: str) -> Any:
    """Translate only declared local resource properties, never source hyperlinks."""
    if isinstance(obj, dict):
        result = {}
        for k,v in obj.items():
            if k in ASSET_KEYS and local_asset(v):
                result["url" if k == "path" else k] = base + "/" + quote(v,safe="/")
            else:
                result[k] = urls(v,base)
        return result
    if isinstance(obj,list):
        return [urls(v,base) for v in obj]
    return obj

@lru_cache(maxsize=4)
def _reference_catalog(root: Path, bundle_stamp: int, manifest_stamp: int):
    """Cache only server-side metadata. Never serialize the source manifest."""
    bundle=json.loads((root/"bundle.json").read_text(encoding="utf-8"))
    refs={r["group_id"]:r for r in map(json.loads,(root/"reference_sources"/"manifest.jsonl").read_text(encoding="utf-8").splitlines())}
    return bundle["reference_crops"],refs

def original_geometry(geometry, box):
    offset_x,offset_y=box[:2]
    value=deepcopy(geometry)
    def shift(point):return [point[0]+offset_x,point[1]+offset_y]
    if value.get("bbox"):
        x1,y1,x2,y2=value["bbox"]
        value["bbox"]=[x1+offset_x,y1+offset_y,x2+offset_x,y2+offset_y]
    if value.get("polygon"):value["polygon"]=[shift(p) for p in value["polygon"]]
    if value.get("polygons"):value["polygons"]=[[shift(p) for p in poly] for poly in value["polygons"]]
    return value

def dataset_rows(conn: sqlite3.Connection, is_tutorial: bool | None = None):
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='dataset_questions'").fetchone():
        return []
    if is_tutorial is None:
        return conn.execute("SELECT * FROM dataset_questions ORDER BY question_id").fetchall()
    return conn.execute("SELECT * FROM dataset_questions WHERE is_tutorial=? ORDER BY question_id",(int(is_tutorial),)).fetchall()

class Package:
    def __init__(self, row, settings: Settings):
        self.question_id = row["question_id"]
        self.is_tutorial = bool(row["is_tutorial"])
        self.root = safe_relative(settings.questions_dir, row["package_dir"])
        self.manifest = json.loads(row["manifest_json"])
        self.files = self.manifest["files"]
        self.v3_bundle_dir = settings.v3_bundle_dir
        # Request-local cache: full V3 reviews traverse hundreds of targets.
        # A Package is freshly instantiated per request; never cache across users.
        self._json_cache = {}

    @classmethod
    def get(cls, conn, settings: Settings, question_id: str):
        row = conn.execute("SELECT * FROM dataset_questions WHERE question_id=?", (question_id,)).fetchone()
        if row is None:
            fail(404,"question_not_found","题目不存在。")
        return cls(row,settings)

    def json_file(self,key: str, default=None):
        filename = self.files.get(key)
        if not filename:
            return default
        try:
            if key not in self._json_cache:
                self._json_cache[key] = json.loads(safe_relative(self.root,filename).read_text(encoding="utf-8"))
            return self._json_cache[key]
        except (OSError,UnicodeError,ValueError):
            fail(503,"dataset_unavailable","题库资源暂不可用，未扣除 EP。")

    @property
    def data_mode(self):
        data_mode = self.manifest.get("data_mode",self.manifest.get("data_type",self.manifest.get("generation_type",self.manifest.get("mode","demo"))))
        if data_mode not in ("demo","model_inference","human_verified"):
            data_mode = "demo"
        return data_mode

    @property
    def image(self):
        return self.manifest["image"]

    @property
    def targets(self):
        return self.manifest.get("interactive_targets",[])

    def target(self,target_id):
        for target in self.targets:
            if target["target_id"] == target_id:
                return target
        fail(404,"invalid_target","未找到该可交互目标。")

    @property
    def terrain_available(self):
        return bool(self.manifest.get("terrain_available",self.files.get("terrain")))

    def question(self, remaining_ep: int, base: str):
        fields = ("target_id","geometry_type","bbox","polygon","polygons","mask_runs","area_pixels","inspect_available","match_available","priority","region_type","match_status")
        targets = [{k:t[k] for k in fields if k in t} for t in self.targets]
        return {"schema_version":str(self.manifest.get("schema_version","1.0")),
                "question_id":self.question_id,"image":urls(self.image,base),
                "remaining_ep":remaining_ep,"interactive_targets":targets,
                "terrain_available":self.terrain_available,"data_mode":self.data_mode,
                "notice":"模拟演示资料，数值非真实模型输出。" if self.data_mode=="demo" else "视觉模型结果需结合不确定性判断。",
                "image_credit":license_credit(self.manifest.get("image_credit",{})), "dataset_revision":self.manifest.get("dataset_revision"),"match_status_counts":self.manifest.get("match_status_counts",{})}

    def inspect(self,target_id,review=False):
        target=self.target(target_id)
        if not target.get("inspect_available"):fail(409,"tool_unavailable","该目标不可鉴定。")
        for clue in self.json_file("knowledge",[]):
            if clue.get("knowledge_id")==target.get("knowledge_id"):
                public=("knowledge_id","category","label","title","description","professional_attributes","uncertainty","methods","related_methods","knowledge_source","review_status","score","score_type","technical_analysis","category_id","region_type","text_source","game_hint")
                value={k:clue[k] for k in public if k in clue}
                if self.manifest.get("dataset_revision")=="v3":
                    hint=clean_reward(value.get("game_hint")) or NOT_RECOGNIZED
                    verified=marker_reward(clue,self.manifest,target_id)
                    value.update(game_hint=hint,description=hint,unique_marker_verified=verified)
                    if verified:value["reward_text"]=REWARD
                else:
                    value["description"]=clean_reward(value.get("description"))
                    value["unique_marker_verified"]=False
                if review:
                    value["review_only"]=clue.get("review_only",{})
                    if clue.get("draft_variants") is not None:value["review_only"]={**value["review_only"],"draft_variants":clue["draft_variants"]}
                return {**value,**{k:target[k] for k in ("target_id","geometry_type","bbox","polygon","polygons","mask_runs","area_pixels","region_type") if k in target}}
        fail(503,"dataset_unavailable","鉴定资源不可用，未扣除 EP。")

    def _full_reference(self, crop_id):
        """Resolve opaque crop ID to a verified bundled source photograph."""
        if self.manifest.get("dataset_revision")!="v3" or not isinstance(crop_id,str) or not re.fullmatch(r"ref_[a-f0-9]{24}",crop_id):
            return None
        root=self.v3_bundle_dir
        try:
            crops,refs=_reference_catalog(root,(root/"bundle.json").stat().st_mtime_ns,(root/"reference_sources"/"manifest.jsonl").stat().st_mtime_ns)
            crop=crops[crop_id];ref=refs[crop["source_group_id"]];box=crop["bbox"]
            gid=ref["group_id"]
            if not re.fullmatch(r"(?:ref|tref)_[A-Za-z0-9_-]+",gid):return None
            if not (isinstance(box,list) and len(box)==4 and all(type(i) is int for i in box) and 0<=box[0]<box[2]<=ref["width"] and 0<=box[1]<box[3]<=ref["height"]):return None
            file=safe_relative(root/"reference_sources"/"images",gid+".webp")
            if not file.is_file():return None
            return file,ref,box
        except (OSError,ValueError,KeyError,TypeError):
            return None

    def _asset_path(self,path):
        # Synthetic route identifies the matched crop, never a raw source filename.
        if path.startswith("matching/full/"):
            match=re.fullmatch(r"matching/full/(ref_[a-f0-9]{24})\.webp",path)
            info=self._full_reference(match.group(1)) if match else None
            return info[0] if info else None
        return safe_relative(self.root,path)

    def match(self,target_id,review=False):
        target=self.target(target_id)
        if not target.get("match_available"):fail(409,"tool_unavailable","该目标没有参考图。")
        for match in self.json_file("matching",[]):
            if match.get("match_id")==target.get("match_id") and match.get("source_target_id") in (None,target_id):
                public=("match_id","source_target_id","reference_image_id","source_target_geometry","reference_target_geometry","source_keypoints","reference_keypoints","matches","similarity_score","similarity_metric","local_match_count","inlier_count","inlier_ratio","geometric_verification","matching_method","model_name","model_version","data_mode","match_explanation","matching_status","reference_region_type","reference_feature_category","reference_is_crop","geometry_caveat","source_region_type","reprojection_median_px","source_hull_fraction","reference_hull_fraction")
                value={k:match[k] for k in public if k in match}
                ref=match.get("reference_image",{})
                value["reference_image"]={k:ref[k] for k in ("path","url","width","height") if k in ref}
                if ref.get("image_credit"):value["reference_image"]["image_credit"]=license_credit(ref["image_credit"],review=review)
                if self.manifest.get("dataset_revision")=="v3":
                    value["match_explanation"]=clean_reward(value.get("match_explanation")) or MATCH_CAVEAT
                    if value.get("geometric_verification") is not True:value.update(matches=[],source_keypoints=[],reference_keypoints=[])
                    full=self._full_reference(value.get("reference_image_id"))
                    if full:
                        _,source,box=full
                        # Keep original crop and its coordinates for exact local feature lines.
                        # No geotags, source filename, captions or location labels enter payload.
                        value["reference_full_image"]={"path":f"matching/full/{value['reference_image_id']}.webp","width":source["width"],"height":source["height"],"image_credit":license_credit(source,review=review)}
                        value["reference_crop_bbox"]=box
                        value["reference_full_geometry"]=original_geometry(value["reference_target_geometry"],box)
                        value["reference_full_keypoints"]=[[x+box[0],y+box[1]] for x,y in value.get("reference_keypoints",[])]
                if review:value["review_only"]=match.get("review_only",{})
                detections=[d for d in self.json_file("detections",[]) if d.get("target_id")==target_id and isinstance(d.get("score"),(int,float))]
                if detections:
                    d=max(detections,key=lambda x:x["score"])
                    value.update(detection_score=d["score"],detection_score_type=d.get("score_type","model_score"))
                return value
        fail(503,"dataset_unavailable","参考资源不可用，未扣除 EP。")

    def terrain(self):
        if not self.terrain_available:
            fail(409,"tool_unavailable","该题没有地形资源。")
        payload = self.json_file("terrain")
        if not payload or not payload.get("scales"):
            fail(503,"dataset_unavailable","地形资源不可用，未扣除 EP。")
        return payload

    def all_inspections(self,review=False):
        knowledge_seen, result = set(), []
        for target in self.targets:
            if target.get("inspect_available") and target.get("knowledge_id") not in knowledge_seen:
                clue = self.inspect(target["target_id"],review=review)
                knowledge_seen.add(clue["knowledge_id"])
                result.append(clue)
        return result

    def all_matches(self,review=False):
        return [self.match(t["target_id"],review=review) for t in self.targets if t.get("match_available")]

    def annotations(self):
        data = {key:self.json_file(key,[]) for key in ("detections","instances","ocr","classification")}
        if self.files.get("semantic"):
            data["semantic"] = {"url":self.files["semantic"]}
            data["semantic_classes"] = self.json_file("semantic_classes",{})
        else:
            data["semantic"] = None
            data["semantic_classes"] = {}
        return data

    def answer(self):
        payload = self.json_file("answer")
        if not isinstance(payload,dict):
            fail(503,"dataset_unavailable","答案服务暂不可用。")
        return payload

    def provenance(self):
        return self.json_file("sources",{})

    def required_assets(self, obj):
        for path in asset_paths(obj):
            resolved=self._asset_path(path)
            if resolved is None or not resolved.is_file():
                fail(503,"dataset_unavailable","题库资源暂不可用，未扣除 EP。")

    def asset(self, relative: str, allowed: set[str]):
        if relative not in allowed or Path(relative).name.lower() in BLOCKED_FILENAMES or Path(relative).suffix.lower() not in ASSET_SUFFIXES:
            fail(404,"asset_not_found","资源不存在或无权访问。")
        path = self._asset_path(relative)
        if path is None or not path.is_file():
            fail(404,"asset_not_found","资源不存在或无权访问。")
        return path
