"""Smoke test real bundled NASA asset and explicit guard for local dev GIS assets."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import gzip
import hashlib
import json
import shutil
import unittest
from fastapi.testclient import TestClient
from PIL import Image
from backend.app.core.config import PROJECT_ROOT,Settings
from backend.app.main import create_app

class MapSourceTests(unittest.TestCase):
    def test_satellite_fallback_metadata_and_served_image(self):
        source=PROJECT_ROOT/"storage/maps"
        metadata=json.loads((source/"satellite_fallback.sources.json").read_text())
        raw=(source/"satellite_fallback.jpg").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),metadata["sha256"])
        self.assertEqual(len(metadata["source_tiles"]),16)
        self.assertEqual(Image.open(BytesIO(raw)).size,(1024,1024))
        with TemporaryDirectory() as directory:
            storage=Path(directory)
            maps=storage/"maps";maps.mkdir()
            for name in ["config.json","satellite_fallback.jpg"]:
                shutil.copyfile(source/name,maps/name)
            with TestClient(create_app(Settings(storage=storage,rate_limit=0,map_profile="local")),base_url="http://127.0.0.1",client=("127.0.0.1",50000)) as client:
                config=client.get("/api/v1/maps/config").json()
                self.assertEqual(config["status"],"public_domain_educational")
                r=client.get(config["layers"]["satellite_fallback"])
                self.assertEqual(r.status_code,200)
                self.assertEqual(r.headers["content-type"],"image/jpeg")
                self.assertEqual(r.headers["cache-control"],"public, max-age=86400")
                self.assertEqual(r.content,raw)
    def test_public_global_climate_on_existing_custom_storage(self):
        source=PROJECT_ROOT/"storage/maps"
        meta=json.loads((source/"climate_kg_1991_2020_v2.sources.json").read_text(encoding="utf-8"))
        raw=(source/meta["asset"]).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),meta["sha256"])
        self.assertEqual(meta["license"],"CC BY 4.0")
        self.assertEqual(meta["period"],"1991–2020")
        geometry=json.loads(gzip.decompress(raw))
        self.assertEqual(geometry["type"],"FeatureCollection")
        expected={c["code"] for c in meta["classes"]}
        self.assertEqual(len(expected),30)
        self.assertEqual({f["properties"]["code"] for f in geometry["features"]},expected)
        self.assertTrue(all(f["geometry"]["type"] in ("Polygon","MultiPolygon") for f in geometry["features"]))
        with TemporaryDirectory() as directory:
            storage=Path(directory);maps=storage/"maps";maps.mkdir()
            shutil.copyfile(source/"config.json",maps/"config.json")
            with TestClient(create_app(Settings(storage=storage,rate_limit=0,map_profile="local")),base_url="http://127.0.0.1",client=("127.0.0.1",50000)) as client:
                config=client.get("/api/v1/maps/config").json()
                self.assertEqual(config["climate_classes"],meta["classes"])
                resp=client.get(config["layers"]["climate"])
                self.assertEqual(resp.status_code,200)
                self.assertEqual(resp.headers["content-type"],"application/geo+json")
                self.assertEqual(resp.headers["content-encoding"],"gzip")
                self.assertEqual(resp.headers["cache-control"],"public, max-age=86400")
                self.assertEqual(resp.json(),geometry)
                overview=client.get(config["layers"]["climate_overview"])
                self.assertEqual(overview.status_code,200)
                self.assertEqual(hashlib.sha256(overview.content).hexdigest(),meta["overview_sha256"])
                self.assertEqual(Image.open(BytesIO(overview.content)).size,(2048,2048))
    def test_public_domain_admin_overlay_assets(self):
        source=PROJECT_ROOT/"storage/maps"
        manifest=json.loads((source/"open_admin_overlay.sources.json").read_text())
        with TemporaryDirectory() as directory:
            storage=Path(directory);maps=storage/"maps";maps.mkdir()
            shutil.copyfile(source/"config.json",maps/"config.json")
            for name,info in manifest["outputs"].items():
                raw=(source/name).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(),info["sha256"])
                shutil.copyfile(source/name,maps/name)
            with TestClient(create_app(Settings(storage=storage,rate_limit=0,map_profile="local")),base_url="http://127.0.0.1",client=("127.0.0.1",50000)) as client:
                config=client.get("/api/v1/maps/config").json()
                self.assertEqual(config["status"],"public_domain_educational")
                for field in ("boundary","admin1","country_labels"):
                    resp=client.get(config["layers"][field])
                    self.assertEqual(resp.status_code,200)
                    data=resp.json()
                    name=config["layers"][field].rsplit("/",1)[-1]
                    self.assertEqual(len(data["features"]),manifest["outputs"][name]["features"])
                    if field=="country_labels":
                        self.assertTrue(all(x["properties"]["level"]=="country" for x in data["features"]))
                        self.assertFalse(any(x["properties"]["code"] in ("HKG","MAC","TWN") for x in data["features"]))
    def test_practice_boundaries_are_public_and_exact_whitelist(self):
        source=PROJECT_ROOT/"storage/maps"
        meta=json.loads((source/"open_practice_boundary_v1.sources.json").read_text())
        index=json.loads((PROJECT_ROOT/"frontend/src/data/practiceBoundaryIndex.json").read_text())
        questions=json.loads((PROJECT_ROOT/"frontend/src/data/capitalQuestions.json").read_text())
        self.assertEqual(set(index),{q["id"] for q in questions})
        self.assertEqual(len(index),195)
        with TemporaryDirectory() as directory:
            storage=Path(directory);(storage/"maps").mkdir()
            with TestClient(create_app(Settings(storage=storage,rate_limit=0,map_profile="local")),base_url="http://127.0.0.1",client=("127.0.0.1",50000)) as client:
                seen=set()
                for name,info in meta["outputs"].items():
                    raw=(source/name).read_bytes()
                    self.assertEqual(hashlib.sha256(raw).hexdigest(),info["sha256"])
                    response=client.get("/api/v1/maps/assets/"+name)
                    self.assertEqual(response.status_code,200)
                    self.assertEqual(response.headers["content-encoding"],"gzip")
                    self.assertEqual(response.headers["cache-control"],"private, no-store")
                    for f in response.json()["features"]:
                        code=f["properties"]["id"]
                        self.assertNotIn(code,seen)
                        seen.add(code);self.assertEqual(index[code],name)
                        self.assertEqual(f["geometry"]["type"],"MultiPolygon")
                self.assertEqual(seen,set(index))
                self.assertEqual(client.get("/api/v1/maps/assets/open_practice_boundary_v1_99.geojson.gz").status_code,404)

    def test_local_preview_not_served_by_default(self):
        source=PROJECT_ROOT/"storage/maps/config.json"
        with TemporaryDirectory() as directory:
            storage=Path(directory);maps=storage/"maps";maps.mkdir()
            config=json.loads(source.read_text())
            config["status"]="development_preview"
            config["layers"].update({"boundary":"/api/v1/maps/assets/dev_world_borders.geojson.gz","admin1":"/api/v1/maps/assets/dev_admin1.geojson.gz","country_labels":"/api/v1/maps/assets/dev_country_labels.geojson"})
            (maps/"config.json").write_text(source.read_text())
            (maps/"dev_config.json").write_text(json.dumps(config))
            # A tiny fixture is only for exercising access rejection; never shown as map data.
            (maps/"dev_country_labels.geojson").write_text('{"type":"FeatureCollection","features":[]}')
            with patch.dict("os.environ",{"GEOLENS_LOCAL_MAP_PREVIEW":"0","GEOLENS_TIANDITU_BROWSER_KEY":"","GEOLENS_TIANDITU_REVIEW_NUMBER":""}):
                with TestClient(create_app(Settings(storage=storage,rate_limit=0))) as client:
                    result=client.get("/api/v1/maps/config").json()
                    self.assertEqual(result["status"],"official_pending")
                    self.assertNotIn("country_labels",result["layers"])
                    self.assertEqual(result["practice_boundary_mode"],"unavailable")
                    for name in ("world.geojson","open_world_borders.geojson.gz","open_practice_boundary_v1_00.geojson.gz"):
                        self.assertEqual(client.get("/api/v1/maps/assets/"+name).status_code,404)
                    self.assertEqual(client.get("/api/v1/maps/assets/dev_country_labels.geojson").status_code,404)
            with patch.dict("os.environ",{"GEOLENS_LOCAL_MAP_PREVIEW":"1"}):
                with TestClient(create_app(Settings(storage=storage,rate_limit=0,map_profile="local")),base_url="http://127.0.0.1",client=("127.0.0.1",50000)) as client:
                    self.assertEqual(client.get("/api/v1/maps/config").json()["status"],"development_preview")
                    self.assertEqual(client.get("/api/v1/maps/assets/dev_country_labels.geojson").status_code,200)

    def test_public_host_never_serves_local_boundaries(self):
        with TemporaryDirectory() as directory:
            settings=Settings(storage=Path(directory),rate_limit=0,map_profile="local")
            with TestClient(create_app(settings),base_url="http://127.0.0.1",client=("127.0.0.1",12345)) as c:
                for headers in ({"host":"example.test"},{"x-forwarded-for":"203.0.113.2"}):
                    data=c.get("/api/v1/maps/config",headers=headers).json()
                    self.assertEqual(data["map_profile"],"official")
                    self.assertEqual(c.get("/api/v1/maps/assets/open_practice_boundary_v1_00.geojson.gz",headers=headers).status_code,404)

    def test_official_service_config_requires_both_fields(self):
        with TemporaryDirectory() as directory:
            settings=Settings(storage=Path(directory),rate_limit=0)
            # These are synthetic configuration fixtures, not live credentials or approval.
            with TestClient(create_app(settings)) as c:
                with patch.dict("os.environ",{"GEOLENS_TIANDITU_BROWSER_KEY":"test_only_key_123456","GEOLENS_TIANDITU_REVIEW_NUMBER":""}):
                    self.assertEqual(c.get("/api/v1/maps/config").json()["status"],"official_pending")
                with patch.dict("os.environ",{"GEOLENS_TIANDITU_BROWSER_KEY":"test_only_key_123456","GEOLENS_TIANDITU_REVIEW_NUMBER":"GS(2027)0号"}):
                    data=c.get("/api/v1/maps/config").json()
                    self.assertEqual(data["status"],"official_configured")
                    self.assertIn("tianditu.gov.cn/ibo_w/wmts?",data["layers"]["administrative_raster"])
                    self.assertIn("TILEMATRIX={z}&TILEROW={y}&TILECOL={x}",data["layers"]["administrative_raster"])
                    labels=data["layers"]["administrative_labels_raster"]
                    self.assertIn("tianditu.gov.cn/cia_w/wmts?",labels)
                    self.assertIn("LAYER=cia&STYLE=default",labels)
                    self.assertIn("TILEMATRIX={z}&TILEROW={y}&TILECOL={x}",labels)
                    self.assertEqual(data["practice_boundary_mode"],"unavailable")

    def test_official_browser_map_sends_origin_only_to_cross_origin_tiles(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            dist=root/"frontend"/"dist";dist.mkdir(parents=True)
            (dist/"index.html").write_text("<!doctype html><title>GeoLens</title>")
            settings=Settings(storage=root/"storage",rate_limit=0,map_profile="official")
            # No external calls: synthetic configuration tests response headers.
            with patch("backend.app.main.PROJECT_ROOT",root):
                with TestClient(create_app(settings),base_url="https://geolens.test",root_path="/geolens") as c:
                    with patch.dict("os.environ",{"GEOLENS_TIANDITU_BROWSER_KEY":"test_only_key_123456","GEOLENS_TIANDITU_REVIEW_NUMBER":""}):
                        self.assertEqual(c.get("/").headers["Referrer-Policy"],"no-referrer")
                    with patch.dict("os.environ",{"GEOLENS_TIANDITU_BROWSER_KEY":"test_only_key_123456","GEOLENS_TIANDITU_REVIEW_NUMBER":"GS(2027)0号"}):
                        self.assertEqual(c.get("/").headers["Referrer-Policy"],"strict-origin-when-cross-origin")
                        self.assertEqual(c.get("/api/v1/maps/config").headers["Referrer-Policy"],"no-referrer")
                        self.assertEqual(c.get("/docs").headers["Referrer-Policy"],"no-referrer")

    def test_cnmaps_preview_is_local_only_with_checksum(self):
        from backend.app.core.official_maps import expected_country_ids
        with TemporaryDirectory() as d:
            storage=Path(d);preview=storage/"candidate";preview.mkdir()
            # Synthetic data tests the access and integrity gate only.
            raw=gzip.compress(b'{"type":"FeatureCollection","features":[]}')
            names={x+".geojson.gz" for x in expected_country_ids()}|{"boundary.geojson.gz","country_labels.geojson.gz","maritime.geojson.gz"}
            for name in names:(preview/name).write_bytes(raw)
            (preview/"manifest.json").write_text(json.dumps({"profile":"unreviewed_local_preview","version":"1.1.2","coordinate_system":"EPSG:4326","country_count":195,"files":{n:hashlib.sha256(raw).hexdigest() for n in names}}))
            with patch.dict("os.environ",{"GEOLENS_CNMAPS_PREVIEW_DIR":str(preview)}):
                with TestClient(create_app(Settings(storage=storage,rate_limit=0,map_profile="local")),base_url="http://127.0.0.1",client=("127.0.0.1",50000)) as c:
                    config=c.get("/api/v1/maps/config").json()
                    self.assertEqual(config["status"],"cnmaps_local_preview")
                    self.assertEqual(config["practice_boundary_mode"],"cnmaps_preview")
                    self.assertNotIn("admin1",config["layers"])
                    href=config["layers"]["boundary"]
                    self.assertEqual(c.get(href).status_code,200)
                    self.assertEqual(c.get(href,headers={"host":"public.test"}).status_code,404)
                    (preview/"boundary.geojson.gz").write_bytes(b"altered")
                    self.assertEqual(c.get(href).status_code,404)
                with TestClient(create_app(Settings(storage=storage,rate_limit=0,map_profile="official"))) as c:
                    self.assertEqual(c.get("/api/v1/maps/cnmaps-preview/CN.geojson.gz").status_code,404)
                    self.assertNotEqual(c.get("/api/v1/maps/config").json()["status"],"cnmaps_local_preview")

    def test_cnmaps_operator_requires_explicit_authorization_and_no_official_review_claim(self):
        from backend.app.core.official_maps import expected_country_ids
        with TemporaryDirectory() as directory:
            storage=Path(directory);source=storage/"candidate";source.mkdir()
            raw=gzip.compress(b'{"type":"FeatureCollection","features":[]}')
            names={x+".geojson.gz" for x in expected_country_ids()}|{"boundary.geojson.gz","country_labels.geojson.gz","maritime.geojson.gz"}
            for name in names:(source/name).write_bytes(raw)
            (source/"manifest.json").write_text(json.dumps({"source":"https://github.com/cnmetlab/cnmaps-data","profile":"unreviewed_local_preview","version":"1.1.2","coordinate_system":"EPSG:4326","country_count":195,"files":{n:hashlib.sha256(raw).hexdigest() for n in names}}))
            env={"GEOLENS_CNMAPS_PREVIEW_DIR":str(source),"GEOLENS_CNMAPS_PUBLIC_AUTHORIZED":"0","GEOLENS_TIANDITU_SERVER_KEY":"fixture_server_key_123456","GEOLENS_TIANDITU_SERVER_CACHE":"1","GEOLENS_TIANDITU_REVIEW_NUMBER":"GS(2027)0号"}
            with patch.dict("os.environ",env),TestClient(create_app(Settings(storage=storage,rate_limit=0,map_profile="official"))) as c:
                path="/api/v1/maps/cnmaps-operator/CN.geojson.gz"
                self.assertEqual(c.get(path).status_code,404)
                with patch.dict("os.environ",{"GEOLENS_CNMAPS_PUBLIC_AUTHORIZED":"1"}):
                    config=c.get("/api/v1/maps/config").json()
                    self.assertEqual(config["status"],"operator_vectors_configured")
                    self.assertEqual(config["practice_boundary_mode"],"cnmaps_operator")
                    self.assertNotIn("map_review_number",config)
                    self.assertNotIn("administrative_raster",config["layers"])
                    self.assertEqual(c.get(path).status_code,200)
                    self.assertEqual(c.get(config["layers"]["country_labels"]).headers["Cache-Control"],"public, max-age=86400")
                    self.assertEqual(c.get("/api/v1/maps/cnmaps-preview/CN.geojson.gz").status_code,404)
                    self.assertEqual(c.get("/api/v1/maps/tdt-tiles/ibo/3/1/1.png").status_code,404)
                    (source/"CN.geojson.gz").write_bytes(b"altered")
                    self.assertEqual(c.get(path).status_code,404)

if __name__=="__main__":unittest.main()
