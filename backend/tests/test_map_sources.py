"""Smoke test real bundled NASA asset and explicit guard for local dev GIS assets."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import gzip
import hashlib
import json
import math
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
            with TestClient(create_app(Settings(storage=storage,rate_limit=0))) as client:
                config=client.get("/api/v1/maps/config").json()
                self.assertEqual(config["status"],"public_domain_educational")
                r=client.get(config["layers"]["satellite_fallback"])
                self.assertEqual(r.status_code,200)
                self.assertEqual(r.headers["content-type"],"image/jpeg")
                self.assertEqual(r.headers["cache-control"],"public, max-age=86400")
                self.assertEqual(r.content,raw)
    def test_public_global_climate_on_existing_custom_storage(self):
        source=PROJECT_ROOT/"storage/maps"
        meta=json.loads((source/"climate_kg_1991_2020.sources.json").read_text(encoding="utf-8"))
        raw=(source/meta["asset"]).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),meta["sha256"])
        self.assertEqual(meta["license"],"CC BY 4.0")
        self.assertEqual(meta["period"],"1991–2020")
        with Image.open(BytesIO(raw)) as im:
            self.assertEqual(im.size,(2048,2048))
            palette=[(8,27,45)]+[tuple(bytes.fromhex(c["color"][1:])) for c in meta["classes"]]
            self.assertEqual({v for _,v in im.getcolors()},set(palette))
            # Actual known-region land classes and ocean no-data check the
            # orientation and inverse Mercator resampling, not just the PNG.
            for lon,lat,expected in [(-60,-3,1),(13,23,2),(-0.13,51.5,3),(129.7,62,4),(-42,75,5),(-145,0,0)]:
                x=int((lon+180)/360*im.width)
                y=int((1-math.log(math.tan(math.pi/4+math.radians(lat)/2))/math.pi)/2*im.height)
                self.assertEqual(im.getpixel((x,y)),palette[expected])
        with TemporaryDirectory() as directory:
            storage=Path(directory);maps=storage/"maps";maps.mkdir()
            shutil.copyfile(source/"config.json",maps/"config.json")
            with TestClient(create_app(Settings(storage=storage,rate_limit=0))) as client:
                config=client.get("/api/v1/maps/config").json()
                self.assertEqual(config["climate_classes"],meta["classes"])
                self.assertEqual(config["climate_bounds"],meta["bounds"])
                resp=client.get(config["layers"]["climate"])
                self.assertEqual(resp.status_code,200)
                self.assertEqual(resp.headers["content-type"],"image/png")
                self.assertEqual(resp.headers["cache-control"],"public, max-age=86400")
                self.assertEqual(resp.content,raw)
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
            with TestClient(create_app(Settings(storage=storage,rate_limit=0))) as client:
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
            with patch.dict("os.environ",{"GEOLENS_LOCAL_MAP_PREVIEW":"0"}):
                with TestClient(create_app(Settings(storage=storage,rate_limit=0))) as client:
                    result=client.get("/api/v1/maps/config").json()
                    self.assertEqual(result["status"],"public_domain_educational")
                    self.assertIn("open_country_labels",result["layers"]["country_labels"])
                    self.assertEqual(client.get("/api/v1/maps/assets/dev_country_labels.geojson").status_code,404)
            with patch.dict("os.environ",{"GEOLENS_LOCAL_MAP_PREVIEW":"1"}):
                with TestClient(create_app(Settings(storage=storage,rate_limit=0))) as client:
                    self.assertEqual(client.get("/api/v1/maps/config").json()["status"],"development_preview")
                    self.assertEqual(client.get("/api/v1/maps/assets/dev_country_labels.geojson").status_code,200)

if __name__=="__main__":unittest.main()
