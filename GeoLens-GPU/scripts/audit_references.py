"""Audit the dedicated reference corpus after actual vision extraction.
Checks provenance, geometry, arrays, role separation and model-output coverage.
No GPU inference or geography claim is performed by this audit.
"""
from __future__ import annotations
from collections import Counter
import json, os
from pathlib import Path
import numpy as np
from PIL import Image
from region_features import (read_manifest,validate_image_digest,region_mask,MEANINGFUL_CATEGORIES)
from match_pilot import load_features,write

P=Path(__file__).resolve().parents[1]

REVISIONS={"sam_instances.json":"de431c4043854a71d8101e17995dfe596bf101a5",
 "detections.json":"a2bb814dd30d776dcf7e30523b00659f4f141c71",
 "semantic.json":"489d5cd81a0b59fab9b7ea758d3548ebe99677da"}

def read(path):return json.loads(path.read_text(encoding="utf-8"))
def check(test,message):
 if not bool(test):raise ValueError(message)

def validate(row,root,output):
 q=row["group_id"];d=output/q
 result={"group_id":q,"errors":[]}
 try:
  path=validate_image_digest(row,root)
  with Image.open(path) as im:
   w,h=im.size
   check((w,h)==(row["width"],row["height"]) and not im.getexif(),"invalid image dimensions/EXIF")
  for name,revision in REVISIONS.items():
   meta=read(d/name)
   check(meta.get("source_sha256")==row["sha256"] and meta.get("revision")==revision,"wrong cache/model: "+name)
   if name=="detections.json":check(meta.get("prompt_version")==3,"stale detection vocabulary")
  forbidden=["ocr.json","matching.json","photo_depth.json","photo_depth.npz","photo_scene.glb","terrain.json","terrain_local.npz",
             "terrain_15km.json","terrain_15km.npz","answer_review_vlm_raw.json","answer_review.json","vlm_batches"]
  check(not any((d/name).exists() for name in forbidden),"reference contains question-only products")
  sam=read(d/"sam_instances.json")["instances"]
  with np.load(d/"sam_masks.npz",allow_pickle=False) as z:
   check((int(z["width"]),int(z["height"]))==(w,h),"SAM shape metadata")
   ms=np.unpackbits(z["masks"],axis=-1,count=w).astype(bool)
   check(ms.shape==(len(sam),h,w),"SAM mask shape")
   check(np.isfinite(z["scores"]).all(),"nonfinite SAM scores")
  check(np.array_equal(ms.sum(axis=(1,2)),[x["area_pixels"] for x in sam]),"SAM mask area mismatch")
  sem=np.asarray(Image.open(d/"semantic.png"));ids=np.asarray(Image.open(d/"semantic_fallback.png"))
  check(sem.shape==(h,w) and ids.shape==(h,w),"semantic/fallback shape")
  fallback=read(d/"semantic_fallback.json")
  check((fallback["width"],fallback["height"])==(w,h),"fallback metadata dimensions")
  regions,indices,desc=load_features(row,output,"references")
  expected_sam={r["instance_id"] for r in sam}
  expected_sem={f"sem_{r['region_id']}" for r in fallback["regions"]}
  check(expected_sam=={r["instance_id"] for r in regions if r["region_type"]=="sam_instance"},"SAM ID mismatch")
  check(expected_sem=={r["instance_id"] for r in regions if r["region_type"]=="semantic_connected_component_not_instance"},"semantic ID mismatch")
  covered=ms.any(axis=0) if len(ms) else np.zeros((h,w),bool)
  check(not np.any(covered & (ids>0)),"fallback overlaps SAM mask")
  feature_meta=read(d/"features.json")
  check(len(feature_meta["instances"])==len(sam),"legacy SAM-only metadata length")
  with np.load(d/"features.npz",allow_pickle=False) as z:
   reg_indices=z["instance_indices"];regular=z["descriptors"]
   check(len(regular)==len(reg_indices),"legacy SAM-only arrays alignment")
   included=[i for i in indices if i<len(sam)]
   check(list(reg_indices)==included and np.array_equal(regular,desc[[j for j,i in enumerate(indices) if i<len(sam)]]),"legacy SAM-only vectors differ from region vectors")
  categories=Counter();regions_by_type=Counter()
  for region in regions:
   bbox=list(map(int,region["bbox"]))
   check(0<=bbox[0]<=bbox[2]<=w and 0<=bbox[1]<=bbox[3]<=h,"region bbox out of bounds")
   mask=region_mask(region,ms,ids,w,h)
   check(int(mask.sum())==region["area_pixels"],"region geometry/area differs")
   regions_by_type[region["region_type"]]+=1
  for i in indices:
   item=regions[int(i)]
   check(item.get("feature_category") in MEANINGFUL_CATEGORIES,"unknown embedded category")
   categories[item["feature_category"]]+=1
  result.update(regions=len(regions),sam_instances=len(sam),semantic_regions=len(expected_sem),descriptors=len(desc),
       regions_by_type=dict(regions_by_type),descriptors_by_category=dict(categories))
 except Exception as e:
  result["errors"].append(f"{type(e).__name__}: {e}")
 return result

def main():
 root=P/"data";output=P/os.environ.get("GEOLENS_REFERENCE_OUTPUT","results/references")
 refs=read_manifest(root/os.environ.get("GEOLENS_REFERENCE_MANIFEST","reference_manifest.jsonl"),root,"references")
 items=[validate(row,root,output) for row in refs]
 good=[x for x in items if not x["errors"]]
 counts=Counter();types=Counter()
 for item in good:
  counts.update(item["descriptors_by_category"]);types.update(item["regions_by_type"])
 result={"status":"complete_reference_artifacts" if len(good)==len(refs) and sum(counts.values())>0 else "incomplete",
         "expected_reference_images":len(refs),"complete_reference_images":len(good),
         "reference_descriptors":sum(counts.values()),"reference_images_without_descriptors":sum(x["descriptors"]==0 for x in good),
         "descriptors_by_category":dict(counts),"regions_by_geometry_type":dict(types),
         "categories_without_descriptor":sorted(MEANINGFUL_CATEGORIES-set(counts)),"items":items,
         "note":"Actual feature artifact consistency and category coverage only; no field-verified place/country, segmentation/retrieval accuracy, or geographic prediction."}
 write(output/"reference_audit.json",result)
 print(json.dumps({k:v for k,v in result.items() if k!="items"},ensure_ascii=False),flush=True)
 return 0 if result["status"]=="complete_reference_artifacts" else 1

if __name__=="__main__":raise SystemExit(main())
