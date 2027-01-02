from pathlib import Path
from typing import Annotated
from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from ..core.errors import fail
from ..core.config import PROJECT_ROOT
from ..schemas.game import (
    CreatedSession, HealthView, LeaderboardView, MapConfig, NextRequest, QuestionRequest, QuestionView,
    ReviewView, ScoreView, SessionState, StartRequest, SubmitRequest, SummaryView,
    TargetRequest, TutorialView, UnlockedView, UnlockResponse,
)

router=APIRouter(prefix="/api/v1")
bearer=HTTPBearer(auto_error=False)

def token(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    if not credentials or credentials.scheme.lower()!="bearer" or len(credentials.credentials)>256 or len(credentials.credentials)<20:
        fail(401,"missing_credentials","请提供有效的会话凭证。")
    return credentials.credentials

Token=Annotated[str,Depends(token)]

def svc(request: Request):
    return request.app.state.game

def prefix(request: Request):
    return str(request.scope.get("root_path","")).rstrip("/")

@router.get("/health",response_model=HealthView,tags=["System"])
def health(request: Request):
    return svc(request).health()

@router.get("/leaderboard",response_model=LeaderboardView,tags=["Game"])
def leaderboard(request: Request):
    return svc(request).leaderboard()

@router.get("/tutorial",response_model=TutorialView,tags=["Tutorial"])
def tutorial(request: Request):
    return svc(request).tutorial(prefix(request))

@router.post("/sessions",response_model=CreatedSession,status_code=201,tags=["Game"])
def start(request: Request, body: StartRequest = StartRequest()):
    return svc(request).start(body.question_count)

@router.get("/sessions/{session_id}",response_model=SessionState,tags=["Game"])
def session_state(session_id: str, request: Request, credential: Token):
    return svc(request).get_state(session_id,credential)

@router.get("/sessions/{session_id}/question",response_model=QuestionView,tags=["Game"])
def question(session_id: str, request: Request, credential: Token):
    return svc(request).question(session_id,credential,prefix(request))

@router.post("/sessions/{session_id}/inspect",response_model=UnlockResponse,tags=["Tools"])
def inspect(session_id: str, body: TargetRequest, request: Request, credential: Token):
    return svc(request).tool(session_id,credential,"inspect",body.model_dump(),prefix(request))

@router.post("/sessions/{session_id}/match",response_model=UnlockResponse,tags=["Tools"])
def match(session_id: str, body: TargetRequest, request: Request, credential: Token):
    return svc(request).tool(session_id,credential,"match",body.model_dump(),prefix(request))

@router.post("/sessions/{session_id}/terrain",response_model=UnlockResponse,tags=["Tools"])
def terrain(session_id: str, body: QuestionRequest, request: Request, credential: Token):
    return svc(request).tool(session_id,credential,"terrain",body.model_dump(),prefix(request))

@router.get("/sessions/{session_id}/unlocked",response_model=UnlockedView,tags=["Tools"])
def unlocked(session_id: str, request: Request, credential: Token):
    return svc(request).unlocked(session_id,credential,prefix(request))

@router.post("/sessions/{session_id}/submit",response_model=ScoreView,tags=["Game"])
def submit(session_id: str, body: SubmitRequest, request: Request, credential: Token):
    return svc(request).submit(session_id,credential,body.model_dump(),prefix(request))

@router.get("/sessions/{session_id}/review",response_model=ReviewView,tags=["Review"])
def review(session_id: str, request: Request, credential: Token):
    return svc(request).review(session_id,credential,prefix(request))

@router.post("/sessions/{session_id}/next",response_model=SessionState,tags=["Game"])
def next_question(session_id: str, request: Request, credential: Token, body: NextRequest = NextRequest()):
    return svc(request).next(session_id,credential,body.model_dump())

@router.get("/sessions/{session_id}/summary",response_model=SummaryView,tags=["Review"])
def summary(session_id: str, request: Request, credential: Token):
    return svc(request).summary(session_id,credential)

def file_response(path: Path, protected: bool):
    mime={"png":"image/png","webp":"image/webp","jpg":"image/jpeg","jpeg":"image/jpeg",
          "u16":"application/octet-stream","bin":"application/octet-stream","npy":"application/octet-stream",
          "geojson":"application/geo+json","gif":"image/gif","tif":"image/tiff","tiff":"image/tiff"}
    headers={"Cache-Control":"private, no-store","Vary":"Authorization"} if protected else {"Cache-Control":"public, max-age=300"}
    return FileResponse(path,media_type=mime.get(path.suffix.lower().lstrip("."),"application/octet-stream"),headers=headers)

@router.get("/sessions/{session_id}/assets/{question_id}/{path:path}",tags=["Assets"])
def session_asset(session_id: str,question_id: str,path: str,request: Request,credential: Token):
    return file_response(svc(request).session_asset(session_id,credential,question_id,path),True)

@router.get("/tutorial/assets/{question_id}/{path:path}",tags=["Assets"])
def tutorial_asset(question_id: str,path: str,request: Request):
    return file_response(svc(request).tutorial_asset(question_id,path),False)

from ..core.official_maps import local_map_request, tianditu_overlay, official_manifest, read_country_file, official_overlay_manifest, read_overlay_file, cnmaps_preview_manifest, operator_cnmaps_manifest
from ..core.tianditu_cache import server_cache_config, valid_tile, TileError

@router.get("/maps/config",response_model=MapConfig,tags=["Maps"])
def maps_config(request: Request):
    import json, os
    maps_dir=request.app.state.settings.maps_dir
    preview=maps_dir/"dev_config.json"
    local=local_map_request(request)
    p=preview if local and os.getenv("GEOLENS_LOCAL_MAP_PREVIEW")=="1" and preview.is_file() else maps_dir/"config.json"
    try:
        value=json.loads(p.read_text(encoding="utf-8"))
    except (OSError,ValueError):
        value=json.loads((PROJECT_ROOT/"storage/maps/config.json").read_text(encoding="utf-8"))
    if value.get("status")=="development_preview" and (not local or os.getenv("GEOLENS_LOCAL_MAP_PREVIEW")!="1"):
        value={**value,"status":"development_placeholder","notice":"行政区划须依法授权和审图；本机预览未启用。"}
        value["layers"]={k:v for k,v in value.get("layers",{}).items() if k not in {"admin1","country_labels"}}
        value["layers"]["boundary"]="/api/v1/maps/assets/world.geojson"
    # Public global climatology is bundled in the repository, independent of
    # per-session storage or customized satellite/admin source configurations.
    climate_root=PROJECT_ROOT/"storage/maps"
    climate_asset="climate_kg_1991_2020_v2.geojson.gz"
    layers=dict(value.get("layers",{}))
    try:
        climate=json.loads((climate_root/"climate_kg_1991_2020_v2.sources.json").read_text(encoding="utf-8"))
        if climate.get("asset")==climate_asset and (climate_root/climate_asset).is_file():
            layers["climate"]="/api/v1/maps/assets/"+climate_asset
            overview="climate_kg_1991_2020_v2_overview.png"
            if climate.get("overview_asset")==overview and (climate_root/overview).is_file():
                layers["climate_overview"]="/api/v1/maps/assets/"+overview
            value.update(climate_classes=climate["classes"],climate_period=climate["period"],climate_source_url=climate["source_url"])
    except (OSError,ValueError,KeyError):
        pass
    if local:
        value.update(map_profile="local", practice_boundary_mode="local")
        candidate=cnmaps_preview_manifest()
        if candidate:
            for name in ("admin1","island_labels","country_labels","maritime","boundary","roads","administrative_raster","administrative_labels_raster"):
                layers.pop(name,None)
            for name in ("boundary","country_labels","maritime"):
                layers[name]="/api/v1/maps/cnmaps-preview/"+name+".geojson.gz"
            value.update(status="cnmaps_local_preview",practice_boundary_mode="cnmaps_preview",
                         notice="cnmaps 国家级候选图层（仅限本机测试，非官方审图）。",
                         attribution="cnmaps-data 1.1.2 · 高德 / 世界银行派生 · 未审图本机预览"+(" · 黄岩岛：中国政府2024年公布领海基线（海上参考）" if candidate[1].get("published_maritime_reference") else ""))
        elif os.getenv("GEOLENS_CNMAPS_PREVIEW_DIR"):
            for name in ("admin1","island_labels","country_labels","maritime","boundary","roads","administrative_raster","administrative_labels_raster"):
                layers.pop(name,None)
            value.update(status="cnmaps_preview_missing",practice_boundary_mode="unavailable",notice="候选数据不完整，已停用国界图层。")
    else:
        # No unreviewed border lines, country labels or practice polygons
        # are exposed in public mode, even if a legacy config points at them.
        layers={k:v for k,v in layers.items() if k in {"terrain","satellite_fallback","climate","climate_overview"}}
        layers["satellite_fallback"]="/api/v1/maps/assets/satellite_fallback.jpg"
        candidate=operator_cnmaps_manifest()
        cached=server_cache_config()
        configured=tianditu_overlay()
        value.update(map_profile="official",practice_boundary_mode="unavailable",status="official_pending",
                     notice="官方行政区图层尚未配置；未审核国界数据已停用。")
        value.pop("attribution",None)
        value.pop("sources",None)
        value.pop("glyphs",None)
        reviewed=official_overlay_manifest(request.app.state.settings.official_overlay_dir)
        if candidate:
            value.pop("map_review_number",None)
            value.pop("practice_review_number",None)
            for name in ("boundary","country_labels","maritime"):
                layers[name]="/api/v1/maps/cnmaps-operator/"+name+".geojson.gz"
            value.update(status="operator_vectors_configured",practice_boundary_mode="cnmaps_operator",
                         notice="部署者确认使用许可的社区矢量数据，仅供地理游戏参考，非天地图官方审图成果。",
                         attribution="cnmaps-data 1.1.2 · 高德 / 世界银行派生 · 社区矢量参考（非天地图）"+(" · 黄岩岛：中国政府2024年公布领海基线（海上参考）" if candidate[1].get("published_maritime_reference") else ""))
        elif reviewed:
            for name in reviewed["layers"]:
                layers[name]="/api/v1/maps/official-overlay/"+name
            value.update(status="official_vectors_configured",notice="部署者配置的官方来源、经审核授权的本地行政图层。",
                         attribution="官方地理信息数据（经部署者确认授权）",map_review_number=reviewed["review_number"])
        elif cached:
            review=cached[1]
            layers["administrative_raster"]="/api/v1/maps/tdt-tiles/ibo/{z}/{x}/{y}.png"
            layers["administrative_labels_raster"]="/api/v1/maps/tdt-tiles/cia/{z}/{x}/{y}.png"
            value.update(status="official_cached_configured",notice="天地图官方原始瓦片（共享HTTP缓存，按官方有效期）。",attribution="国家地理信息公共服务平台·天地图",map_review_number=review)
        elif configured:
            url,review=configured
            layers["administrative_raster"]=url
            labels=tianditu_overlay("cia")
            if labels:
                layers["administrative_labels_raster"]=labels[0]
            value.update(status="official_configured",notice="天地图原始全球境界与影像注记服务（按部署者提供的授权和审图号）。",
                         attribution="国家地理信息公共服务平台·天地图",map_review_number=review)
        if not candidate and (cached or configured or reviewed):
            manifest=official_manifest(request.app.state.settings.official_practice_dir)
            if manifest:
                value.update(practice_boundary_mode="official",practice_review_number=manifest["review_number"])
    value["layers"]={key:prefix(request)+name if isinstance(name,str) and name.startswith("/api/v1/") else name
                     for key,name in layers.items()}
    return value

@router.get("/maps/tdt-tiles/{layer}/{z}/{x}/{y}.png",tags=["Maps"])
def official_cached_tile(layer: str, z: int, x: int, y: int, request: Request):
    cached=server_cache_config()
    if local_map_request(request) or operator_cnmaps_manifest() or not cached or not valid_tile(layer,z,x,y):
        fail(404,"tile_unavailable","官方缓存瓦片不可用。")
    try:
        data,fresh_for,hit=request.app.state.tdt_cache.get(*cached,layer,z,x,y)
    except TileError as exc:
        import logging
        logging.getLogger("geolens").warning("Official tile unavailable: %s layer=%s z=%s",exc.reason,layer,z)
        fail(exc.status,exc.reason,"官方瓦片暂不可用，请稍后重试。")
    return Response(data, media_type="image/png", headers={"Cache-Control":f"public, max-age={fresh_for}" if fresh_for else "no-store","X-GeoLens-Tile-Cache":hit})

@router.get("/maps/assets/{name}",tags=["Maps"])
def map_asset(name: str, request: Request):
    import re
    practice_asset=bool(re.fullmatch(r"open_practice_boundary_v1_[0-9]{2}\.geojson\.gz",name))
    if not local_map_request(request) and (practice_asset or name.startswith(("open_","dev_")) or name in {"world.geojson","roads.geojson","admin1.geojson","country_labels.geojson"}):
        fail(404,"asset_not_found","未审核地图资源仅限本机预览。")
    if not practice_asset and name not in {"world.geojson","roads.geojson","terrain.png","satellite_fallback.jpg","admin1.geojson","country_labels.geojson","dev_world_borders.geojson.gz","dev_admin1.geojson.gz","dev_country_labels.geojson","open_world_borders.geojson.gz","open_admin1.geojson.gz","open_country_labels.geojson","climate_kg_1991_2020_v1.png","climate_kg_1991_2020_v2.geojson.gz","climate_kg_1991_2020_v2_overview.png"}:
        fail(404,"asset_not_found","地图资源不存在。")
    maps=(PROJECT_ROOT/"storage/maps" if practice_asset or name in {"climate_kg_1991_2020_v1.png","climate_kg_1991_2020_v2.geojson.gz","climate_kg_1991_2020_v2_overview.png"} else request.app.state.settings.maps_dir).resolve()
    p=(maps/name).resolve()
    if name=="satellite_fallback.jpg" and not p.is_file():
        maps=(PROJECT_ROOT/"storage/maps").resolve();p=(maps/name).resolve()
    if not p.is_relative_to(maps) or not p.is_file():
        fail(404,"asset_not_found","地图资源不存在。")
    if name.startswith("dev_"):
        import json, os
        try:
            config=json.loads((maps/"dev_config.json" if (maps/"dev_config.json").is_file() else maps/"config.json").read_text(encoding="utf-8"))
        except (OSError,ValueError):
            fail(404,"asset_not_found","地图资源不存在。")
        # Never serve optional unreviewed source assets unless a local preview
        # was explicitly enabled; do not expose through ordinary deployments.
        if config.get("status")!="development_preview" or os.getenv("GEOLENS_LOCAL_MAP_PREVIEW")!="1":
            fail(404,"asset_not_found","本地预览资源未启用。")
        if name.endswith(".gz"):
            return FileResponse(p,media_type="application/geo+json",headers={"Content-Encoding":"gzip","Cache-Control":"private, no-store"})
    if (name.startswith("open_") and name.endswith(".gz")) or name=="climate_kg_1991_2020_v2.geojson.gz":
        return FileResponse(p,media_type="application/geo+json",headers={"Content-Encoding":"gzip","Cache-Control":"private, no-store" if name.startswith("open_") else "public, max-age=86400"})
    response=file_response(p,False)
    # Public map assets can be reused from the browser cache across rounds.
    # Never cache optional local preview or any session-protected evidence.
    if name.startswith(("dev_","open_")) or name in {"world.geojson","roads.geojson","admin1.geojson","country_labels.geojson"}:
        response.headers["Cache-Control"]="private, no-store"
    else:
        response.headers["Cache-Control"]="public, max-age=86400"
    return response

@router.get("/maps/official-practice/{code}",tags=["Maps"])
def official_practice(code: str, request: Request):
    from fastapi.responses import Response
    if local_map_request(request) or not (tianditu_overlay() or official_overlay_manifest(request.app.state.settings.official_overlay_dir)):
        fail(404,"asset_not_found","正式国界数据未启用。")
    directory=request.app.state.settings.official_practice_dir
    manifest=official_manifest(directory)
    if not manifest or code not in manifest["countries"]:
        fail(404,"asset_not_found","正式国界数据未启用。")
    try:
        payload=read_country_file(directory,code,manifest["countries"][code])
    except (OSError,ValueError,TypeError):
        fail(404,"asset_not_found","正式国界数据校验失败。")
    return Response(payload,media_type="application/geo+json",headers={"Cache-Control":"private, no-store"})

@router.get("/maps/official-overlay/{name}",tags=["Maps"])
def official_overlay_asset(name: str, request: Request):
    from fastapi.responses import Response
    if local_map_request(request):
        fail(404,"asset_not_found","正式行政图层未启用。")
    directory=request.app.state.settings.official_overlay_dir
    manifest=official_overlay_manifest(directory)
    if not manifest or name not in manifest["layers"]:
        fail(404,"asset_not_found","正式行政图层未启用。")
    try:
        payload=read_overlay_file(directory,name,manifest["layers"][name])
    except (OSError,ValueError,TypeError):
        fail(404,"asset_not_found","正式行政图层校验失败。")
    return Response(payload,media_type="application/geo+json",headers={"Cache-Control":"private, max-age=3600"})


@router.get("/maps/cnmaps-preview/{name}",tags=["Maps"])
def cnmaps_preview_asset(name: str,request: Request):
    import hashlib
    if not local_map_request(request):
        fail(404,"asset_not_found","国界候选数据仅限本机预览。")
    candidate=cnmaps_preview_manifest()
    if not candidate or name not in candidate[1]["files"]:
        fail(404,"asset_not_found","候选图层未启用。")
    directory,manifest=candidate
    try:
        path=(directory/name).resolve()
        if not path.is_relative_to(directory) or path.stat().st_size>35_000_000:
            raise ValueError("Invalid preview path")
        if hashlib.sha256(path.read_bytes()).hexdigest()!=manifest["files"][name]:
            raise ValueError("Invalid preview checksum")
    except (OSError,ValueError):
        fail(404,"asset_not_found","候选图层校验失败。")
    return FileResponse(path,media_type="application/geo+json",headers={"Content-Encoding":"gzip","Cache-Control":"private, no-store"})


@router.get("/maps/cnmaps-operator/{name}",tags=["Maps"])
def cnmaps_operator_asset(name: str,request: Request):
    import hashlib
    if local_map_request(request) or request.app.state.settings.map_profile!="official":
        fail(404,"asset_not_found","社区矢量数据未启用。")
    candidate=operator_cnmaps_manifest()
    if not candidate or name not in candidate[1]["files"]:
        fail(404,"asset_not_found","社区矢量数据未启用。")
    directory,manifest=candidate
    try:
        path=(directory/name).resolve()
        if not path.is_relative_to(directory) or path.stat().st_size>35_000_000:
            raise ValueError("Invalid operator path")
        if hashlib.sha256(path.read_bytes()).hexdigest()!=manifest["files"][name]:
            raise ValueError("Invalid operator checksum")
    except (OSError,ValueError):
        fail(404,"asset_not_found","社区矢量数据校验失败。")
    return FileResponse(path,media_type="application/geo+json",headers={"Content-Encoding":"gzip","Cache-Control":"public, max-age=86400"})
