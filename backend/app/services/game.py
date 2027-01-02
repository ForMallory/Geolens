"""Authoritative, transactional game state and entitlement checks."""
import hashlib
import hmac
import json
import secrets
import time
from datetime import datetime, timezone
from typing import Any
from ..core.config import Settings
from ..core.errors import fail
from ..repositories.db import connection, transaction
from ..repositories.datasets import Package, asset_paths, dataset_rows, urls
from .scoring import haversine_km, points, RANKED_DECAY_KM

COSTS = {"inspect":10, "match":25, "terrain":40}

def iso(ts: float):
    return datetime.fromtimestamp(ts,timezone.utc).isoformat()

def hash_token(token: str):
    return hashlib.sha256(token.encode()).hexdigest()

def canonical(value: Any):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)

def fingerprint(action: str, body):
    return hashlib.sha256(canonical({"action":action,"body":body}).encode()).hexdigest()

class GameService:
    def __init__(self, settings: Settings):
        self.settings = settings

    def authenticate(self, conn, sid: str, token: str):
        row = conn.execute("SELECT * FROM game_sessions WHERE session_id=?", (sid,)).fetchone()
        if not row or not hmac.compare_digest(row["token_hash"], hash_token(token)):
            fail(404,"session_not_found","会话不存在或凭证无效。")
        if row["expires_at"] <= time.time():
            fail(410,"session_expired","会话已过期，请重新开始。")
        return row

    @staticmethod
    def current_id(session):
        return json.loads(session["question_ids"])[session["question_index"]]

    def package(self, conn, session):
        return Package.get(conn,self.settings,self.current_id(session))

    def question_state(self,conn,session,qid=None):
        return conn.execute("SELECT * FROM game_question_state WHERE session_id=? AND question_id=?",
                            (session["session_id"],qid or self.current_id(session))).fetchone()

    def state(self,conn,session):
        return {"session_id":session["session_id"],"question_index":session["question_index"],
                "total_questions":len(json.loads(session["question_ids"])),"total_score":session["total_score"],
                "remaining_ep":self.question_state(conn,session)["remaining_ep"],"question_id":self.current_id(session),
                "status":session["status"],"created_at":iso(session["created_at"]),"expires_at":iso(session["expires_at"])}

    def asset_base(self,sid,qid,prefix):
        return f"{prefix}/api/v1/sessions/{sid}/assets/{qid}"

    def cached(self,conn,sid,req_id,fp):
        if not req_id:
            return None
        record = conn.execute("SELECT fingerprint,response_json FROM game_idempotency WHERE session_id=? AND request_id=?",(sid,req_id)).fetchone()
        if record is None:
            return None
        if not hmac.compare_digest(record["fingerprint"],fp):
            fail(409,"request_id_conflict","该请求 ID 已用于其他操作。")
        return json.loads(record["response_json"])

    def store_cache(self,conn,sid,req_id,fp,response):
        if req_id:
            conn.execute("INSERT INTO game_idempotency(session_id,request_id,fingerprint,response_json,created_at) VALUES(?,?,?,?,?)",
                         (sid,req_id,fp,canonical(response),time.time()))

    @staticmethod
    def require_current(session,body):
        if body.get("question_id") != GameService.current_id(session):
            fail(409,"question_mismatch","题目已切换，请刷新当前状态。")

    def start(self,count=None):
        timestamp = time.time()
        with transaction(self.settings) as conn:
            conn.execute("DELETE FROM game_sessions WHERE expires_at <= ?",(timestamp,))
            rows = dataset_rows(conn,False)
            if not rows:
                fail(503,"dataset_not_ready","请先导入模拟或真实题库。")
            count = max(1,min(count or self.settings.question_count,len(rows)))
            real=[row for row in rows if json.loads(row["manifest_json"]).get("data_mode") in ("model_inference","human_verified")]
            if real:
                v3=[row for row in real if json.loads(row["manifest_json"]).get("dataset_revision")=="v3"]
                if len(v3)==200:
                    real=v3 if count==200 else [row for row in v3 if row["question_id"]!="v3_0150"]
                elif v3:real=[row for row in real if json.loads(row["manifest_json"]).get("dataset_revision")!="v3"] or rows
                # Mix categories instead of always beginning with the same city.
                import random
                buckets={}
                for row in real: buckets.setdefault(json.loads(row["manifest_json"]).get("question_type","other"),[]).append(row)
                for bucket in buckets.values(): random.shuffle(bucket)
                mixed=[]
                while any(buckets.values()):
                    for bucket in buckets.values():
                        if bucket: mixed.append(bucket.pop())
                rows=mixed
                count=min(count,len(rows))
            qids = [row["question_id"] for row in rows[:count]]
            sid,token = secrets.token_urlsafe(24),secrets.token_urlsafe(32)
            conn.execute("INSERT INTO game_sessions(session_id,token_hash,question_ids,created_at,expires_at,score_version) VALUES(?,?,?,?,?,2)",
                         (sid,hash_token(token),canonical(qids),timestamp,timestamp+self.settings.sessions_ttl_seconds))
            conn.executemany("INSERT INTO game_question_state(session_id,question_id) VALUES(?,?)",[(sid,qid) for qid in qids])
            return {**self.state(conn,self.authenticate(conn,sid,token)),"token":token}

    def get_state(self,sid,token):
        with connection(self.settings) as conn:
            return self.state(conn,self.authenticate(conn,sid,token))

    def question(self,sid,token,prefix):
        with connection(self.settings) as conn:
            session=self.authenticate(conn,sid,token)
            package=self.package(conn,session)
            ep=self.question_state(conn,session)["remaining_ep"]
            return package.question(ep,self.asset_base(sid,package.question_id,prefix))

    def tool(self,sid,token,action:str,body:dict,prefix):
        req_id=body["request_id"]
        fp=fingerprint(action,body)
        with transaction(self.settings) as conn:
            session=self.authenticate(conn,sid,token)
            cached=self.cached(conn,sid,req_id,fp)
            if cached is not None:
                return cached
            self.require_current(session,body)
            if session["status"] != "playing":
                fail(409,"question_submitted","本题已提交，请在复盘中免费查看完整结果。")
            package=self.package(conn,session)
            qid=self.current_id(session)
            target_id=body.get("target_id")
            if action=="inspect":
                payload=package.inspect(target_id)
                key=payload["knowledge_id"]
            elif action=="match":
                payload=package.match(target_id)
                key=payload["match_id"]
            else:
                payload=package.terrain()
                key="terrain"
            # Verify referenced binary resources before any charge.
            package.required_assets(payload)
            prior=conn.execute("SELECT 1 FROM game_unlocks WHERE session_id=? AND question_id=? AND tool=? AND unlock_key=?",
                               (sid,qid,action,key)).fetchone()
            ep=self.question_state(conn,session)["remaining_ep"]
            amount=0 if prior else COSTS[action]
            if ep<amount:
                fail(409,"insufficient_ep","剩余 EP 不足。您仍可免费观察、复看和提交答案。")
            if not prior:
                updated=conn.execute("UPDATE game_question_state SET remaining_ep=remaining_ep-? WHERE session_id=? AND question_id=? AND remaining_ep >= ? AND score_json IS NULL",
                                     (amount,sid,qid,amount))
                if updated.rowcount != 1:
                    fail(409,"insufficient_ep","题目状态已更新。")
                conn.execute("INSERT INTO game_unlocks(session_id,question_id,tool,unlock_key,target_id,charged_ep,created_at) VALUES(?,?,?,?,?,?,?)",
                             (sid,qid,action,key,target_id,amount,time.time()))
            response={"charged_ep":amount,"remaining_ep":ep-amount,"unlocked":urls(payload,self.asset_base(sid,qid,prefix))}
            self.store_cache(conn,sid,req_id,fp,response)
            return response

    def unlock_rows(self,conn,sid,qid):
        return conn.execute("SELECT * FROM game_unlocks WHERE session_id=? AND question_id=? ORDER BY created_at,tool,unlock_key",
                            (sid,qid)).fetchall()

    def unlocked_raw(self,conn,sid,package):
        inspections,matches,terrain,usage=[],[],None,[]
        for row in self.unlock_rows(conn,sid,package.question_id):
            if row["tool"]=="inspect":
                inspections.append(package.inspect(row["target_id"]))
            elif row["tool"]=="match":
                matches.append(package.match(row["target_id"]))
            else:
                terrain=package.terrain()
            usage.append({"tool":row["tool"],"target_id":row["target_id"],"charged_ep":row["charged_ep"],"created_at":iso(row["created_at"])})
        return {"inspections":inspections,"matches":matches,"terrain":terrain,"tool_usage":usage}

    def unlocked(self,sid,token,prefix):
        with connection(self.settings) as conn:
            session=self.authenticate(conn,sid,token)
            package=self.package(conn,session)
            result=self.unlocked_raw(conn,sid,package)
            result["remaining_ep"]=self.question_state(conn,session)["remaining_ep"]
            return urls(result,self.asset_base(sid,package.question_id,prefix))

    def submit(self,sid,token,body,prefix):
        req_id=body["request_id"]; fp=fingerprint("submit",body)
        with transaction(self.settings) as conn:
            session=self.authenticate(conn,sid,token)
            cached=self.cached(conn,sid,req_id,fp)
            if cached is not None:
                return cached
            self.require_current(session,body)
            package=self.package(conn,session)
            qstate=self.question_state(conn,session)
            if qstate["score_json"]:
                # A second click never rescales or changes the locked answer.
                fail(409,"already_submitted","本题答案已锁定，不能再次修改。")
            if session["status"] != "playing":
                fail(409,"question_submitted","本题已提交。")
            answer=package.answer()
            lat,lon=body["latitude"],body["longitude"]
            distance=haversine_km(lat,lon,float(answer["latitude"]),float(answer["longitude"]))
            ep=qstate["remaining_ep"]
            location,bonus=points(distance,ep,RANKED_DECAY_KM)
            if session["score_version"] != 2:
                # Historical sessions remain internally consistent; never rank them.
                from math import exp
                location,bonus=round(5000*exp(-distance/self.settings.distance_decay_km)),10*ep
            total=location+bonus
            result={"question_id":package.question_id,"player_position":{"latitude":lat,"longitude":lon},
                    "true_position":{"latitude":answer["latitude"],"longitude":answer["longitude"],"label":answer.get("label")},
                    "distance_km":round(distance,2),"location_score":location,"ep_bonus":bonus,"total_score":total,
                    "cumulative_score":session["total_score"]+total,"remaining_ep":ep,"review_available":True}
            conn.execute("UPDATE game_question_state SET score_json=? WHERE session_id=? AND question_id=?",
                         (canonical(result),sid,package.question_id))
            conn.execute("UPDATE game_sessions SET total_score=total_score+?,status='review' WHERE session_id=?",(total,sid))
            if session["score_version"] == 2 and len(json.loads(session["question_ids"])) == 5:
                rows = conn.execute("SELECT score_json FROM game_question_state WHERE session_id=? AND score_json IS NOT NULL", (sid,)).fetchall()
                # Only genuine five-question V3 rounds enter the shared board.
                # Demo/pilot/legacy rounds may still be played but are not comparable.
                questions=conn.execute(
                    "SELECT d.manifest_json,d.is_tutorial,d.question_id FROM dataset_questions d "
                    "JOIN game_question_state q ON d.question_id=q.question_id WHERE q.session_id=?",
                    (sid,)).fetchall()
                ranked=len(questions)==5 and all(
                    not q["is_tutorial"] and q["question_id"]!="v3_0150"
                    and json.loads(q["manifest_json"]).get("dataset_revision")=="v3"
                    and json.loads(q["manifest_json"]).get("data_mode") in ("model_inference","human_verified")
                    for q in questions)
                if len(rows) == 5 and ranked:
                    scores = [json.loads(row["score_json"]) for row in rows]
                    amount = sum(s["total_score"] for s in scores)
                    average = round(sum(s["distance_km"] for s in scores)/5, 2)
                    conn.execute("INSERT OR IGNORE INTO game_leaderboard(round_key,total_score,average_error_km,completed_at) VALUES(?,?,?,?)",
                                 (hash_token("round:"+sid),amount,average,time.time()))
                    # Only retain the ten highest anonymous results on this server.
                    conn.execute("DELETE FROM game_leaderboard WHERE round_key NOT IN (SELECT round_key FROM game_leaderboard ORDER BY total_score DESC,average_error_km ASC,completed_at ASC,round_key ASC LIMIT 10)")
            self.store_cache(conn,sid,req_id,fp,result)
            return result

    def leaderboard(self):
        with connection(self.settings) as conn:
            rows=conn.execute("SELECT total_score,average_error_km,completed_at FROM game_leaderboard ORDER BY total_score DESC,average_error_km ASC,completed_at ASC,round_key ASC LIMIT 10").fetchall()
            return {"entries":[{"rank":i+1,"total_score":row["total_score"],"average_error_km":row["average_error_km"],"completed_at":iso(row["completed_at"])} for i,row in enumerate(rows)],
                    "max_score":5000,"question_count":5}

    def full_review(self,package,base,score,usage,ep):
        answer=package.answer()
        return {"question":package.question(ep,base),"score":score,
                "inspections":urls(package.all_inspections(review=True),base),"matches":urls(package.all_matches(review=True),base),
                "terrain":urls(package.terrain(),base) if package.terrain_available else None,
                "annotations":urls(package.annotations(),base),"tool_usage":usage,
                "explanation":answer.get("explanation",""),"review_variants":answer.get("review_variants",{}),"technical_effects":answer.get("technical_effects",[]),"provenance":package.provenance()}

    def review(self,sid,token,prefix):
        with connection(self.settings) as conn:
            session=self.authenticate(conn,sid,token)
            qstate=self.question_state(conn,session)
            if not qstate["score_json"]:
                fail(403,"review_locked","提交定位后免费开放完整复盘。")
            package=self.package(conn,session)
            usage=self.unlocked_raw(conn,sid,package)["tool_usage"]
            return self.full_review(package,self.asset_base(sid,package.question_id,prefix),json.loads(qstate["score_json"]),usage,qstate["remaining_ep"])

    def next(self,sid,token,body):
        req_id=body.get("request_id"); fp=fingerprint("next",body)
        with transaction(self.settings) as conn:
            session=self.authenticate(conn,sid,token)
            cached=self.cached(conn,sid,req_id,fp)
            if cached is not None:
                return cached
            if body.get("question_id") is not None:
                self.require_current(session,body)
            if session["status"]=="playing":
                fail(409,"question_not_submitted","请先提交本题定位。")
            if session["status"]=="finished":
                return self.state(conn,session)
            index=session["question_index"]
            if index+1 >= len(json.loads(session["question_ids"])):
                conn.execute("UPDATE game_sessions SET status='finished' WHERE session_id=?",(sid,))
            else:
                conn.execute("UPDATE game_sessions SET question_index=question_index+1,status='playing' WHERE session_id=?",(sid,))
            result=self.state(conn,self.authenticate(conn,sid,token))
            self.store_cache(conn,sid,req_id,fp,result)
            return result

    def summary(self,sid,token):
        with connection(self.settings) as conn:
            session=self.authenticate(conn,sid,token)
            results=[]
            for qid in json.loads(session["question_ids"]):
                state=self.question_state(conn,session,qid)
                if state["score_json"]:
                    results.append(json.loads(state["score_json"]))
            stats={"inspect":0,"match":0,"terrain":0}
            for row in conn.execute("SELECT tool,COUNT(*) AS n FROM game_unlocks WHERE session_id=? GROUP BY tool",(sid,)):
                stats[row["tool"]]=row["n"]
            return {"session_id":sid,"status":session["status"],"total_score":session["total_score"],
                    "average_error_km":round(sum(s["distance_km"] for s in results)/len(results),2) if results else None,
                    "results":results,"tool_stats":stats,"remaining_ep_total":sum(s["remaining_ep"] for s in results)}

    def tutorial_package(self,conn):
        # Deliberately whitelist a single real V3 practice question. It is
        # public in the tutorial and must not make other game assets public.
        row=conn.execute("SELECT * FROM dataset_questions WHERE question_id=?",("v3_0150",)).fetchone()
        if row is not None:
            package=Package(row,self.settings)
            if package.manifest.get("dataset_revision")=="v3" and package.terrain_available and any(t.get("inspect_available") and t.get("match_available") for t in package.targets):
                return package
        rows=dataset_rows(conn,True)
        return Package(rows[0],self.settings) if rows else None

    def tutorial(self,prefix):
        with connection(self.settings) as conn:
            package=self.tutorial_package(conn)
            if package is None:
                fail(503,"tutorial_not_ready","请先导入新手示例。")
            result=self.full_review(package,f"{prefix}/api/v1/tutorial/assets/{package.question_id}",None,[],100)
            return {**result,"answer":package.answer(),"free":True}

    def session_asset(self,sid,token,qid,path):
        with connection(self.settings) as conn:
            session=self.authenticate(conn,sid,token)
            state=self.question_state(conn,session,qid)
            if not state or (qid!=self.current_id(session) and not state["score_json"]):
                fail(404,"asset_not_found","资源不存在或无权访问。")
            package=Package.get(conn,self.settings,qid)
            allowed=asset_paths(package.image)
            if state["score_json"]:
                allowed |= asset_paths(package.all_inspections()) | asset_paths(package.all_matches()) | asset_paths(package.annotations())
                if package.terrain_available:
                    allowed|=asset_paths(package.terrain())
            else:
                allowed|=asset_paths(self.unlocked_raw(conn,sid,package))
            return package.asset(path,allowed)

    def tutorial_asset(self,qid,path):
        with connection(self.settings) as conn:
            package=self.tutorial_package(conn)
            if package is None or package.question_id!=qid:
                fail(404,"asset_not_found","资源不存在或无权访问。")
            allowed=asset_paths(package.image)|asset_paths(package.all_inspections())|asset_paths(package.all_matches())|asset_paths(package.annotations())
            if package.terrain_available:
                allowed|=asset_paths(package.terrain())
            return package.asset(path,allowed)

    def health(self):
        with connection(self.settings) as conn:
            count=len(dataset_rows(conn,False)); tutorial=bool(dataset_rows(conn,True))
        return {"status":"ok" if count and tutorial else "not_ready","schema_version":"1.0","game_questions":count,"tutorial_available":tutorial}
