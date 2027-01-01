"""Generate actual residual semantic components from SAM + SegFormer.

These are selectable connected areas, not additional instance detections.
Works for the separate reference corpus without running OCR/depth/DEM/VLM.
"""
from __future__ import annotations
import argparse,json,os
from pathlib import Path
import numpy as np
from PIL import Image
import cv2
from region_features import read_manifest

P=Path(__file__).resolve().parents[1]


def write_json(p,data):
    tmp=p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
    tmp.replace(p)


def build_fallback(d:Path):
    """Strict dimensions and stable IDs; returns metadata and exact uint16 region map."""
    d=Path(d)
    z=np.load(d/"sam_masks.npz",allow_pickle=False)
    w,h=int(z["width"]),int(z["height"])
    masks=np.unpackbits(z["masks"],axis=-1,count=w).astype(bool)
    if masks.ndim!=3 or masks.shape[1:]!=(h,w):
        raise ValueError("SAM mask dimensions differ")
    covered=masks.any(axis=0) if len(masks) else np.zeros((h,w),bool)
    sem=np.asarray(Image.open(d/"semantic.png"))
    if sem.shape!=(h,w):
        raise ValueError("semantic map dimensions differ from SAM")
    labels=json.loads((d/"semantic.json").read_text(encoding="utf-8"))["mapping"]
    ids=np.zeros((h,w),dtype=np.uint16)
    records=[]
    for cl in np.unique(sem):
        if int(cl)==0:
            continue
        binary=((sem==cl)&~covered).astype(np.uint8)
        n,parts,stats,_=cv2.connectedComponentsWithStats(binary,connectivity=8)
        for i in range(1,n):
            x,y,ww,hh,area=map(int,stats[i])
            if area<64 or len(records)>=65534:
                continue
            k=len(records)+1;ids[parts==i]=k
            records.append({"region_id":k,"semantic_class_id":int(cl),"label":labels.get(str(int(cl)),str(cl)),
                "bbox":[x,y,x+ww,y+hh],"area_pixels":area,"type":"semantic_connected_component_not_instance"})
    temp=d/"semantic_fallback.tmp.png"
    Image.fromarray(ids).save(temp)
    temp.replace(d/"semantic_fallback.png")
    data={"width":w,"height":h,"instance_union_fraction":float(covered.mean()),
          "selectable_union_fraction":float((covered|(ids>0)).mean()),"regions":records,
          "note":"Instance proposals and semantic regions are different; tiny residual areas may not be selectable; no claim of exhaustive instance segmentation."}
    write_json(d/"semantic_fallback.json",data)
    return data, ids


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--scope",choices=["questions","references"],default="questions")
    args=ap.parse_args()
    manifest=os.environ.get("GEOLENS_REFERENCE_MANIFEST","reference_manifest.jsonl") if args.scope=="references" else os.environ.get("GEOLENS_MANIFEST","pilot25.jsonl")
    output=os.environ.get("GEOLENS_REFERENCE_OUTPUT","results/references") if args.scope=="references" else os.environ.get("GEOLENS_OUTPUT","results/pilot")
    rows=read_manifest(P/"data"/manifest,P/"data",args.scope)
    for row in rows:
        d=P/output/row["group_id"]
        data,_=build_fallback(d)
        print(row["group_id"],len(data["regions"]),data["selectable_union_fraction"],flush=True)


if __name__=="__main__":
    main()
