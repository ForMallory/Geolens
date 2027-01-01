"""Independent deterministic fixtures for the server's security and game-state contracts."""
import json
from contextlib import closing
import sqlite3
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import unittest
from fastapi.testclient import TestClient
from backend.app.core.config import Settings
from backend.app.main import create_app
from backend.app.services.scoring import haversine_km, points

def writej(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(obj),encoding="utf-8")

def create_package(storage,qid,is_tutorial):
    root=storage/"protected"/"questions"/qid
    root.mkdir(parents=True)
    assets=["image.webp","matching/references/ref.webp","terrain/local/elevation.u16","annotations/semantic.png"]
    for rel in assets:
        p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b"mock-binary-test-resource")
    bbox=[10,10,50,50]
    targets=[];clues=[];matches=[]
    for i in range(1,8):
        kid="k1" if i in (1,2) else "k"+str(i)
        targets.append({"target_id":f"t{i}","geometry_type":"bbox","bbox":bbox,"inspect_available":True,"match_available":True,"knowledge_id":kid,"match_id":f"m{i}"})
        if i!=2:
            clues.append({"knowledge_id":kid,"category":"traffic","label":"测试目标","title":"示例","description":"测试知识","score":0.8,"score_type":"demo_score","methods":["test"],"uncertainty":"mock"})
        matches.append({"match_id":f"m{i}","source_target_id":f"t{i}","reference_image_id":f"r{i}","reference_image":{"path":assets[1],"width":100,"height":80},
                        "source_target_geometry":{"geometry_type":"bbox","bbox":bbox},"reference_target_geometry":{"geometry_type":"bbox","bbox":bbox},
                        "source_keypoints":[],"reference_keypoints":[],"matches":[],"similarity_score":0.8,"geometric_verification":False})
    files={"detections":"annotations/detection.json","instances":"annotations/instances.json","semantic":assets[3],"semantic_classes":"annotations/semantic_classes.json","ocr":"annotations/ocr.json",
           "classification":"annotations/classification.json","knowledge":"knowledge/clues.json","matching":"matching/matches.json","terrain":"terrain/scales.json","answer":"answer.json","sources":"sources.json"}
    manifest={"schema_version":"1.0","question_id":qid,"is_tutorial":is_tutorial,"data_mode":"demo","image":{"path":assets[0],"width":100,"height":80},
              "interactive_targets":targets,"terrain_available":True,"files":files}
    for key in ("detections","instances","ocr","classification"):
        writej(root/files[key],[])
    writej(root/files["semantic_classes"],{"mask":assets[3],"classes":[]})
    writej(root/files["knowledge"],clues)
    writej(root/files["matching"],matches)
    writej(root/files["terrain"],{"scales":[{"scale_id":"local","heightmap_resource":assets[2],"width":96,"height":96}]})
    writej(root/files["answer"],{"latitude":31.1,"longitude":121.1,"label":"Only after submit","explanation":"Test review"})
    writej(root/files["sources"],{"marker":"never before submission"})
    writej(root/"manifest.json",manifest)
    return manifest

class BackendTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.storage=Path(self.temp.name)/"storage"
        self.settings=Settings(storage=self.storage,rate_limit=0)
        self.storage.mkdir()
        with closing(sqlite3.connect(self.settings.db_path)) as db, db:
            db.execute("CREATE TABLE dataset_questions(question_id TEXT PRIMARY KEY, package_dir TEXT NOT NULL, manifest_json TEXT NOT NULL,is_tutorial INTEGER NOT NULL,imported_at TEXT NOT NULL)")
            for qid,is_tutorial in [("tutorial_0001",True),("question_0001",False),("question_0002",False)]:
                manifest=create_package(self.storage,qid,is_tutorial)
                db.execute("INSERT INTO dataset_questions VALUES(?,?,?,?,?)",(qid,qid,json.dumps(manifest),int(is_tutorial),"now"))
        maps=self.storage/"maps"
        writej(maps/"config.json",{"status":"development_placeholder","notice":"test","layers":{"boundary":"/api/v1/maps/assets/world.geojson"}})
        writej(maps/"world.geojson",{"type":"FeatureCollection","features":[]})
        self.client=TestClient(create_app(self.settings))
        self.client.__enter__()
        self.start()

    def tearDown(self):
        self.client.__exit__(None,None,None)
        self.temp.cleanup()

    def start(self,count=2):
        res=self.client.post("/api/v1/sessions",json={"question_count":count})
        self.assertEqual(res.status_code,201,res.text)
        self.started=res.json()
        self.sid=self.started["session_id"]
        self.qid=self.started["question_id"]
        self.auth={"Authorization":"Bearer "+self.started["token"]}
        self.base="/api/v1/sessions/"+self.sid

    def req(self,action,request_id,target=None,**extra):
        body={"question_id":self.qid,"request_id":request_id,**extra}
        if target is not None:body["target_id"]=target
        return self.client.post(self.base+"/"+action,headers=self.auth,json=body)

    def get(self,suffix):
        return self.client.get(self.base+suffix,headers=self.auth)

    def ep(self):
        return self.get("").json()["remaining_ep"]

    def submit(self,rid="submit1",latitude=31.1,longitude=121.1):
        return self.req("submit",rid,latitude=latitude,longitude=longitude)

    def test_initial_private_data(self):
        self.assertEqual(self.ep(),100)
        self.assertEqual(self.started["total_questions"],2)
        q=self.get("/question").json()
        self.assertEqual(q["question_id"],self.qid)
        self.assertEqual(q["data_mode"],"demo")
        for key in ("knowledge_id","match_id","Only after submit","latitude","never before submission","heightmap","reference_image"):
            self.assertNotIn(key,json.dumps(q))
        self.assertEqual(self.get("/review").status_code,403)
        self.assertEqual(self.get("/unlocked").json()["inspections"],[])
        self.assertEqual(self.client.get(q["image"]["url"],headers=self.auth).status_code,200)
        self.assertEqual(self.client.get(q["image"]["url"]).status_code,401)

    def test_ep_and_knowledge_dedupe_and_idempotence(self):
        one=self.req("inspect","i1","t1")
        self.assertEqual(one.status_code,200,one.text)
        self.assertEqual(one.json()["charged_ep"],10)
        self.assertEqual(self.req("inspect","i1","t1").json(),one.json())
        same=self.req("inspect","i2","t2").json()
        self.assertEqual(same["charged_ep"],0)
        self.assertEqual(self.ep(),90)
        self.assertEqual(self.req("inspect","i1","t3").status_code,409)
        self.assertEqual(self.ep(),90)
        self.assertEqual(len(self.get("/unlocked").json()["inspections"]),1)

    def test_costs_replay_and_insufficient(self):
        self.assertEqual(self.req("inspect","i1","t1").json()["charged_ep"],10)
        self.assertEqual(self.req("match","m1","t1").json()["charged_ep"],25)
        self.assertEqual(self.req("terrain","d1").json()["charged_ep"],40)
        self.assertEqual(self.req("terrain","d2").json()["charged_ep"],0)
        self.assertEqual(self.req("match","m2","t1").json()["charged_ep"],0)
        self.assertEqual(self.ep(),25)
        self.assertEqual(self.req("match","m3","t2").json()["charged_ep"],25)
        self.assertEqual(self.ep(),0)
        self.assertEqual(self.req("inspect","i3","t3").status_code,409)
        self.assertEqual(self.ep(),0)
        self.assertEqual(self.submit().json()["ep_bonus"],0)

    def test_invalid_and_missing_resource_atomic(self):
        self.assertEqual(self.req("inspect","bad","t999").status_code,404)
        self.assertEqual(self.req("inspect","bad2","t1",remaining_ep=999).status_code,422)
        (self.storage/"protected"/"questions"/self.qid/"matching"/"references"/"ref.webp").unlink()
        self.assertEqual(self.req("match","m1","t1").status_code,503)
        self.assertEqual(self.ep(),100)
        self.assertEqual(self.get("/unlocked").json()["matches"],[])

    def test_concurrent_charge(self):
        def unlock(i):
            return self.req("inspect",f"con{i}","t1").json()
        with ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(unlock,range(8)))
        self.assertEqual(sum(r["charged_ep"] for r in results),10)
        self.assertEqual(self.ep(),90)
        self.assertEqual(len(self.get("/unlocked").json()["tool_usage"]),1)

    def test_concurrent_identical_request_replay(self):
        with ThreadPoolExecutor(max_workers=6) as pool:
            results=list(pool.map(lambda _:self.req("inspect","identical","t1").json(),range(6)))
        self.assertTrue(all(r==results[0] for r in results))
        self.assertEqual(self.ep(),90)
        self.assertEqual(len(self.get("/unlocked").json()["tool_usage"]),1)

    def test_persistence_after_app_restart(self):
        self.req("inspect","i1","t1")
        with TestClient(create_app(self.settings)) as reopened:
            self.assertEqual(reopened.get(self.base,headers=self.auth).json()["remaining_ep"],90)
            replay=reopened.post(self.base+"/inspect",headers=self.auth,json={"question_id":self.qid,"request_id":"i1","target_id":"t1"})
            self.assertEqual(replay.status_code,200)
            self.assertEqual(reopened.get(self.base,headers=self.auth).json()["remaining_ep"],90)

    def test_request_limits_and_error_schema(self):
        result=self.client.post(self.base+"/inspect",headers=self.auth,content=b"x"*70000)
        self.assertEqual(result.status_code,413)
        self.assertEqual(result.json()["detail"]["code"],"body_too_large")
        result=self.req("inspect","err","t1",remaining_ep=999)
        self.assertEqual(result.status_code,422)
        self.assertEqual(result.json()["detail"]["code"],"invalid_input")
        with TestClient(create_app(Settings(storage=self.storage,rate_limit=2))) as throttled:
            self.assertEqual(throttled.get("/api/v1/health").status_code,200)
            self.assertEqual(throttled.get("/api/v1/health").status_code,200)
            self.assertEqual(throttled.get("/api/v1/health").status_code,429)

    def test_concurrent_submit_single_score(self):
        with ThreadPoolExecutor(max_workers=5) as pool:
            results=list(pool.map(lambda i:self.submit(f"s{i}"),range(5)))
        self.assertEqual(sum(r.status_code==200 for r in results),1)
        self.assertEqual(self.get("").json()["total_score"],6000)

    def test_score_review_and_next(self):
        r=self.submit()
        self.assertEqual(r.status_code,200,r.text)
        score=r.json()
        self.assertEqual(score["distance_km"],0)
        self.assertEqual(score["total_score"],6000)
        self.assertEqual(self.get("").json()["status"],"review")
        self.assertEqual(self.submit().json(),score)
        self.assertEqual(self.submit("again").status_code,409)
        review=self.get("/review").json()
        self.assertEqual(review["score"]["true_position"]["label"],"Only after submit")
        self.assertEqual(len(review["inspections"]),6)
        self.assertEqual(len(review["matches"]),7)
        self.assertEqual(self.req("terrain","after").status_code,409)
        result=self.client.post(self.base+"/next",headers=self.auth,json={"question_id":self.qid,"request_id":"n1"})
        self.assertEqual(result.status_code,200,result.text)
        nextq=result.json()
        self.assertEqual(nextq["remaining_ep"],100)
        self.assertEqual(nextq["question_index"],1)
        self.assertNotEqual(nextq["question_id"],self.qid)
        self.assertEqual(self.get("/review").status_code,403)
        self.assertEqual(self.get("").json()["total_score"],6000)
        self.assertEqual(self.req("inspect","old","t1").status_code,409)
        self.qid=nextq["question_id"]
        self.assertEqual(self.submit("s2",latitude=-31.1,longitude=-58.9).status_code,200)
        finished=self.client.post(self.base+"/next",headers=self.auth,json={"request_id":"n2","question_id":self.qid}).json()
        self.assertEqual(finished["status"],"finished")
        summary=self.get("/summary").json()
        self.assertEqual(len(summary["results"]),2)
        self.assertGreater(summary["average_error_km"],0)
        self.assertGreaterEqual(summary["total_score"],7000)
        self.assertEqual(summary["remaining_ep_total"],200)

    def test_asset_entitlement_and_cross_session(self):
        base=f"{self.base}/assets/{self.qid}"
        ref=base+"/matching/references/ref.webp"
        self.assertEqual(self.client.get(ref,headers=self.auth).status_code,404)
        self.assertEqual(self.client.get(base+"/terrain/local/elevation.u16",headers=self.auth).status_code,404)
        other=self.client.post("/api/v1/sessions",json={}).json()
        wrong={"Authorization":"Bearer "+other["token"]}
        self.assertEqual(self.client.get(self.base,headers=wrong).status_code,404)
        self.assertEqual(self.req("match","m1","t1").status_code,200)
        self.assertEqual(self.client.get(ref,headers=self.auth).status_code,200)
        self.assertEqual(self.client.get(ref,headers=wrong).status_code,404)
        self.assertEqual(self.client.get(base+"/answer.json",headers=self.auth).status_code,404)
        self.assertEqual(self.client.get(base+"/%2e%2e/%2e%2e/answer.json",headers=self.auth).status_code,404)
        self.assertEqual(self.client.get("/storage/protected/questions/"+self.qid+"/answer.json").status_code,404)
        self.assertEqual(self.client.get(f"{self.base}/assets/question_0002/image.webp",headers=self.auth).status_code,404)
        self.submit()
        self.assertEqual(self.client.get(base+"/terrain/local/elevation.u16",headers=self.auth).status_code,200)
        self.assertEqual(self.client.get(base+"/answer.json",headers=self.auth).status_code,404)

    def test_expiration_and_validation(self):
        self.assertEqual(self.submit(latitude=91).status_code,422)
        self.assertEqual(self.submit(longitude=-181).status_code,422)
        self.assertEqual(self.client.get(self.base).status_code,401)
        with closing(sqlite3.connect(self.settings.db_path)) as db, db:
            db.execute("UPDATE game_sessions SET expires_at=? WHERE session_id=?",(time.time()-1,self.sid))
        self.assertEqual(self.get("").status_code,410)
        oldbase,oldauth=self.base,self.auth
        self.start()
        self.assertEqual(self.client.get(oldbase,headers=oldauth).status_code,404)

    def test_tutorial_and_map_public(self):
        tut=self.client.get("/api/v1/tutorial").json()
        self.assertEqual(tut["free"],True)
        self.assertEqual(tut["question"]["question_id"],"tutorial_0001")
        self.assertEqual(tut["answer"]["label"],"Only after submit")
        self.assertEqual(self.client.get(tut["question"]["image"]["url"]).status_code,200)
        self.assertEqual(self.client.get("/api/v1/tutorial/assets/question_0001/image.webp").status_code,404)
        self.assertEqual(self.client.get("/api/v1/tutorial/assets/tutorial_0001/answer.json").status_code,404)
        self.assertEqual(self.client.get("/api/v1/maps/config").json()["status"],"development_placeholder")
        self.assertEqual(self.client.get("/api/v1/maps/assets/world.geojson").status_code,200)
        self.assertEqual(self.ep(),100)

    def test_subpath_asset_urls(self):
        with TestClient(create_app(self.settings),root_path="/geolens") as prefixed:
            r=prefixed.get(self.base+"/question",headers=self.auth)
            self.assertEqual(r.status_code,200,r.text)
            href=r.json()["image"]["url"]
            self.assertTrue(href.startswith("/geolens/api/v1/"))
            self.assertEqual(prefixed.get(href,headers=self.auth).status_code,200)
            config=prefixed.get("/api/v1/maps/config").json()
            self.assertEqual(config["layers"]["boundary"],"/geolens/api/v1/maps/assets/world.geojson")
            self.assertEqual(prefixed.get(config["layers"]["boundary"]).status_code,200)

    def test_scoring_math(self):
        self.assertEqual(haversine_km(0,0,0,0),0)
        self.assertAlmostEqual(haversine_km(0,0,0,180),20015.1,places=0)
        self.assertEqual(points(0,100),(5000,1000))
        self.assertGreater(points(100,0)[0],points(500,0)[0])
        self.assertEqual(self.get("/summary").json()["results"],[])

if __name__=="__main__":
    unittest.main()
