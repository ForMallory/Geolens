"""GeoLens HTTP server. No online AI inference, only authorized offline resources."""
from collections import defaultdict,deque
from contextlib import asynccontextmanager
import logging
import sqlite3
from threading import Lock
from time import monotonic
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException
from .api.router import router
from .core.config import PROJECT_ROOT, Settings
from .core.official_maps import tianditu_overlay, operator_cnmaps_manifest
from .core.tianditu_cache import TileCache, server_cache_config
from .repositories.db import init_db
from .services.game import GameService

logger=logging.getLogger("geolens")
class RateLimiter:
    def __init__(self,limit):
        self.limit=limit
        self.history=defaultdict(deque)
        self.lock=Lock()
    def allowed(self,key):
        if self.limit <= 0:
            return True
        now=monotonic()
        with self.lock:
            if len(self.history)>5000:
                self.history={k:v for k,v in self.history.items() if v and v[-1]>now-60}
                self.history=defaultdict(deque,self.history)
                if len(self.history)>10000:
                    return False
            bucket=self.history[key]
            while bucket and bucket[0]<=now-60:
                bucket.popleft()
            if len(bucket)>=self.limit:
                return False
            bucket.append(now)
            return True

def create_app(settings: Settings | None=None):
    settings=settings or Settings()
    if settings.distance_decay_km<=0 or settings.sessions_ttl_seconds<=0:
        raise ValueError("Positive session TTL and decay distance are required")
    @asynccontextmanager
    async def lifespan(app):
        init_db(settings)
        try:
            yield
        finally:
            app.state.tdt_cache.close()
    app=FastAPI(title="GeoLens Offline Vision Game API",version="1.0.0",
                description="会话凭证、离线视觉资源权限、EP 与评分由后端管理。",lifespan=lifespan,
                docs_url="/docs",redoc_url="/redoc",openapi_url="/openapi.json")
    app.state.settings=settings
    app.state.game=GameService(settings)
    app.state.tdt_cache=TileCache(settings.maps_dir/"tianditu-http-cache.sqlite3")
    limiter=RateLimiter(settings.rate_limit)
    start_limiter=RateLimiter(max(1,min(30,settings.rate_limit)) if settings.rate_limit>0 else 0)
    app.add_middleware(CORSMiddleware,allow_origins=list(settings.cors_origins),allow_credentials=False,
                       allow_methods=["GET","POST","OPTIONS"],allow_headers=["Authorization","Content-Type"])

    @app.middleware("http")
    async def protect(request: Request, call_next):
        path=request.url.path
        root_path=request.scope.get("root_path","")
        if root_path and path.startswith(root_path):
            path=path[len(root_path):]
        if path.startswith("/api/v1/") and not path.startswith(("/api/v1/maps/assets", "/api/v1/maps/tdt-tiles/", "/api/v1/maps/cnmaps-operator/")) and request.method!="OPTIONS":
            if request.method=="POST":
                claimed=request.headers.get("content-length")
                if claimed is not None:
                    try:
                        too_large=int(claimed)>65536 or int(claimed)<0
                    except ValueError:
                        too_large=True
                    if too_large:
                        return JSONResponse(status_code=413,content={"detail":{"code":"body_too_large","message":"请求内容过大。"}},headers={"Cache-Control":"no-store"})
            # Do not trust an unverified X-Forwarded-For from clients.
            client=request.client.host if request.client else "unknown"
            creating=path=="/api/v1/sessions" and request.method=="POST"
            if not limiter.allowed(client) or (creating and not start_limiter.allowed(client)):
                return JSONResponse(status_code=429,content={"detail":{"code":"rate_limited","message":"请求过于频繁，请稍后重试。"}},headers={"Retry-After":"60","Cache-Control":"no-store"})
        response=await call_next(request)
        response.headers.setdefault("X-Content-Type-Options","nosniff")
        response.headers.setdefault("X-Frame-Options","DENY")
        # The authorized TianDiTu browser application verifies the requesting
        # site from Referer. Only the SPA document needs to send its origin;
        # preserve no-referrer for API responses and other resources.
        browser_map=(settings.map_profile=="official" and
                     response.headers.get("content-type","").startswith("text/html") and
                     path not in ("/docs","/redoc") and server_cache_config() is None and operator_cnmaps_manifest() is None and tianditu_overlay() is not None)
        response.headers.setdefault("Referrer-Policy","strict-origin-when-cross-origin" if browser_map else "no-referrer")
        if path.startswith("/api/v1/"):
            response.headers.setdefault("Cache-Control","no-store")
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(req,exc):
        fields=[".".join(str(x) for x in item.get("loc",[])) for item in exc.errors()]
        return JSONResponse(status_code=422,content={"detail":{"code":"invalid_input","message":"请求参数无效。","fields":fields}},headers={"Cache-Control":"no-store"})

    @app.exception_handler(HTTPException)
    async def http_error(req,exc):
        detail=exc.detail if isinstance(exc.detail,dict) else {"code":"http_error","message":"请求不存在或不可用。"}
        return JSONResponse(status_code=exc.status_code,content={"detail":detail},headers={**(exc.headers or {}),"Cache-Control":"no-store"})

    @app.exception_handler(sqlite3.Error)
    async def database_error(req,exc):
        logger.warning("Database unavailable: %s",type(exc).__name__)
        return JSONResponse(status_code=503,content={"detail":{"code":"storage_unavailable","message":"数据服务忙，请重试。"}},headers={"Cache-Control":"no-store"})

    app.include_router(router)

    # Serve only compiled browser files. Never mount storage or repository root.
    dist=(PROJECT_ROOT/"frontend"/"dist").resolve()
    @app.get("/{relative_path:path}",include_in_schema=False)
    def frontend(relative_path: str):
        if relative_path.startswith(("api/","storage/","datasets/","backend/")) or "\\" in relative_path or ".." in relative_path.split("/"):
            return JSONResponse(status_code=404,content={"detail":{"code":"not_found","message":"资源不存在。"}})
        f=(dist/relative_path).resolve()
        if f.is_relative_to(dist) and f.is_file():
            return FileResponse(f)
        if (dist/"index.html").is_file() and PathSuffix(relative_path)=="":
            return FileResponse(dist/"index.html")
        if not relative_path:
            return JSONResponse({"service":"GeoLens","message":"前端尚未构建，请启动 Vite 或运行 npm run build。","docs":"/docs"})
        return JSONResponse(status_code=404,content={"detail":{"code":"not_found","message":"资源不存在。"}})
    return app

def PathSuffix(p):
    from pathlib import PurePosixPath
    return PurePosixPath(p).suffix

app=create_app()
