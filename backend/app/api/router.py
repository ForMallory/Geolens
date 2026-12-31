from pathlib import Path
from typing import Annotated
from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from ..core.errors import fail
from ..schemas.game import (
    CreatedSession, HealthView, MapConfig, NextRequest, QuestionRequest, QuestionView,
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
    import json
    p=request.app.state.settings.maps_dir/"config.json"
    try:
        value=json.loads(p.read_text(encoding="utf-8"))
    except (OSError,ValueError):
        return {"status":"development_placeholder","notice":"世界地图数据尚未导入。","layers":{}}
    layers=value.get("layers",{})
    value["layers"]={key:prefix(request)+name if isinstance(name,str) and name.startswith("/api/v1/") else name
                     for key,name in layers.items()}
    return value

@router.get("/maps/assets/{name}",tags=["Maps"])
def map_asset(name: str, request: Request):
    if name not in {"world.geojson","roads.geojson","terrain.png"}:
        fail(404,"asset_not_found","地图资源不存在。")
    maps=request.app.state.settings.maps_dir.resolve()
    p=(maps/name).resolve()
    if not p.is_relative_to(maps) or not p.is_file():
        fail(404,"asset_not_found","地图资源不存在。")
    return file_response(p,False)
