"""Smoke test real bundled NASA asset and explicit guard for local dev GIS assets."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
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
            with TestClient(create_app(Settings(storage=storage,rate_limit=0))) as client:
                config=client.get("/api/v1/maps/config").json()
                self.assertEqual(config["status"],"development_placeholder")
                r=client.get(config["layers"]["satellite_fallback"])
                self.assertEqual(r.status_code,200)
                self.assertEqual(r.headers["content-type"],"image/jpeg")
                self.assertEqual(r.content,raw)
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
                    self.assertEqual(result["status"],"development_placeholder")
                    self.assertNotIn("country_labels",result["layers"])
                    self.assertEqual(client.get("/api/v1/maps/assets/dev_country_labels.geojson").status_code,404)
            with patch.dict("os.environ",{"GEOLENS_LOCAL_MAP_PREVIEW":"1"}):
                with TestClient(create_app(Settings(storage=storage,rate_limit=0))) as client:
                    self.assertEqual(client.get("/api/v1/maps/config").json()["status"],"development_preview")
                    self.assertEqual(client.get("/api/v1/maps/assets/dev_country_labels.geojson").status_code,200)

if __name__=="__main__":unittest.main()
