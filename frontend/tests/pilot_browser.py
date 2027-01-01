"""Actual Chromium end-to-end test for bundled real preview, no mocked API."""
import json,os,sys,uuid
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
BASE=sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:8123'
out=Path(__file__).resolve().parents[2]/'.work'/'pilot-screens';out.mkdir(parents=True,exist_ok=True)
def contains(t,x,y):
 a,b,c,d=map(int,t['bbox'])
 if not (a<=x<c and b<=y<d):return False
 k=(y-b)*(c-a)+x-a;rs=t.get('mask_runs') or []
 return any(i<=k<i+n for i,n in zip(rs[::2],rs[1::2]))
def choose(q):
 ts=q['interactive_targets'];ordered=sorted(ts,key=lambda t:(t.get('area_pixels') or 0,-t.get('priority',0)))
 for t in ordered:
  if not t['match_available'] or t['area_pixels']<100:continue
  a,b,c,d=map(int,t['bbox']);w=c-a;rs=t['mask_runs']
  for i,n in zip(rs[::2],rs[1::2]):
   j=i+n//2;x=a+j%w;y=b+j//w
   if next((u['target_id'] for u in ordered if contains(u,x,y)),None)==t['target_id']:return x+.2,y+.2
 raise AssertionError('no selectable candidate')
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM') or None,args=['--no-sandbox','--disable-dev-shm-usage','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
 page=b.new_page(viewport={'width':1366,'height':900},reduced_motion='reduce');page.set_default_timeout(30000)
 errors=[];failed=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('response',lambda x:failed.append((x.status,x.url)) if x.status>=400 and x.url.startswith(BASE) else None)
 page.goto(BASE+'/#/')
 with page.expect_response(lambda r:'/question' in r.url and '/sessions/' in r.url and r.status==200,timeout=45000) as qres:
  page.get_by_role('button',name='开始游戏',exact=True).click()
 q=qres.value.json();assert q['data_mode']=='model_inference' and q['question_id'].startswith('pilot_') and len(q['interactive_targets'])>8
 img=page.locator('.original-photo .photo-plane img').first;img.wait_for();img.evaluate('el=>el.decode()')
 page.screenshot(path=out/'01-real-photo.png')
 x,y=choose(q);r=img.bounding_box();page.mouse.click(r['x']+x/q['image']['width']*r['width'],r['y']+y/q['image']['height']*r['height'])
 page.get_by_role('button',name='点击推理',exact=True).click();page.get_by_role('button',name='确认',exact=True).click()
 expect(page.locator('.clue-card')).to_be_visible();expect(page.get_by_text('计算机视觉参数')).to_be_visible();page.screenshot(path=out/'02-real-clue.png')
 page.get_by_role('button',name='返回原图').click()
 page.get_by_role('button',name='特征比较',exact=True).click();page.get_by_role('button',name='确认',exact=True).click()
 expect(page.get_by_text('真实视觉匹配')).to_be_visible();expect(page.get_by_text('几何验证未通过',exact=False)).to_be_visible();assert page.locator('.matching-lines').count()==0;page.screenshot(path=out/'03-real-match.png')
 page.get_by_role('button',name='返回原图').click()
 page.get_by_role('button',name='立体地形',exact=True).click();page.get_by_role('button',name='确认',exact=True).click()
 expect(page.get_by_role('button',name='放大照片网格')).to_be_visible(timeout=30000);page.get_by_role('button',name='放大照片网格').click();page.get_by_role('button',name='重置照片网格').click();page.screenshot(path=out/'04-photo-mesh.png')
 page.get_by_role('button',name='15 × 15 km 地形').click()
 expect(page.get_by_role('button',name='放大三维地形')).to_be_visible(timeout=30000);page.get_by_role('button',name='放大三维地形').click();page.screenshot(path=out/'05-terrain.png')
 page.get_by_role('button',name='返回原图').click()
 page.get_by_role('button',name='确认定位',exact=True).click()
 expect(page.get_by_text('确认当前位置',exact=False)).to_be_visible()
 page.get_by_role('button',name='确认当前位置',exact=False).click();page.get_by_role('button',name='确认定位',exact=True).last.click()
 expect(page.get_by_text('技术复盘 · 实际输出')).to_be_visible(timeout=30000)
 page.screenshot(path=out/'06-review.png')
 page.set_viewport_size({'width':390,'height':844});page.wait_for_timeout(500);assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1');page.screenshot(path=out/'07-mobile.png')
 assert not errors,errors
 assert not failed,failed
 print(json.dumps({'question':q['question_id'],'targets':len(q['interactive_targets']),'page_errors':errors,'local_http_errors':failed,'screenshots':7},ensure_ascii=False))
 b.close()
