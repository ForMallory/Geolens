import unittest,sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from prompt_v3 import RULES,FINGERPRINT,REWARD,validate_output,verified_reward
from explanation_logic import item
class TestPromptV3(unittest.TestCase):
 def test_40(self):self.assertEqual(len(RULES),40)
 def test_marker_blocked(self):
  row={'group_id':'q','sha256':'hash'}
  e={'group_id':'q','image_sha256':'hash','target_id':'mask_001','prompt_version':'3.0','prompt_sha256':FINGERPRINT,'review_status':'verified','target_identification_verified':True,'region_exclusive_verified':True,'answer_region_verified':True,'shared_system':False,'sources':[{'url':'https://example.invalid','evidence':'synthetic test only'}],'review_note':'synthetic test'}
  self.assertFalse(verified_reward(row,'mask_001',[]))
  self.assertFalse(verified_reward(row,'mask_002',[e]))
  self.assertFalse(verified_reward(row,'mask_001',[{**e,'shared_system':True}]))
  self.assertFalse(verified_reward(row,'mask_001',[{**e,'image_sha256':'other'}]))
  self.assertFalse(verified_reward(row,'mask_001',[{**e,'sources':[]}]))
  self.assertTrue(verified_reward(row,'mask_001',[e]))
 def test_output(self):
  a={'id':'a','category_id':'22','label':'车牌','hint':'长条版式在多个地区使用。'+REWARD,'match_explanation':'','uncertainty':'','unique_candidate':True,'unique_reason':'未经核验候选'}
  z=validate_output(json.dumps({'items':[a]}),{'a'})
  self.assertNotIn(REWARD,z['a']['hint'])
  self.assertEqual(z['a']['category_id'],'22')
  self.assertFalse(validate_output(json.dumps({'items':[a,a]}),{'a'}))
  self.assertFalse(validate_output(json.dumps({'items':[{**a,'category_id':'23'}]}),{'a'}))
 def test_no_match_and_no_reward(self):
  a={'id':'mask_001','label':'car','type':'instance_proposal','area_pixels':100,'area_fraction':.01,'label_source':'candidate'}
  draft={'category_id':'22','label':'车牌','hint':'版式可能通用。','match_explanation':'假的匹配也不能写入。','uncertainty':'','unique_candidate':True,'unique_reason':'候选'}
  z=item(a,draft,{'group_id':'q','sha256':'hash'},[])
  self.assertNotIn(REWARD,z['game_hint']);self.assertFalse(z['unique_marker_verified']);self.assertEqual(z['match_explanation'],'')
if __name__=='__main__':unittest.main()
