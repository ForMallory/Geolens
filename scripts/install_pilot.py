"""Install bundled real preview packages without overwriting existing questions."""
import argparse,json,shutil,sqlite3,tempfile,zipfile
from pathlib import Path
from dataset_lib import import_dataset, validate_manifest, require
def install(source,storage):
 archives=sorted(source.glob('pilot_*.zip'))
 if not archives:return
 db=storage/'geolens.sqlite3';existing=set()
 if db.exists():
  with sqlite3.connect(db) as c:
   if c.execute("select 1 from sqlite_master where type='table' and name='dataset_questions'").fetchone():existing={r[0] for r in c.execute('select question_id from dataset_questions')}
 missing={a.stem for a in archives}-existing
 if not missing:return
 with tempfile.TemporaryDirectory(prefix='geolens-pilot-') as tmp:
  root=Path(tmp)
  for a in archives:
   with zipfile.ZipFile(a) as z:
    for info in z.infolist():
     parts=Path(info.filename).parts
     require(parts and parts[0]==a.stem and not any(x in ('.','..','') for x in parts) and not Path(info.filename).is_absolute() and '\\' not in info.filename,'unsafe pilot archive member')
     require(info.file_size<=32*1024*1024,'oversized archive member')
    z.extractall(root)
  # Deduplicated references are restored from the exact source photo in
  # another bundled package. No internet access and no source-title filenames.
  for qid in sorted(missing):
   p=root/qid
   for m in json.loads((p/'matching/matches.json').read_text(encoding='utf-8')):
    path=m['reference_image']['path'];rid=m['reference_image_id']
    require(rid.startswith('ref_') and rid[4:].isdigit(),'invalid reference ID')
    require(path.startswith('matching/references/') and Path(path).name.endswith('.webp') and '..' not in Path(path).parts,'invalid reference path')
    dst=p/path
    if not dst.exists():
     dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(root/('pilot_'+rid[4:])/'image.webp',dst)
   validate_manifest(p)
  # Existing packages never get overwritten. Batch import new IDs only.
  incoming=root/'incoming';incoming.mkdir()
  for qid in sorted(missing):shutil.move(root/qid,incoming/qid)
  import_dataset(incoming,storage)
  print(f'Imported {len(missing)} real pilot preview questions.',flush=True)
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--source',type=Path,default=Path('datasets/pilot'));a.add_argument('--storage',type=Path,required=True);v=a.parse_args();install(v.source,v.storage)
