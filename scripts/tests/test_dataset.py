"""Run from repository root: python -m unittest discover -s scripts/tests -v."""
import json
from contextlib import closing
import sqlite3
import tempfile
import unittest
import shutil
import sys
from pathlib import Path
from unittest.mock import patch
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from dataset_lib import DatasetError, validate_source, import_dataset
import dataset_lib

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "datasets" / "demo"

class DatasetTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.base=Path(self.tmp.name)
        self.src=self.base/"source"
        self.src.mkdir()
        self.storage=self.base/"storage"

    def tearDown(self): self.tmp.cleanup()
    def copy(self, num=1, new_id=None):
        original=DEMO/f"question_{num:04d}"
        dest=self.src/(new_id or original.name)
        shutil.copytree(original,dest)
        if new_id:
            self.edit(dest/"manifest.json",lambda x:x.update(question_id=new_id))
        return dest
    def edit(self,p,change):
        v=json.loads(p.read_text());change(v);p.write_text(json.dumps(v),encoding="utf-8")
    def count(self):
        db=self.storage/"geolens.sqlite3"
        with closing(sqlite3.connect(db)) as c, c: return c.execute("SELECT count(*) FROM dataset_questions").fetchone()[0]

    def test_all_six_and_validated_sizes(self):
        rows=validate_source(DEMO)
        self.assertEqual(len(rows),6)
        self.assertEqual(sum(m["is_tutorial"] for _,m,_ in rows),1)
        for root,m,sha in rows: self.assertEqual(len(sha),64)

    def test_dry_run_writes_nothing(self):
        self.assertEqual(len(import_dataset(DEMO,self.storage,dry_run=True)),6)
        self.assertFalse(self.storage.exists())

    def test_real_import_and_new_question(self):
        import_dataset(DEMO,self.storage)
        self.assertEqual(self.count(),6)
        # A new question is a different package with a new ID and genuinely
        # different stored image bytes. It tests import contract, not another
        # publicly distributed question; unchanged visual annotations remain
        # valid because only a remote pixel outside targets is changed.
        p=self.copy(1,"question_new")
        with Image.open(p/"image.webp") as im:
            im=im.convert("RGB")
        im.putpixel((0,0),(7,17,19));im.save(p/"image.webp",quality=86)
        import_dataset(p,self.storage)
        self.assertEqual(self.count(),7)
        self.assertTrue((self.storage/"protected/questions/question_new/manifest.json").exists())

    def test_duplicate_conflict_preserves_existing(self):
        import_dataset(self.copy(1),self.storage)
        with self.assertRaisesRegex(DatasetError,"duplicate"): import_dataset(self.src,self.storage)
        self.assertEqual(self.count(),1)
        self.assertTrue((self.storage/"protected/questions/question_0001/image.webp").exists())

    def test_duplicate_photo_with_new_id(self):
        p=self.copy(1);import_dataset(p,self.storage)
        p2=self.copy(1,"question_same_image")
        with self.assertRaisesRegex(DatasetError,"duplicate imported image"): import_dataset(p2,self.storage)
        self.assertEqual(self.count(),1)

    def test_illegal_bbox(self):
        p=self.copy()
        self.edit(p/"manifest.json",lambda x:x["interactive_targets"][0].update(bbox=[-1,0,50,50]))
        with self.assertRaisesRegex(DatasetError,"bbox"): validate_source(self.src)

    def test_illegal_polygon(self):
        p=self.copy()
        self.edit(p/"manifest.json",lambda x:x["interactive_targets"][0].update(polygon=[[1,1],[2,2],[3,3]]))
        with self.assertRaisesRegex(DatasetError,"degenerate"): validate_source(self.src)

    def test_bad_instance_mask_size(self):
        p=self.copy(0)
        Image.new("L",(3,3),255).save(p/"masks/instance_01.png")
        with self.assertRaisesRegex(DatasetError,"instance PNG encoding/dimensions mismatch"):validate_source(self.src)

    def test_bad_semantic_class_index(self):
        p=self.copy()
        Image.new("L",(1200,800),99).save(p/"annotations/semantic.png")
        with self.assertRaisesRegex(DatasetError,"unknown class"):validate_source(self.src)

    def test_bad_match_indices(self):
        p=self.copy(0)
        self.edit(p/"matching/matches.json",lambda x:x[0].update(matches=[[999,0]]))
        with self.assertRaisesRegex(DatasetError,"match index"):validate_source(self.src)

    def test_no_lines_without_verification(self):
        p=self.copy(0)
        self.edit(p/"matching/matches.json",lambda x:x[0].update(geometric_verification=False))
        with self.assertRaisesRegex(DatasetError,"lines require"):validate_source(self.src)

    def test_bad_dem_encoding(self):
        p=self.copy();(p/"terrain/local/elevation.u16").write_bytes(b'\x00'*32)
        with self.assertRaisesRegex(DatasetError,"binary length mismatch"):validate_source(self.src)
    def test_bad_dem_format(self):
        p=self.copy()
        self.edit(p/"terrain/scales.json",lambda x:x["scales"][0].update(heightmap_format="uint8"))
        with self.assertRaisesRegex(DatasetError,"little-endian"):validate_source(self.src)

    def test_path_traversal(self):
        p=self.copy();self.edit(p/"manifest.json",lambda x:x["image"].update(path="../image.webp"))
        with self.assertRaisesRegex(DatasetError,"path traversal"):validate_source(self.src)

    def test_no_exif(self):
        p=self.copy()
        with Image.open(p/"image.webp") as im: im=im.convert('RGB')
        exif=im.getexif();exif[0x010E]="metadata"; im.save(p/"image.webp",exif=exif)
        with self.assertRaisesRegex(DatasetError,"EXIF"):validate_source(self.src)

    def test_failed_batch_preserves_library(self):
        import_dataset(self.copy(1),self.storage)
        # separate batch containing a valid new question and invalid question
        shutil.rmtree(self.src)
        self.src.mkdir();self.copy(2);p=self.copy(3)
        self.edit(p/"manifest.json",lambda x:x["interactive_targets"][0].update(bbox=[0,0,0,0]))
        with self.assertRaises(DatasetError):import_dataset(self.src,self.storage)
        self.assertEqual(self.count(),1)
        self.assertFalse((self.storage/"protected/questions/question_0002").exists())

    def test_post_copy_error_rolls_back_files_and_db(self):
        import_dataset(self.copy(1),self.storage)
        shutil.rmtree(self.src);self.src.mkdir();self.copy(2);self.copy(3)
        orig=dataset_lib.os.replace
        seen=0
        def fail_second(src,dst):
            nonlocal seen
            seen+=1
            if seen==2: raise OSError("simulated disk fault")
            return orig(src,dst)
        with patch.object(dataset_lib.os,"replace",side_effect=fail_second):
            with self.assertRaisesRegex(OSError,"disk fault"):import_dataset(self.src,self.storage)
        self.assertEqual(self.count(),1)
        self.assertEqual(sorted(p.name for p in (self.storage/"protected/questions").iterdir()),["question_0001"])
        with closing(sqlite3.connect(self.storage/"geolens.sqlite3")) as c, c:
            self.assertEqual(c.execute("SELECT count(*) FROM dataset_image_hashes").fetchone()[0],1)

if __name__=="__main__": unittest.main()
