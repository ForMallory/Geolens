from pathlib import Path
from typing import Annotated
from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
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

@router.get("/maps/config",response_model=MapConfig,tags=["Maps"])
def maps_config(request: Request):
    import json, os
    maps_dir=request.app.state.settings.maps_dir
    preview=maps_dir/"dev_config.json"
    p=preview if os.getenv("GEOLENS_LOCAL_MAP_PREVIEW")=="1" and preview.is_file() else maps_dir/"config.json"
    try:
        value=json.loads(p.read_text(encoding="utf-8"))
    except (OSError,ValueError):
        return {"status":"development_placeholder","notice":"世界地图数据尚未导入。","layers":{}}
    if value.get("status")=="development_preview" and os.getenv("GEOLENS_LOCAL_MAP_PREVIEW")!="1":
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
    value["layers"]={key:prefix(request)+name if isinstance(name,str) and name.startswith("/api/v1/") else name
                     for key,name in layers.items()}
    return value

@router.get("/maps/assets/{name}",tags=["Maps"])
def map_asset(name: str, request: Request):
    import re
    practice_asset=bool(re.fullmatch(r"open_practice_boundary_v1_[0-9]{2}\.geojson\.gz",name))
    if not practice_asset and name not in {"world.geojson","roads.geojson","terrain.png","satellite_fallback.jpg","admin1.geojson","country_labels.geojson","dev_world_borders.geojson.gz","dev_admin1.geojson.gz","dev_country_labels.geojson","open_world_borders.geojson.gz","open_admin1.geojson.gz","open_country_labels.geojson","climate_kg_1991_2020_v1.png","climate_kg_1991_2020_v2.geojson.gz","climate_kg_1991_2020_v2_overview.png"}:
        fail(404,"asset_not_found","地图资源不存在。")
    maps=(PROJECT_ROOT/"storage/maps" if practice_asset or name in {"climate_kg_1991_2020_v1.png","climate_kg_1991_2020_v2.geojson.gz","climate_kg_1991_2020_v2_overview.png"} else request.app.state.settings.maps_dir).resolve()
    p=(maps/name).resolve()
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
        return FileResponse(p,media_type="application/geo+json",headers={"Content-Encoding":"gzip","Cache-Control":"public, max-age=86400"})
    response=file_response(p,False)
    # Public map assets can be reused from the browser cache across rounds.
    # Never cache optional local preview or any session-protected evidence.
    if name.startswith("dev_"):
        response.headers["Cache-Control"]="private, no-store"
    else:
        response.headers["Cache-Control"]="public, max-age=86400"
    return response
