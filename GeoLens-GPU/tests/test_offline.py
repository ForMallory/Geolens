import sys,unittest,tempfile,json,struct
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from depth_geometry import geometry,glb
from explanation_logic import parse_response,technical,item
class TestOffline(unittest.TestCase):
 def test_glb(self):
  rgb=np.zeros((40,80,3),np.uint8);height=np.tile(np.linspace(0,1,80),(40,1)).astype(np.float32);sky=np.zeros((40,80),bool);sky[:3]=True
  verts,colors,faces,meta=geometry(rgb,height,sky)
  self.assertEqual(len(verts),37*80);self.assertTrue(np.isfinite(verts).all());self.assertLess(faces.max(),len(verts))
  with tempfile.TemporaryDirectory() as d:
   f=Path(d)/'test.glb';glb(f,verts,colors,faces);b=f.read_bytes();self.assertEqual(struct.unpack_from('<4sII',b),(b'glTF',2,len(b)))
   n,k=struct.unpack_from('<I4s',b,12);doc=json.loads(b[20:20+n]);self.assertEqual(k,b'JSON');self.assertEqual(doc['accessors'][0]['count'],len(verts));self.assertEqual(doc['meshes'][0]['primitives'][0]['mode'],4)
 def test_parser_rejects_unexpected_and_invalid(self):
  v={'id':'mask_003','hint_visual':'外观','hint_context':'背景','reason_visual':'形状','reason_context':'环境','uncertainty':'不确定'}
  raw=json.dumps({'items':[v,{**v,'id':'wrong'},{**v,'id':'mask_004','reason_visual':42}]},ensure_ascii=False)
  self.assertEqual(set(parse_response(raw,{'mask_003','mask_004'})),{'mask_003'})
  self.assertEqual(parse_response('not json',{'mask_003'}),{})
 def test_template_actual_values(self):
  a={'id':'mask_001','label':'tree','type':'instance_proposal','label_source':'candidate','area_pixels':100,'area_fraction':.01,'predicted_iou':.8,'similarity_score':.45,'recognition_score':.7,'local_match_count':4,'inlier_count':2,'geometric_verification':False}
  ss=' '.join(technical(a));self.assertIn('0.800',ss);self.assertIn('0.450',ss);self.assertIn('非同地点概率',ss);self.assertFalse(item(a)['publish_before_answer'])
if __name__=='__main__':unittest.main()
