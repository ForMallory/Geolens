"""Transport/cache tests only. No external credentials, requests or map tiles."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.app.core.config import Settings
from backend.app.core.tianditu_cache import TileCache, ttl, valid_tile
from backend.app.main import create_app

ENV={"GEOLENS_TIANDITU_SERVER_CACHE":"1","GEOLENS_TIANDITU_SERVER_KEY":"fixture_server_key_123456","GEOLENS_TIANDITU_BROWSER_KEY":"fixture_browser_key_123456","GEOLENS_TIANDITU_REVIEW_NUMBER":"GS(2027)0号"}
class TileCacheTests(TestCase):
    def test_ttl_and_bounds(self):
        self.assertEqual(ttl({"cache-control":"max-age=432000","age":"100"}),431900)
        self.assertEqual(ttl({"cache-control":"max-age=999999"}),432000)
        self.assertEqual(ttl({"cache-control":"max-age=432000,private"}),0)
        self.assertEqual(ttl({"cache-control":"no-cache, max-age=432000"}),0)
        self.assertEqual(ttl({"cache-control":"max-age=432000,no-store"}),0)
        self.assertEqual(ttl({"cache-control":"max-age=432000","vary":"Accept-Encoding"}),432000)
        self.assertEqual(ttl({"cache-control":"max-age=432000","vary":"*"}),0)
        self.assertEqual(ttl({}),0)
        self.assertTrue(valid_tile("ibo",3,6,3))
        self.assertFalse(valid_tile("img",3,6,3))
        self.assertFalse(valid_tile("cia",3,8,3))
        self.assertFalse(valid_tile("cia",15,1,1))
        self.assertTrue(valid_tile("ibo",8,1,1))
        self.assertFalse(valid_tile("ibo",9,1,1))
        self.assertTrue(valid_tile("cia",6,1,1))
        self.assertFalse(valid_tile("cia",7,1,1))

    def test_cache_is_shared_persistent_and_does_not_store_uncacheable(self):
        with TemporaryDirectory() as directory:
            path=Path(directory)/"tiles.sqlite3"
            cache=TileCache(path)
            try:
                with patch.object(cache,"_fetch",return_value=(b"fixture",60)) as fetch:
                    with ThreadPoolExecutor(max_workers=6) as pool:
                        results=list(pool.map(lambda _:cache.get("key","review","ibo",3,6,3),range(6)))
                    self.assertEqual(fetch.call_count,1)
                    self.assertEqual(sum(r[2]=="HIT" for r in results),5)
                with patch.object(cache,"_fetch",return_value=(b"private",0)) as fetch:
                    cache.get("key","review","cia",3,6,3)
                    cache.get("key","review","cia",3,6,3)
                    self.assertEqual(fetch.call_count,2)
            finally:
                cache.close()
            reopened=TileCache(path)
            try:
                with patch.object(reopened,"_fetch") as fetch:
                    self.assertEqual(reopened.get("key","review","ibo",3,6,3)[2],"HIT")
                    fetch.assert_not_called()
            finally:
                reopened.close()

    def test_expiry_and_payload_budget(self):
        with TemporaryDirectory() as directory:
            cache=TileCache(Path(directory)/"cache.sqlite3")
            try:
                with patch("backend.app.core.tianditu_cache.CACHE_BYTES",12), patch.object(cache,"_fetch",return_value=(b"123456",10)) as fetch:
                    with patch("backend.app.core.tianditu_cache.time",return_value=1000):
                        for x in (4,5,6):
                            self.assertEqual(cache.get("key","review","ibo",3,x,3)[2],"MISS")
                        self.assertEqual(cache.get("key","review","ibo",3,6,3)[2],"HIT")
                    with patch("backend.app.core.tianditu_cache.time",return_value=1020):
                        self.assertEqual(cache.get("key","review","ibo",3,6,3)[2],"MISS")
                    self.assertEqual(fetch.call_count,4)
            finally:
                cache.close()

    def test_server_mode_config_and_key_hidden(self):
        with TemporaryDirectory() as directory, patch.dict("os.environ",ENV):
            with TestClient(create_app(Settings(storage=Path(directory),map_profile="official",rate_limit=0)),root_path="/geolens") as c:
                r=c.get("/api/v1/maps/config")
                self.assertEqual(r.json()["status"],"official_cached_configured")
                self.assertNotIn(ENV["GEOLENS_TIANDITU_SERVER_KEY"],r.text)
                self.assertNotIn(ENV["GEOLENS_TIANDITU_BROWSER_KEY"],r.text)
                self.assertEqual(r.json()["layers"]["administrative_raster"],"/geolens/api/v1/maps/tdt-tiles/ibo/{z}/{x}/{y}.png")
                self.assertEqual(r.json()["layers"]["administrative_labels_raster"],"/geolens/api/v1/maps/tdt-tiles/cia/{z}/{x}/{y}.png")
                with patch.object(c.app.state.tdt_cache,"_fetch",return_value=(b"fixture",60)) as fetch:
                    path="/api/v1/maps/tdt-tiles/ibo/3/6/3.png"
                    first=c.get(path); second=c.get(path)
                    self.assertEqual(first.status_code,200)
                    self.assertEqual(first.headers["X-GeoLens-Tile-Cache"],"MISS")
                    self.assertEqual(second.headers["X-GeoLens-Tile-Cache"],"HIT")
                    self.assertEqual(first.content,second.content)
                    self.assertEqual(fetch.call_count,1)
                    self.assertEqual(c.get("/api/v1/maps/tdt-tiles/img/3/6/3.png").status_code,404)
                    self.assertEqual(c.get("/api/v1/maps/tdt-tiles/ibo/9/1/1.png").status_code,404)
                    self.assertEqual(c.get("/api/v1/maps/tdt-tiles/cia/7/1/1.png").status_code,404)
                    self.assertEqual(fetch.call_count,1)
                with patch.dict("os.environ",{"GEOLENS_TIANDITU_SERVER_CACHE":"0"}):
                    self.assertEqual(c.get(path).status_code,404)
                    self.assertEqual(c.get("/api/v1/maps/config").json()["status"],"official_configured")
