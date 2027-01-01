"""Offline combine existing reference rows and the screened targeted reference corpus.
Copy only verified real image files; never create question rows. Original source
metadata is retained for attribution; precise legacy coordinates are not needed
for appearance retrieval and are excluded from this derived manifest.
"""
from __future__ import annotations
import argparse,hashlib,json,shutil
from pathlib import Path
from PIL import Image

def load(path):
 return [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines() if s.strip()]

def check(row,source):
 p=(source/row["image_path"]).resolve()
 if not p.is_relative_to(source.resolve()) or not p.is_file():raise ValueError("invalid source image path")
 actual=hashlib.sha256(p.read_bytes()).hexdigest()
 if actual!=row["sha256"]:raise ValueError(f"SHA mismatch {row['group_id']}")
 with Image.open(p) as im:
  if im.size!=(row["width"],row["height"]) or im.getexif():raise ValueError(f"dimensions/metadata mismatch {row['group_id']}")
  im.verify()
 for k in ("source_page","author","license","license_url"):
  if not str(row.get(k,"")).strip():raise ValueError(f"attribution missing {row['group_id']}:{k}")
 return p

def main():
 ap=argparse.ArgumentParser();ap.add_argument("--legacy-data",type=Path,required=True);ap.add_argument("--targeted",type=Path,required=True);ap.add_argument("--output-data",type=Path,required=True);args=ap.parse_args()
 base={x["group_id"]:x for x in load(args.legacy_data/"manifest.jsonl") if x["role"]=="reference_candidate"}
 index={x["group_id"]:x for x in load(args.targeted/"legacy_reference_index.jsonl")}
 if set(base)!=set(index):raise ValueError("legacy manifest/index IDs differ")
 entries=[]
 for gid in sorted(base):
  old,meta=base[gid],index[gid]
  if old["sha256"]!=meta["sha256"]:raise ValueError(f"legacy index digest mismatch {gid}")
  row={k:old[k] for k in ("group_id","image_path","role","category","width","height","size_bytes","sha256","dhash64","phash63","author","license","license_url","source_page","file_title","source_description","original_image_url","image_processing","coordinate_reliability") if k in old}
  row.update({k:meta[k] for k in ("original_asset_branch","original_asset_path","original_scene_category","feature_tags","region_label","continent","region_label_basis","review_status","preferred","limitations") if k in meta})
  row.update(usage="reference_only_never_a_question",question_import="never",model_status="not_run_in_v3",match_status="not_run_in_v3",
             geography_verification="Approximate source category or public geotag; no field verification; precise coordinates intentionally omitted.")
  entries.append((row,args.legacy_data))
 for original in load(args.targeted/"manifest.jsonl"):
  row={k:v for k,v in original.items() if k not in ("latitude","longitude","geotag","coordinate","coordinates")}
  if row.get("role")!="reference_candidate" or row.get("question_import")!="never":raise ValueError("wrong targeted role")
  row["category"]=row.get("feature_category","reference")
  if not row.get("license_url") and row.get("license","").casefold()=="public domain":
   row["license_url"]=row["source_page"]
   row["license_url_basis"]="Original source file page with public-domain declaration; original index supplied no separate license URL."
  row["model_status"]="not_run_in_v3";row["match_status"]="not_run_in_v3"
  entries.append((row,args.targeted))
 if len({r["group_id"] for r,_ in entries})!=len(entries) or len({r["sha256"] for r,_ in entries})!=len(entries):
  raise ValueError("duplicate reference IDs or image bytes")
 out=args.output_data
 (out/"images").mkdir(parents=True,exist_ok=True)
 for row,source in entries:
  image=check(row,source)
  dest=(out/row["image_path"]).resolve()
  if not dest.is_relative_to(out.resolve()):raise ValueError("reference output traversal")
  dest.parent.mkdir(parents=True,exist_ok=True)
  if dest.exists():
   if hashlib.sha256(dest.read_bytes()).hexdigest()!=row["sha256"]:raise ValueError(f"refuse overwrite {dest}")
  else:shutil.copy2(image,dest)
 rows=[r for r,_ in entries]
 dst=out/"reference_manifest.jsonl"
 dst.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf-8")
 print(f"Verified and copied {len(rows)} distinct reference images ({len(base)} legacy + {len(rows)-len(base)} newly targeted); no question coordinates added.")
if __name__=="__main__":main()
