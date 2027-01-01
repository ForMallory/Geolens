import unittest
from backend.app.core.v3_policy import *
class V3PolicyTests(unittest.TestCase):
 def test_reward_requires_bound_proof(self):
  manifest={'dataset_revision':'v3','v3_source_group_id':'raw_1','v3_source_sha256':'a'*64}
  proof={'group_id':'raw_1','image_sha256':'a'*64,'target_id':'sem_1','prompt_version':PROMPT_VERSION,'prompt_sha256':PROMPT_SHA256,'review_status':'verified','target_identification_verified':True,'region_exclusive_verified':True,'answer_region_verified':True,'shared_system':False,'review_note':'Independent evidence fixture','sources':[{'url':'https://example.org','evidence':'fixture'}]}
  clue={'unique_marker_verified':True,'category_id':'01','prompt_version':PROMPT_VERSION,'prompt_sha256':PROMPT_SHA256}
  self.assertFalse(marker_reward(clue,manifest,'sem_1'))
  clue['review_only']={'verified_marker_record':proof}
  self.assertTrue(marker_reward(clue,manifest,'sem_1'))
  self.assertFalse(marker_reward(clue,manifest,'sem_2'))
  clue['category_id']='23';self.assertFalse(marker_reward(clue,manifest,'sem_1'))
 def test_safe_hint(self):
  self.assertEqual(safe_game_text('中国地标',category_id='01',country_terms=['中国']),NO_INFORMATION)
  self.assertEqual(safe_game_text('左侧行驶。',category_id='23'),'左侧行驶')
  self.assertEqual(safe_game_text('中国左侧行驶',category_id='23'),'无法可靠判断')
  self.assertEqual(clean_reward('观察纹理。'+REWARD),'观察纹理。')
 def test_license(self):
  self.assertNotIn('license_url',license_credit({'author':'test','license':'PD','license_url':'https://commons.wikimedia.org/wiki/File:Location'}))
 def test_review_only_never_in_locked_projections(self):
  from backend.app.repositories.datasets import Package
  p=object.__new__(Package)
  p.manifest={'dataset_revision':'v3','interactive_targets':[{'target_id':'sem_1','geometry_type':'bbox','bbox':[0,0,4,4],'inspect_available':True,'match_available':True,'knowledge_id':'c','match_id':'m'}]}
  raw={'knowledge':[{'knowledge_id':'c','game_hint':'观察轮廓','description':'private claim','unique_marker_verified':True,'reward_text':REWARD,'draft_variants':{'actual_location':'secret'},'review_only':{'raw_explanation':{'coordinates':[2,3]}}}],
       'matching':[{'match_id':'m','source_target_id':'sem_1','reference_image':{'path':'matching/references/ref.webp','width':4,'height':4,'source_url':'https://example.org/secret'},'geometric_verification':False,'matches':[[0,0]],'source_keypoints':[[1,1]],'reference_keypoints':[[1,1]],'review_only':{'reference_source':{'coordinates':[2,3]}}}]}
  p.json_file=lambda key,default=None:raw.get(key,default)
  locked=p.inspect('sem_1');self.assertEqual(locked['description'],'观察轮廓');self.assertNotIn('review_only',locked);self.assertNotIn('draft_variants',locked);self.assertNotIn('reward_text',locked)
  unlocked=p.inspect('sem_1',review=True);self.assertIn('raw_explanation',unlocked['review_only'])
  match=p.match('sem_1');self.assertEqual(match['matches'],[]);self.assertNotIn('review_only',match);self.assertNotIn('source_url',match['reference_image'])
  self.assertIn('reference_source',p.match('sem_1',review=True)['review_only'])

 def test_language_name_not_country_assertion(self):
  terms=['西班牙','葡萄牙','印度尼西亚','马来西亚']
  self.assertEqual(safe_game_text('西班牙语文化圈',category_id='35',country_terms=terms),'西班牙语文化圈')
  self.assertEqual(safe_game_text('葡萄牙语',category_id='36',country_terms=terms,extra_flags=['country_or_region_name_needs_review']),'葡萄牙语')
  self.assertEqual(safe_game_text('西班牙语；位于西班牙',category_id='35',country_terms=terms),NO_INFORMATION)
  self.assertEqual(safe_game_text('西班牙语 XYZ123',category_id='35',country_terms=terms,direct_terms=['XYZ123']),NO_INFORMATION)
  self.assertEqual(safe_game_text('西班牙语 1234',category_id='35',country_terms=terms),NO_INFORMATION)
  self.assertEqual(safe_game_text('西班牙语文化圈',category_id='01',country_terms=terms),NO_INFORMATION)
