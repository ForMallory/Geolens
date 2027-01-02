"""Explicit map-source policy for public deployments.

No developer credential is bundled or borrowed. A configured review number is
operator-supplied provenance, not a guarantee that the composite map is approved.
"""
from __future__ import annotations
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote, urlparse
import hashlib
import ipaddress
import json
import os
import re

from .config import PROJECT_ROOT

def _loopback(value: str | None) -> bool:
    if not value:
        return False
    if value == "localhost":
        return True
    try:
        return ipaddress.ip_address(value).is_loopback
    except ValueError:
        return False

def local_map_request(request) -> bool:
    """Private localhost preview only. A public reverse-proxy Host disables it."""
    return (
        request.app.state.settings.map_profile == "local"
        and _loopback(request.url.hostname)
        and request.client is not None
        and _loopback(request.client.host)
        and not request.headers.get("x-forwarded-host")
        and not request.headers.get("forwarded")
        and not request.headers.get("x-forwarded-for")
        and not request.headers.get("x-real-ip")
    )

def review_number(value: str | None) -> str | None:
    if not value:
        return None
    # The exact number applicable to the service must be supplied from its
    # authorization/review record; do not infer it from another website.
    v=value.strip()
    return v if re.fullmatch(r"GS[（(]\d{4}[）)]\s*\d{1,8}号",v) else None

def tianditu_overlay(layer: str = "ibo") -> tuple[str,str] | None:
    if layer not in {"ibo", "cia"}:
        raise ValueError("Unsupported official raster layer")
    key=os.getenv("GEOLENS_TIANDITU_BROWSER_KEY","").strip()
    review=review_number(os.getenv("GEOLENS_TIANDITU_REVIEW_NUMBER"))
    if not review or not re.fullmatch(r"[A-Za-z0-9_-]{16,128}",key):
        return None
    # WMTS global boundary / imagery annotation, Web Mercator, requesting the original tiles
    # directly from the national platform. No proxying, resampling or
    # third-party tokens. The browser application Key is origin-restricted.
    url=(f"https://t0.tianditu.gov.cn/{layer}_w/wmts?"
         f"SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER={layer}&STYLE=default"
         "&TILEMATRIXSET=w&FORMAT=tiles&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}"
         "&tk="+quote(key,safe=""))
    return url,review

def expected_country_ids() -> set[str]:
    data=json.loads((PROJECT_ROOT/"frontend/src/data/capitalQuestions.json").read_text(encoding="utf-8"))
    return {item["id"] for item in data}

def _source_is_official(url: str) -> bool:
    u=urlparse(url)
    h=(u.hostname or "").lower()
    roots=("mnr.gov.cn","ngcc.cn","webmap.cn","tianditu.gov.cn")
    return u.scheme=="https" and any(h==root or h.endswith("."+root) for root in roots)

@lru_cache(maxsize=8)
def _validated_manifest(path_string: str, mtime: int, size: int):
    p=Path(path_string)
    value=json.loads(p.read_text(encoding="utf-8"))
    if not (_source_is_official(value.get("source","")) and review_number(value.get("review_number"))):
        raise ValueError("Missing official provenance or review number")
    if not isinstance(value.get("authorization_reference"),str) or not value["authorization_reference"].strip():
        raise ValueError("Missing authorized use reference")
    if value.get("coordinate_system")!="EPSG:4326" or value.get("geometry_scope")!="country_land":
        raise ValueError("Unexpected coordinate system or geometry scope")
    files=value.get("countries")
    if not isinstance(files,dict) or set(files)!=expected_country_ids():
        raise ValueError("The bundle must contain the exact 195-country whitelist")
    for code,sha in files.items():
        if not isinstance(sha,str) or not re.fullmatch(r"[a-f0-9]{64}",sha):
            raise ValueError("Invalid country checksum")
        read_country_file(p.parent,code,sha)
    return value

def read_country_file(directory: Path, code: str, sha: str) -> bytes:
    if not re.fullmatch(r"[A-Z]{2}",code):
        raise ValueError("Invalid country ID")
    p=(directory/(code+".geojson")).resolve()
    if not p.is_relative_to(directory.resolve()) or not p.is_file() or p.stat().st_size>25_000_000:
        raise ValueError("Missing or invalid country geometry")
    content=p.read_bytes()
    if hashlib.sha256(content).hexdigest()!=sha:
        raise ValueError("Country geometry checksum mismatch")
    document=json.loads(content)
    if document.get("type")!="FeatureCollection" or len(document.get("features",[]))!=1:
        raise ValueError("Expected one country feature")
    feature=document["features"][0]
    g=feature.get("geometry",{})
    if feature.get("properties",{}).get("id")!=code or g.get("type")!="MultiPolygon" or not g.get("coordinates"):
        raise ValueError("Invalid country geometry")
    return content

def official_manifest(directory: Path):
    """Structure/integrity check only; source and authorization remain the
    operator's responsibility. A metadata declaration never substitutes review."""
    p=directory/"manifest.json"
    try:
        stats=p.stat()
        return _validated_manifest(str(p.resolve()),stats.st_mtime_ns,stats.st_size)
    except (OSError,ValueError,AttributeError,TypeError,KeyError):
        return None

# No-key route for datasets lawfully obtained from official sources and reviewed
# as a map product. Separate source layers preserve sea/island representation;
# do not opportunistically substitute bundled Natural Earth layers.
OVERLAY_LAYERS=("boundary","admin1","country_labels","maritime","island_labels")

def read_overlay_file(directory: Path, name: str, sha: str) -> bytes:
    if name not in OVERLAY_LAYERS or not re.fullmatch(r"[a-f0-9]{64}",sha):
        raise ValueError("Invalid overlay identifier/checksum")
    p=(directory/(name+".geojson")).resolve()
    if not p.is_relative_to(directory.resolve()) or not p.is_file() or p.stat().st_size>35_000_000:
        raise ValueError("Missing or invalid overlay")
    content=p.read_bytes()
    if hashlib.sha256(content).hexdigest()!=sha:
        raise ValueError("Overlay checksum mismatch")
    document=json.loads(content)
    fs=document.get("features")
    allowed={"LineString","MultiLineString"} if name in ("boundary","admin1","maritime") else {"Point"}
    if document.get("type")!="FeatureCollection" or not isinstance(fs,list) or not fs:
        raise ValueError("Invalid or empty authorized layer")
    if any(f.get("geometry",{}).get("type") not in allowed for f in fs):
        raise ValueError("Unexpected geometry type")
    return content

@lru_cache(maxsize=8)
def _validated_overlay(path_string: str, mtime: int, size: int):
    p=Path(path_string);value=json.loads(p.read_text(encoding="utf-8"))
    if not (_source_is_official(value.get("source","")) and review_number(value.get("review_number"))):
        raise ValueError("Missing official provenance or review number")
    if not isinstance(value.get("authorization_reference"),str) or not value["authorization_reference"].strip():
        raise ValueError("Missing authorized use reference")
    if value.get("coordinate_system")!="EPSG:4326":
        raise ValueError("Expected WGS84 longitude/latitude data")
    files=value.get("layers")
    if not isinstance(files,dict) or set(files)!=set(OVERLAY_LAYERS):
        raise ValueError("All five reviewed geographical layers are required")
    for name,sha in files.items():
        read_overlay_file(p.parent,name,sha)
    return value

def official_overlay_manifest(directory: Path):
    p=directory/"manifest.json"
    try:
        stats=p.stat()
        return _validated_overlay(str(p.resolve()),stats.st_mtime_ns,stats.st_size)
    except (OSError,ValueError,AttributeError,TypeError,KeyError):
        return None

def cnmaps_preview_manifest():
    """Optional unreviewed, loopback-only candidate; never a public map."""
    raw=os.getenv("GEOLENS_CNMAPS_PREVIEW_DIR","").strip()
    if not raw:return None
    directory=Path(raw).resolve()
    try:
        data=json.loads((directory/"manifest.json").read_text(encoding="utf-8"))
        expected={x+".geojson.gz" for x in expected_country_ids()}|{"boundary.geojson.gz","country_labels.geojson.gz","maritime.geojson.gz"}
        if data.get("profile")!="unreviewed_local_preview" or data.get("version")!="1.1.2" or data.get("coordinate_system")!="EPSG:4326" or data.get("country_count")!=195 or set(data["files"])!=expected:
            return None
        if any(not re.fullmatch(r"[a-f0-9]{64}",h) or not (directory/n).is_file() for n,h in data["files"].items()):return None
        return directory,data
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return None

def operator_cnmaps_manifest():
    """Explicit operator declaration for public usage, not verified official review."""
    if os.getenv("GEOLENS_CNMAPS_PUBLIC_AUTHORIZED") != "1":
        return None
    candidate=cnmaps_preview_manifest()
    if not candidate or candidate[1].get("source")!="https://github.com/cnmetlab/cnmaps-data":
        return None
    return candidate
