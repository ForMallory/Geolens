"""End-to-end check of the real importer and the six bundled demo packages."""
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from fastapi.testclient import TestClient
from PIL import Image
from backend.app.core.config import PROJECT_ROOT, Settings
from backend.app.main import create_app

DEMO=PROJECT_ROOT/"datasets"/"demo"

@unittest.skipUnless(DEMO.is_dir() and len(list(DEMO.glob("*/manifest.json")))>=6,"Six bundled demo packages are not present")
class DemoIntegration(unittest.TestCase):
    def test_import_and_complete_five_round_game(self):
        with tempfile.TemporaryDirectory() as d:
            storage=Path(d)/"storage"
            result=subprocess.run([sys.executable,str(PROJECT_ROOT/"scripts/import_dataset.py"),"--source",str(DEMO),"--storage",str(storage)],
                                  cwd=PROJECT_ROOT,capture_output=True,text=True,timeout=120)
            self.assertEqual(result.returncode,0,result.stdout+"\n"+result.stderr)
            with TestClient(create_app(Settings(storage=storage,rate_limit=0))) as client:
                health=client.get("/api/v1/health").json()
                self.assertEqual(health["status"],"ok")
                self.assertGreaterEqual(health["game_questions"],5)
                tutorial=client.get("/api/v1/tutorial")
                self.assertEqual(tutorial.status_code,200,tutorial.text[:1000])
                tut=tutorial.json()
                self.assertTrue(tut["free"])
                self.assertTrue(tut["inspections"])
                self.assertTrue(tut["matches"])
                self.assertEqual(len(tut["terrain"]["scales"]),3)
                started=client.post("/api/v1/sessions",json={}).json()
                self.assertEqual(started["total_questions"],5)
                sid=started["session_id"]
                auth={"Authorization":"Bearer "+started["token"]}
                base="/api/v1/sessions/"+sid
                for i in range(5):
                    q=client.get(base+"/question",headers=auth).json()
                    qid=q["question_id"]
                    self.assertEqual(q["remaining_ep"],100)
                    self.assertEqual(q["data_mode"],"demo")
                    self.assertNotIn("true_position",q)
                    self.assertNotIn("knowledge_id",json.dumps(q))
                    self.assertNotIn("match_id",json.dumps(q))
                    selected=next(x["target_id"] for x in q["interactive_targets"] if x["inspect_available"])
                    match_target=next(x["target_id"] for x in q["interactive_targets"] if x["match_available"])
                    self.assertEqual(client.get(base+"/review",headers=auth).status_code,403)
                    photo=client.get(q["image"]["url"],headers=auth)
                    self.assertEqual(photo.status_code,200)
                    self.assertEqual(Image.open(BytesIO(photo.content)).size,(q["image"]["width"],q["image"]["height"]))
                    def use(action,req_id,**args):
                        resp=client.post(base+"/"+action,headers=auth,json={"question_id":qid,"request_id":f"{i}-{req_id}",**args})
                        self.assertEqual(resp.status_code,200,resp.text[:1000])
                        return resp.json()
                    self.assertEqual(use("inspect","i",target_id=selected)["charged_ep"],10)
                    self.assertEqual(use("inspect","i2",target_id=selected)["charged_ep"],0)
                    m=use("match","m",target_id=match_target)
                    self.assertEqual(m["charged_ep"],25)
                    ref=m["unlocked"]["reference_image"]
                    self.assertEqual(client.get(ref["url"]).status_code,401)
                    reference=client.get(ref["url"],headers=auth)
                    self.assertEqual(reference.status_code,200)
                    self.assertEqual(Image.open(BytesIO(reference.content)).size,(ref["width"],ref["height"]))
                    t=use("terrain","t")
                    self.assertEqual(t["charged_ep"],40)
                    self.assertEqual(t["remaining_ep"],25)
                    self.assertEqual(len(t["unlocked"]["scales"]),3)
                    for scale in t["unlocked"]["scales"]:
                        dem=client.get(scale["heightmap_resource"],headers=auth)
                        self.assertEqual(dem.status_code,200,dem.text[:50] if dem.status_code!=200 else "")
                        self.assertEqual(len(dem.content),2*scale["width"]*scale["height"])
                    score=use("submit","s",latitude=0,longitude=0)
                    self.assertLessEqual(score["ep_bonus"],25)
                    self.assertGreaterEqual(score["distance_km"],0)
                    review=client.get(base+"/review",headers=auth).json()
                    self.assertEqual(review["score"]["question_id"],qid)
                    self.assertTrue(review["annotations"]["detections"])
                    semantic=review["annotations"]["semantic"]
                    mask=client.get(semantic["url"],headers=auth)
                    self.assertEqual(mask.status_code,200)
                    self.assertEqual(Image.open(BytesIO(mask.content)).size,(q["image"]["width"],q["image"]["height"]))
                    self.assertTrue(review["provenance"])
                    state=client.post(base+"/next",headers=auth,json={"question_id":qid,"request_id":f"{i}-next"}).json()
                    self.assertEqual(state["status"],"finished" if i==4 else "playing")
                summary=client.get(base+"/summary",headers=auth).json()
                self.assertEqual(len(summary["results"]),5)
                self.assertEqual(summary["tool_stats"],{"inspect":5,"match":5,"terrain":5})
                self.assertEqual(summary["remaining_ep_total"],125)
                self.assertEqual(summary["total_score"],sum(x["total_score"] for x in summary["results"]))

if __name__=="__main__":
    unittest.main()
