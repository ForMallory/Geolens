"""Actual cross-corpus DINOv2 retrieval + masked SIFT/RANSAC (v3).

Only question regions query the dedicated reference corpus. Never retrieve a
different question, treat source country tags as predictions, or create invented
local points. A 2D geometric hypothesis is not verified geographic identity.
"""
from __future__ import annotations
import argparse
from collections import Counter, OrderedDict
import json
import os
from pathlib import Path
import time
import numpy as np
import cv2
from PIL import Image
from region_features import (
    REGION_SCHEMA_VERSION, MEANINGFUL_CATEGORIES, ensure_disjoint, normalize_label,
    read_manifest, reference_metadata, validate_image_digest, bbox_mask, dependency_fingerprint,
)

P = Path(__file__).resolve().parents[1]
MODEL = "facebook/dinov2-small"
REVISION = "ed25f3a31f01632728cabb09d1542f84ab7b0056"
cv2.setNumThreads(2)
cv2.setRNGSeed(20270101)


def write(path,val):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(val,ensure_ascii=False,allow_nan=False,indent=2),encoding="utf-8")
    tmp.replace(path)


def load_features(row, output, scope):
    d=Path(output)/row["group_id"]
    meta=json.loads((d/"features.json").read_text(encoding="utf-8"))
    if (meta.get("region_schema_version")!=REGION_SCHEMA_VERSION or
        meta.get("source_sha256")!=row["sha256"] or meta.get("feature_scope")!=scope or
        meta.get("model")!=MODEL or meta.get("revision")!=REVISION or meta.get("dependency_fingerprint")!=dependency_fingerprint(d)):
        raise ValueError(f"{row['group_id']}: stale or wrong-scope features; rerun v3 feature extraction")
    regions=meta["regions"]
    ids=[x["instance_id"] for x in regions]
    if len(ids)!=len(set(ids)):raise ValueError(f"{row['group_id']}: duplicate region IDs")
    if scope=="questions" and any(x["region_type"] not in ("sam_instance","semantic_connected_component_not_instance") for x in regions):
        raise ValueError("reference-only box/whole-image region leaked into question results")
    with np.load(d/"features.npz",allow_pickle=False) as z:
        feats=np.array(z["region_descriptors"],dtype=np.float32)
        indices=np.array(z["region_indices"])
    if feats.ndim!=2 or indices.ndim!=1 or len(feats)!=len(indices) or feats.shape[1]!=meta["dimension"]:
        raise ValueError(f"{row['group_id']}: dimensional mismatch")
    if not np.issubdtype(indices.dtype,np.integer) or len(np.unique(indices))!=len(indices):
        raise ValueError(f"{row['group_id']}: invalid region indices")
    if len(indices) and (indices.min()<0 or indices.max()>=len(regions)):
        raise ValueError(f"{row['group_id']}: region index outside metadata")
    if not np.isfinite(feats).all() or (len(feats) and not np.allclose(np.linalg.norm(feats,axis=1),1,atol=1e-4)):
        raise ValueError(f"{row['group_id']}: descriptors not finite unit vectors")
    expected={i for i,r in enumerate(regions) if r.get("feature_status")=="embedded"}
    if expected != set(map(int,indices)):raise ValueError(f"{row['group_id']}: feature index/metadata mismatch")
    if any(regions[int(i)].get("feature_category") not in MEANINGFUL_CATEGORIES for i in indices):
        raise ValueError(f"{row['group_id']}: embedded category missing")
    return regions,indices,feats


class Geometry:
    """Bound memory: retain at most 3 decoded images and 512 SIFT descriptors."""
    def __init__(self,root,rows,paths,max_context=3,max_sift=512):
        self.root=Path(root);self.rows=rows;self.paths=paths
        self.max_context=max_context;self.max_sift=max_sift
        self.context=OrderedDict();self.cache=OrderedDict()

    @staticmethod
    def _put(cache,key,value,max_size):
        cache[key]=value;cache.move_to_end(key)
        while len(cache)>max_size:cache.popitem(last=False)
        return value

    def image_context(self,q):
        if q in self.context:
            self.context.move_to_end(q);return self.context[q]
        row=self.rows[q];d=self.paths[q]/q
        rgb=np.asarray(Image.open(self.root/row["image_path"]).convert("RGB"))
        with np.load(d/"sam_masks.npz",allow_pickle=False) as z:
            packed=np.asarray(z["masks"]);w,h=int(z["width"]),int(z["height"])
        sem=np.asarray(Image.open(d/"semantic_fallback.png"))
        if rgb.shape[:2]!=(h,w) or sem.shape!=(h,w):
            raise ValueError(f"{q}: geometry dimensions differ")
        return self._put(self.context,q,(rgb,packed,sem,w,h),self.max_context)

    def sift(self,q,r):
        key=(q,r["instance_id"])
        if key in self.cache:
            self.cache.move_to_end(key);return self.cache[key]
        rgb,packed,sem,w,h=self.image_context(q)
        kind=r["region_type"]
        if kind=="sam_instance":
            idx=int(r["mask_index"])
            if idx<0 or idx>=len(packed):raise ValueError(f"{q}: bad SAM mask index")
            mask=np.unpackbits(packed[idx],axis=-1,count=w).astype(bool)
        elif kind=="semantic_connected_component_not_instance":
            mask=sem==int(r["region_id"])
        elif kind=="detector_box_not_instance":
            mask=bbox_mask(r["bbox"],w,h)
        elif kind=="curated_whole_reference_image_not_object":
            mask=np.ones((h,w),bool)
        else:raise ValueError(f"{q}: unknown region type")
        if mask.shape!=(h,w) or int(mask.sum())!=int(r["area_pixels"]):
            raise ValueError(f"{q}/{r['instance_id']}: invalid mask dimensions/area")
        x1,y1,x2,y2=map(int,r["crop_bbox"])
        if not (0<=x1<x2<=w and 0<=y1<y2<=h):
            raise ValueError(f"{q}: crop bbox invalid")
        gray=cv2.cvtColor(rgb[y1:y2,x1:x2],cv2.COLOR_RGB2GRAY)
        mm=mask[y1:y2,x1:x2].astype(np.uint8)*255
        sift=cv2.SIFT_create(nfeatures=500)
        kp,des=sift.detectAndCompute(gray,mm)
        pts=np.array([[p.pt[0]+x1,p.pt[1]+y1] for p in kp],np.float32).reshape(-1,2)
        return self._put(self.cache,key,(pts,des,(x2-x1)*(y2-y1)),self.max_sift)

    def verify(self,q,a,ref,b):
        p,da,area1=self.sift(q,a);k,db,area2=self.sift(ref,b)
        return verify_local(p,da,area1,k,db,area2)


def verify_local(source_points,source_descriptors,source_area,ref_points,ref_descriptors,ref_area):
    """Mutual Lowe-ratio SIFT + homography RANSAC, no fabricated correspondences."""
    p,da,k,db=source_points,source_descriptors,ref_points,ref_descriptors
    base={"local_method":"OpenCV SIFT + mutual Lowe ratio 0.75 + homography RANSAC 3 px",
          "source_keypoint_count":len(p),"reference_keypoint_count":len(k),"local_match_count":0,
          "inlier_count":0,"inlier_ratio":0.0,"geometric_verification":False,
          "source_keypoints":[],"reference_keypoints":[],"matches":[],
          "geometry_caveat":"Local 2D patch consistency only; not proof of same object, location or country."}
    if da is None or db is None or min(len(da),len(db))<4:return base
    matcher=cv2.BFMatcher(cv2.NORM_L2)
    def lowe(a,b):
        return {first.queryIdx:first.trainIdx for pair in matcher.knnMatch(a,b,k=2) if len(pair)==2
                for first,second in [pair] if first.distance<.75*second.distance}
    fwd=lowe(da,db);back=lowe(db,da)
    good=[(i,j) for i,j in fwd.items() if back.get(j)==i]
    base["local_match_count"]=len(good)
    if len(good)<4:return base
    p1=np.array([p[i] for i,j in good],np.float32);p2=np.array([k[j] for i,j in good],np.float32)
    H,valid=cv2.findHomography(p1,p2,cv2.RANSAC,3.0,maxIters=2000,confidence=.995)
    if H is None or valid is None or not np.isfinite(H).all() or np.linalg.matrix_rank(H)<3:return base
    ix=np.flatnonzero(valid.ravel());n=len(ix);ratio=n/len(good)
    coverage1=float(cv2.contourArea(cv2.convexHull(p1[ix]))) if n>=3 else 0.
    coverage2=float(cv2.contourArea(cv2.convexHull(p2[ix]))) if n>=3 else 0.
    if n:
        projected=cv2.perspectiveTransform(p1[ix].reshape(-1,1,2),H).reshape(-1,2)
        error=np.linalg.norm(projected-p2[ix],axis=1)
        med=float(np.median(error)) if np.isfinite(error).all() else None
    else:med=None
    hull1=coverage1/max(1,source_area);hull2=coverage2/max(1,ref_area)
    verified=bool(n>=8 and ratio>=.35 and hull1>=.035 and hull2>=.035 and med is not None and med<=3.0)
    base.update(inlier_count=n,inlier_ratio=ratio,geometric_verification=verified,
                source_hull_fraction=hull1,reference_hull_fraction=hull2,reprojection_median_px=med)
    if verified:
        base.update(source_keypoints=p1[ix].tolist(),reference_keypoints=p2[ix].tolist(),matches=[[l,l] for l in range(n)])
    return base


def ranked_candidates(vector,ref_vectors,records,category,group_id,sha256,top_k=5, minimum_cosine=-1.0):
    """Semantic compatibility gate, then genuine cosine ranking, distinct images."""
    eligible=[i for i,(row,region) in enumerate(records)
              if region["feature_category"]==category and row["group_id"]!=group_id and row["sha256"]!=sha256]
    if not eligible:return [],0
    scores=ref_vectors[eligible]@vector
    order=sorted(range(len(eligible)),key=lambda j:(-float(scores[j]),records[eligible[j]][0]["group_id"],records[eligible[j]][1]["instance_id"]))
    seen=set();candidates=[]
    for j in order:
        index=eligible[j]
        similarity=float(np.clip(scores[j],-1,1))
        if similarity<minimum_cosine:break
        row,region=records[index]
        if row["group_id"] in seen:continue
        seen.add(row["group_id"])
        candidates.append((index,similarity))
        if len(candidates)>=top_k:break
    return candidates,len(eligible)


def no_candidate(region,reason,pool_size=0):
    return {"source_instance_id":region["instance_id"],"source_region_type":region["region_type"],
        "source_bbox":region["bbox"],"source_label":region.get("label"),"source_feature_category":region.get("feature_category"),
        "source_category_basis":region.get("category_basis"),"status":reason,
        "candidate_pool_size":pool_size,"similarity_score":None,"matches":[],"geometric_verification":False}


def main(argv=None):
    ap=argparse.ArgumentParser()
    ap.add_argument("--top-k",type=int,default=int(os.environ.get("GEOLENS_MATCH_TOP_K","5")))
    ap.add_argument("--minimum-cosine",type=float,default=float(os.environ.get("GEOLENS_MATCH_MIN_COSINE","-1")))
    args=ap.parse_args(argv)
    if not (1<=args.top_k<=20) or not (-1<=args.minimum_cosine<=1):raise ValueError("invalid retrieval options")
    root=P/"data"
    qout=P/os.environ.get("GEOLENS_OUTPUT","results/pilot")
    rout=P/os.environ.get("GEOLENS_REFERENCE_OUTPUT","results/references")
    if qout.resolve()==rout.resolve():raise ValueError("question and reference output roots must differ")
    questions=read_manifest(root/os.environ.get("GEOLENS_MANIFEST","pilot25.jsonl"),root,"questions")
    references=read_manifest(root/os.environ.get("GEOLENS_REFERENCE_MANIFEST","reference_manifest.jsonl"),root,"references")
    ensure_disjoint(questions,references)
    begin=time.perf_counter()
    records=[];vectors=[];ref_counts=Counter()
    for row in references:
        validate_image_digest(row,root)
        regions,indices,descriptors=load_features(row,rout,"references")
        # QA never permits outputs identifying references as questions.
        for i,vector in zip(indices,descriptors):
            rec=regions[int(i)]
            records.append((row,rec));vectors.append(vector);ref_counts[rec["feature_category"]]+=1
    if not records:raise RuntimeError("reference corpus has no actual v3 DINOv2 descriptors")
    X=np.stack(vectors).astype(np.float32)
    geom=Geometry(root,{r["group_id"]:r for r in questions+references},
                 {**{r["group_id"]:qout for r in questions},**{r["group_id"]:rout for r in references}})
    overall=Counter();question_categories=Counter();matched_categories=Counter();geometry_categories=Counter();details=[]
    for q in questions:
        validate_image_digest(q,root)
        qid=q["group_id"];regions,indices,desc=load_features(q,qout,"questions")
        if desc.shape[1]!=X.shape[1]:raise ValueError("query/reference descriptor dimensions differ")
        index_to_vector={int(i):v for i,v in zip(indices,desc)}
        rows=[]
        for i,region in enumerate(regions):
            category=region.get("feature_category")
            if category:question_categories[category]+=1
            if i not in index_to_vector:
                reason="too_small_for_feature_crop" if region.get("feature_status")=="too_small" else "unassigned_or_not_meaningful_category"
                rows.append(no_candidate(region,reason))
                continue
            candidates,pool_size=ranked_candidates(index_to_vector[i],X,records,category,qid,q["sha256"],args.top_k,args.minimum_cosine)
            if not candidates:
                rows.append(no_candidate(region,"no_label_compatible_reference" if pool_size==0 else "no_reference_above_cosine_threshold",pool_size))
                continue
            tested=[]
            for rank,(j,sim) in enumerate(candidates,start=1):
                ref,other=records[j]
                g=geom.verify(qid,region,ref["group_id"],other)
                tested.append((rank,j,sim,g))
            # Prefer the highest cosine among candidates with actual geometric
            # verification; else keep the top visual candidate with no lines.
            rank,j,sim,g=next((x for x in tested if x[3]["geometric_verification"]),tested[0])
            ref,other=records[j]
            basis="same_assigned_label" if normalize_label(region.get("label")) and normalize_label(region.get("label"))==normalize_label(other.get("label")) else "same_compatible_feature_category"
            rows.append({"source_instance_id":region["instance_id"],"source_region_type":region["region_type"],
                "source_bbox":region["bbox"],"source_label":region.get("label"),"source_feature_category":category,
                "source_category_basis":region.get("category_basis"),"reference_group_id":ref["group_id"],
                "reference_instance_id":other["instance_id"],"reference_region_type":other["region_type"],
                "reference_bbox":other["bbox"],"reference_label":other.get("label"),
                "reference_feature_category":other["feature_category"],"reference_category_basis":other.get("category_basis"),
                "reference_source":reference_metadata(ref),"candidate_basis":basis,"candidate_pool_size":pool_size,
                "similarity_metric":"L2-normalized DINOv2 CLS cosine similarity","similarity_score":sim,
                "retrieval_rank":rank,"retrieval_tested":len(tested),"selection_basis":"highest cosine among verified 2D candidates" if g["geometric_verification"] else "highest cosine; geometry not verified",
                "status":"geometrically_verified_candidate" if g["geometric_verification"] else "visual_similarity_candidate_not_geometry_verified",
                "note":"Real offline visual similarity and local 2D verification only. Not a verified place/country or geography probability. Candidate requires human visual review.",**g})
            matched_categories[category]+=1
            if g["geometric_verification"]:geometry_categories[category]+=1
        for r in rows:overall[r["status"]]+=1
        write(qout/qid/"matching.json",{"schema_version":3,"feature_model":MODEL,"feature_revision":REVISION,
            "query_scope":"question_candidates_only","pool":"dedicated reference_candidate corpus only; categories based on actual region or explicitly marked image-level reference fallback",
            "reference_count":len(references),"reference_descriptor_count":len(records),
            "threshold_policy":{"minimum_cosine":args.minimum_cosine,"top_k_distinct_reference_images":args.top_k,
                 "geometry":"Mutual SIFT Lowe ratio + RANSAC >=8 inliers, ratio>=0.35, both ROI hull fractions>=0.035, median reprojection<=3 px. Geometric consistency is not geographic verification.",
                 "note":"No validated global cosine threshold; a candidate is not an accepted geographic clue without review."},
            "matches":rows})
        log={"group_id":qid,"regions":len(rows),"sam_instances":sum(x["source_region_type"]=="sam_instance" for x in rows),
             "semantic_regions":sum(x["source_region_type"]=="semantic_connected_component_not_instance" for x in rows),
             "retrieval_candidates":sum(bool(x.get("reference_group_id")) for x in rows),
             "geometry_verified":sum(bool(x["geometric_verification"]) for x in rows)}
        details.append(log);print(json.dumps(log,ensure_ascii=False),flush=True)
    summary={"status":"computed_actual_model_candidate_retrieval_not_geographic_verification",
             "questions":len(questions),"reference_images":len(references),"reference_descriptors":len(records),
             "reference_regions_by_category":dict(ref_counts),"question_regions_by_category":dict(question_categories),
             "retrieval_candidates_by_category":dict(matched_categories),"geometry_candidates_by_category":dict(geometry_categories),
             "uncovered_question_categories":sorted(set(question_categories)-set(ref_counts)),
             "status_counts":dict(overall),"per_question":details,"elapsed_s":time.perf_counter()-begin,
             "references_are_never_scored":True,"note":"Counts measure output coverage, not retrieval accuracy or geography."}
    write(qout/"matching_qa.json",summary)
    print(json.dumps(summary,ensure_ascii=False),flush=True)


if __name__=="__main__":
    main()
