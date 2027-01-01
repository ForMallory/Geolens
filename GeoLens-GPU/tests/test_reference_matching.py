"""Offline software fixtures only. Unit-test vectors/images are synthetic;
no fabricated model result is part of the supplied question/reference corpus.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import cv2
import numpy as np
from PIL import Image

SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
if str(SCRIPTS) not in sys.path:sys.path.insert(0,str(SCRIPTS))
import region_features as rf
import match_pilot as mp
from selectable_regions import build_fallback


def writej(path, data):
    Path(path).write_text(json.dumps(data),encoding="utf-8")

def row(group_id,role,digest="a"*64):
    return {"group_id":group_id,"role":role,"sha256":digest,"image_path":f"images/{group_id}.png",
            "author":"Unit test fixture","source_page":"https://example.invalid","license":"test fixture",
            "license_url":"https://example.invalid/license","latitude":0,"longitude":0}

def create_image_manifest(root,group_id,role,array):
    r=row(group_id,role)
    p=root/r["image_path"];p.parent.mkdir(exist_ok=True,parents=True)
    Image.fromarray(array).save(p)
    r.update(width=array.shape[1],height=array.shape[0],sha256=hashlib.sha256(p.read_bytes()).hexdigest())
    return r

def fake_model_files(output,r,category):
    """Explicit mocked upstream outputs for API/schema tests, not GPU results."""
    d=output/r["group_id"];d.mkdir(exist_ok=True,parents=True)
    w,h=r["width"],r["height"];ms=np.zeros((1,h,w),bool)
    ms[0,5:h//2,5:w//2]=True
    bb=rf.area_bbox(ms[0])
    np.savez_compressed(d/"sam_masks.npz",masks=np.packbits(ms,axis=-1),width=w,height=h,scores=np.array([.8],np.float32))
    inst={"instance_id":"mask_000","mask_index":0,"bbox":bb,"area_pixels":int(ms[0].sum()),
          "area_fraction":float(ms[0].mean()),"predicted_iou":.8,"label":"tree",
          "label_source":"UNIT TEST synthetic fixture","semantic_majority":"tree","semantic_purity":1.0}
    writej(d/"sam_instances.json",{"instances":[inst]})
    writej(d/"detections.json",{"detections":[]})
    Image.fromarray(np.full((h,w),1,np.uint8)).save(d/"semantic.png")
    writej(d/"semantic.json",{"mapping":{"1":"tree"}})
    fallback,ids=build_fallback(d)
    regions=rf.collect_regions(r,[inst],[],fallback["regions"],w,h,role_is_ref(r))
    for rec in regions:
        rec.update(feature_status="embedded",feature_category=category,crop_bbox=rec["bbox"])
    # DINO-shaped unit vector ONLY for verifying file interoperability/ranking.
    V=np.zeros((len(regions),384),np.float32);V[:,0]=1
    np.savez_compressed(d/"features.npz",descriptors=V[:1],instance_indices=np.array([0],np.int32),
                        region_descriptors=V,region_indices=np.arange(len(V),dtype=np.int32))
    writej(d/"features.json",{"region_schema_version":3,"source_sha256":r["sha256"],"feature_scope":"references" if role_is_ref(r) else "questions",
           "model":mp.MODEL,"revision":mp.REVISION,"dimension":384,"instances":regions[:1],"regions":regions,
           "dependency_fingerprint":rf.dependency_fingerprint(d)})
    return d

def role_is_ref(r):return r["role"]=="reference_candidate"

class MatchingTests(unittest.TestCase):
    def test_specific_category_and_ade_synonyms(self):
        expected={"license plate":"plate","road marking":"road_marking","speed limit sign":"road_sign","signboard":"text",
                  "fire hydrant":"fire_hydrant","power line":"utility_pole","street light":"public_facility",
                  "church":"religious_architecture","building, edifice":"building","road, route":"road_surface",
                  "palm tree":"vegetation","rice paddy":"crop","lake":"water_landform","mountain":"geology",
                  "snow":"snow_ice","train tracks":"railway","lighthouse":"port","bus":"transport","bridge":"settlement_layout"}
        for label,category in expected.items():
            self.assertEqual(rf.category_for_label(label),category,label)
        self.assertIsNone(rf.category_for_label("sky"))
        self.assertIsNone(rf.category_for_label("person"))

    def test_semantic_fallback_and_reference_only_box(self):
        ms=np.zeros((1,32,48),bool);ms[0,4:13,3:14]=True
        one={"instance_id":"mask_000","mask_index":0,"bbox":[3,4,14,13],"area_pixels":99,"area_fraction":99/(32*48),"label":"tree","label_source":"test"}
        sem=np.zeros((32,48),np.uint16);sem[16:24,20:30]=7
        residual={"region_id":7,"label":"road","bbox":[20,16,30,24],"area_pixels":80}
        det={"detection_id":"det_001","label":"license plate","bbox":[30,2,46,10],"score":.8}
        q=rf.collect_regions({},[one],[det],[residual],48,32,False)
        self.assertEqual([x["instance_id"] for x in q],["mask_000","sem_7"])
        self.assertEqual(q[1]["feature_category"],"road_surface")
        self.assertEqual(rf.region_mask(q[1],ms,sem,48,32).sum(),80)
        ref=rf.collect_regions({},[one],[det],[residual],48,32,True)
        self.assertEqual(ref[-1]["region_type"],"detector_box_not_instance")
        self.assertEqual(ref[-1]["feature_category"],"plate")
        self.assertEqual(rf.region_mask(ref[-1],ms,sem,48,32).sum(),128)

    def test_curated_whole_image_guard(self):
        # A curated primary tag permits a transparent image-level candidate, but
        # broad legacy image tags must not silently relabel arbitrary pixels.
        raw={"feature_category":"plate","visual_review_status":"accepted"}
        refs=rf.collect_regions(raw,[],[],[],32,32,True)
        self.assertEqual(refs[0]["region_type"],"curated_whole_reference_image_not_object")
        self.assertNotIn("recognition_score",refs[0]);self.assertIsNone(refs[0]["label"])
        self.assertEqual(rf.collect_regions(raw,[],[],[],32,32,False),[])
        self.assertEqual(rf.collect_regions({"feature_tags":["plate"]},[],[],[],32,32,True),[])

    def test_role_and_duplicate_rejection(self):
        with tempfile.TemporaryDirectory() as x:
            root=Path(x);a=np.zeros((20,20,3),np.uint8)
            r=create_image_manifest(root,"r","reference_candidate",a)
            f=root/"ref.jsonl";f.write_text(json.dumps(r)+"\n")
            self.assertEqual(len(rf.read_manifest(f,root,"references")),1)
            with self.assertRaises(ValueError):rf.read_manifest(f,root,"questions")
            q={**r,"group_id":"q","role":"question_candidate"}
            with self.assertRaises(ValueError):rf.ensure_disjoint([q],[r])

    def test_ranking_never_uses_category_mismatch_or_same_bytes(self):
        a=row("r1","reference_candidate","a"*64);b=row("r2","reference_candidate","b"*64);c=row("r3","reference_candidate","c"*64)
        feature=lambda name,category:{"instance_id":name,"feature_category":category}
        records=[(a,feature("r11","plate")),(b,feature("r21","plate")),(b,feature("r22","plate")),(c,feature("r31","road_sign"))]
        X=np.array([[1,0],[.8,.6],[.6,.8],[1,0]],np.float32)
        out,count=mp.ranked_candidates(np.array([1.,0.],np.float32),X,records,"plate","q","a"*64,5)
        self.assertEqual(count,2)
        self.assertEqual(len(out),1);self.assertEqual(out[0][0],1)
        self.assertAlmostEqual(out[0][1],.8,places=6)
        self.assertEqual(mp.ranked_candidates(np.array([1.,0.],np.float32),X,records,"snow_ice","q","a"*64),([],0))

    def test_actual_sift_and_ransac_on_synthetic_transform(self):
        # Real OpenCV keypoint + descriptor extraction with a deterministic
        # known affine transform; confirms correspondence implementation only.
        rng=np.random.default_rng(51)
        im=np.zeros((300,300),np.uint8)
        for i in range(100):
            x,y=rng.integers(13,287,2);r=int(rng.integers(2,8));c=int(rng.integers(90,255))
            cv2.circle(im,(int(x),int(y)),r,c,-1)
            if i%3==0:cv2.line(im,(int(x),int(y)),(int(x+8),int(y+12)),c//2,2)
        M=np.float32([[1,0,4],[0,1,7]])
        warped=cv2.warpAffine(im,M,(300,300))
        sift=cv2.SIFT_create(nfeatures=500)
        k1,d1=sift.detectAndCompute(im,None);k2,d2=sift.detectAndCompute(warped,None)
        p1=np.array([k.pt for k in k1],np.float32);p2=np.array([k.pt for k in k2],np.float32)
        result=mp.verify_local(p1,d1,90000,p2,d2,90000)
        self.assertTrue(result["geometric_verification"],result)
        self.assertGreater(result["inlier_count"],8)
        self.assertEqual(len(result["source_keypoints"]),len(result["matches"]))
        delta=np.asarray(result["reference_keypoints"])-np.asarray(result["source_keypoints"])
        self.assertTrue(np.allclose(np.median(delta,axis=0),[4,7],atol=1))
        no=mp.verify_local(p1[:0],None,90000,p2,d2,90000)
        self.assertFalse(no["geometric_verification"]);self.assertEqual(no["matches"],[])

    def test_cli_sam_and_semantic_to_reference_only(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);data=root/"data";data.mkdir()
            rng=np.random.default_rng(77)
            src=rng.integers(0,255,(96,96,3),dtype=np.uint8)
            src2=np.roll(src,1,axis=0).copy()
            q=create_image_manifest(data,"q","question_candidate",src)
            ref=create_image_manifest(data,"r","reference_candidate",src2)
            (data/"pilot25.jsonl").write_text(json.dumps(q)+"\n")
            (data/"reference_manifest.jsonl").write_text(json.dumps(ref)+"\n")
            qout=root/"results"/"pilot";rout=root/"results"/"references"
            qd=fake_model_files(qout,q,"vegetation");rd=fake_model_files(rout,ref,"vegetation")
            env={"GEOLENS_OUTPUT":"results/pilot","GEOLENS_REFERENCE_OUTPUT":"results/references",
                 "GEOLENS_MANIFEST":"pilot25.jsonl","GEOLENS_REFERENCE_MANIFEST":"reference_manifest.jsonl"}
            import os
            with patch.object(mp,"P",root),patch.dict(os.environ,env):
                mp.main(["--top-k","1"])
            result=json.loads((qd/"matching.json").read_text())
            matches=result["matches"]
            self.assertEqual({x["source_instance_id"] for x in matches},{"mask_000","sem_1"})
            for m in matches:
                self.assertEqual(m["reference_group_id"],"r")
                self.assertEqual(m["reference_feature_category"],"vegetation")
                self.assertNotIn("latitude",m["reference_source"])
                self.assertNotIn("longitude",m["reference_source"])
                if not m["geometric_verification"]:self.assertEqual(m["matches"],[])
            self.assertFalse((rd/"matching.json").exists())
            self.assertTrue((qout/"matching_qa.json").is_file())
            # Stale dependency changes are not silently trusted.
            writej(rd/"semantic.json",{"mapping":{"1":"different"}})
            with self.assertRaises(ValueError):mp.load_features(ref,rout,"references")

if __name__=="__main__":unittest.main()
