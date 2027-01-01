"""Actual browser test against running GeoLens backend and Vite/production server.
Run: python frontend/tests/browser_e2e.py [http://127.0.0.1:5173]
Uses Chromium via Playwright and real HTTP endpoints. No request interception."""
import sys,time,os,json,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
BASE=sys.argv[1] if len(sys.argv)>1 else "http://127.0.0.1:5173"
ROOT=Path(__file__).resolve().parents[2]
SCREEN=ROOT/"docs/screenshots"; SCREEN.mkdir(parents=True,exist_ok=True)
def photo_ready(p):
    p.locator('.photo-plane img').first.wait_for(timeout=20000)
    p.locator('.photo-plane img').first.evaluate("(e)=>e.decode()")
def map_ready(p):
    p.locator('.maplibregl-canvas').wait_for(timeout=20000)
    p.get_by_role("button",name="标记地图中心").wait_for(timeout=20000)
    p.wait_for_function("!document.querySelector('.map-panel .asset-state')"); assert p.get_by_role('button',name='标记地图中心').is_enabled(),p.locator('.map-panel').inner_text()
def ep(p):return int(p.locator('.ep-stat strong').inner_text().split("/")[0].strip())
def screenshot(p,name):p.screenshot(path=str(SCREEN/(name+'.jpg')),type='jpeg',quality=85,full_page=False)
def click_button(p,txt):p.get_by_role('button',name=txt,exact=False).first.click()
def dialog_confirm(p,txt):
    d=p.locator('dialog[open]');d.wait_for(timeout=10000)
    d.get_by_role('button',name=txt,exact=False).click()
    d.wait_for(state='hidden',timeout=20000)
def pick_target(p,index=1):p.get_by_label('键盘选择可鉴定目标').select_option(index=index)
def wait_text(p,txt):p.get_by_text(txt,exact=False).last.wait_for(timeout=20000)
def no_overflow(p):
    size=p.evaluate("({w:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth})")
    assert size['scroll'] <= size['w']+2,size
def pick_and_submit(p):
    map_ready(p);click_button(p,'标记地图中心');click_button(p,'确认定位');dialog_confirm(p,'确认定位');p.locator('.score-panel').wait_for(timeout=20000)
def run():
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM') or None,headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
        context=b.new_context(viewport={'width':1440,'height':960},device_scale_factor=1)
        p=context.new_page();p.set_default_timeout(15000)
        errors=[];console_errors=[];requests=[];bad=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.on('console',lambda m:console_errors.append(m.text) if m.type=='error' else None)
        p.on('request',lambda r:requests.append(r.url))
        p.on('response',lambda r:bad.append((r.status,r.url)) if r.status>=400 else None)
        sizes=[(1920,1080),(1440,900),(1366,768),(768,1024),(375,812)]
        p.goto(BASE+'/#/')
        p.locator('.planet canvas.ready').wait_for()
        p.locator('.field-guide img').evaluate('(img)=>img.decode()')
        for w,h in sizes:
            p.set_viewport_size({'width':w,'height':h})
            no_overflow(p)
        assert not any('/sessions' in url for url in requests)
        screenshot(p,'00-mobile-lobby')
        p.set_viewport_size({'width':1440,'height':900})
        screenshot(p,'00-lobby')
        p.get_by_role('link',name='免费练习').click()
        photo_ready(p);map_ready(p);no_overflow(p)
        requests.clear()  # Lobby globe uses the public relief separately.
        click_button(p,'地图全屏')
        p.locator('.map-panel.expanded').wait_for()
        p.keyboard.press('Escape')
        p.locator('.map-panel.expanded').wait_for(state='hidden')
        assert p.get_by_text('新手指导',exact=True).count()>0
        assert p.locator('.photo-overlay .target-shape').count()==0
        q=json.load(urllib.request.urlopen(BASE+'/api/v1/tutorial'))['question']
        target=q['interactive_targets'][0];bb=target['bbox'];x=(bb[0]+bb[2])/2;y=(bb[1]+bb[3])/2
        box=p.locator('.photo-plane img').first.bounding_box()
        p.mouse.move(box['x']+box['width']*x/q['image']['width'],box['y']+box['height']*y/q['image']['height'])
        p.locator('.hover-tip').wait_for(timeout=8000);assert p.locator('.photo-overlay .target-shape').count()>0
        p.get_by_label('放大图像').click();assert p.locator('.zoom-readout').inner_text()=='125%'
        p.get_by_label('重置图像').click();screenshot(p,'01-tutorial')
        pick_target(p);dialog_confirm(p,'免费查看');p.locator('.clue-card').wait_for();assert p.locator('.ep-stat strong').inner_text().strip()=='∞'
        p.get_by_role('button',name='特征比较',exact=False).first.click();dialog_confirm(p,'免费查看')
        p.locator('.match-pane').wait_for();p.locator('.compare-grid .photo-plane img').last.wait_for(timeout=20000);p.wait_for_timeout(300)
        assert p.locator('.compare-grid .photo-view').count()==2
        p.get_by_label('放大图像').first.click();assert p.locator('.zoom-readout').first.inner_text()=='125%' and p.locator('.zoom-readout').last.inner_text()=='100%'
        p.get_by_label('重置图像').first.click();screenshot(p,'02-comparison')
        p.get_by_label('对应连线').uncheck();assert p.locator('.matching-lines').count()==0
        p.get_by_role('button',name='立体地形',exact=False).first.click();dialog_confirm(p,'免费查看')
        p.locator('.three-canvas').wait_for(timeout=20000);p.get_by_label('增强起伏').check();p.wait_for_timeout(1200);screenshot(p,'03-terrain-3d')
        cv=p.locator('.three-canvas');cv.focus();p.keyboard.press('ArrowRight');p.keyboard.press('Shift+ArrowUp');p.keyboard.press('=')
        p.get_by_role('button',name='二维',exact=True).click();p.locator('.raster-canvas').wait_for();p.get_by_role('button',name='区域 50 km').click();p.wait_for_timeout(700)
        assert p.locator('.raster-canvas').count()==1
        p.get_by_role('button',name='宏观 200 km').click();p.wait_for_timeout(700)
        p.get_by_role('button',name='三维',exact=True).click();p.locator('.three-canvas').wait_for(timeout=20000)
        assert not any('/maps/assets/terrain.png' in r for r in requests),requests
        p.get_by_role('button',name='地形',exact=True).click();p.wait_for_timeout(1300);assert any('/maps/assets/terrain.png'in r for r in requests);screenshot(p,'10-world-elevation')
        assert not any('/maps/assets/roads.geojson' in r for r in requests)
        p.get_by_role('button',name='道路',exact=True).click();p.wait_for_timeout(1000);assert any('/maps/assets/roads.geojson' in r for r in requests)
        p.get_by_role('button',name='边界',exact=True).click();pick_and_submit(p)
        p.get_by_text('算法图层',exact=True).wait_for()
        p.get_by_text('实例分割',exact=False).first.click()
        p.get_by_text('语义分割',exact=False).first.click()
        p.wait_for_timeout(900);screenshot(p,'04-tutorial-review')
        p.get_by_role('button',name='开始正式游戏').click();photo_ready(p);map_ready(p);assert ep(p)==100
        for w,h in sizes:
            p.set_viewport_size({'width':w,'height':h})
            p.wait_for_timeout(250)
            no_overflow(p)
            canvas=p.locator('.maplibregl-canvas')
            assert canvas.bounding_box()['width']>240
            canvas.click(position={'x':115,'y':118})
            p.locator('.map-marker-status output').wait_for()
            click_button(p,'确认定位')
            box=p.locator('dialog[open]').bounding_box()
            assert box['x']>=0 and box['y']>=0 and box['x']+box['width']<=w and box['y']+box['height']<=h
            p.keyboard.press('Escape')
            p.locator('dialog[open]').wait_for(state='hidden')
        p.set_viewport_size({'width':1440,'height':900})
        p.evaluate('window.scrollTo(0,0)')
        screenshot(p,'05-game')
        pick_target(p);dialog_confirm(p,'确认 · 10 EP');assert ep(p)==90
        # Free chronological clue reopen.
        p.locator('.evidence-chip').first.click();assert ep(p)==90
        click_button(p,'特征比较');dialog_confirm(p,'确认 · 25 EP');assert ep(p)==65
        click_button(p,'立体地形');dialog_confirm(p,'确认 · 40 EP');assert ep(p)==25
        p.locator('.three-canvas').wait_for(timeout=20000)
        p.reload();photo_ready(p);map_ready(p);assert ep(p)==25
        assert p.locator('.evidence-chip').count()==1
        p.locator('.clue-actions .btn').first.click();p.locator('.match-pane').wait_for();assert ep(p)==25
        click_button(p,'返回原图')
        pick_and_submit(p)
        assert p.locator('.score-panel').count()==1
        screenshot(p,'06-game-review')
        for i in range(4):
            click_button(p,'下一题');photo_ready(p);map_ready(p);assert ep(p)==100
            if i==2:
                click_button(p,'立体地形');dialog_confirm(p,'确认 · 40 EP');p.locator('.three-canvas').wait_for(timeout=20000);p.get_by_label('增强起伏').check();p.wait_for_timeout(900);screenshot(p,'11-mountain-terrain');click_button(p,'返回原图')
            pick_and_submit(p)
        click_button(p,'查看整局结果');p.locator('.summary-main').wait_for()
        p.wait_for_selector('.summary-card table tbody tr');assert p.locator('.summary-card table tbody tr').count()==5
        for w,h in sizes:
            p.set_viewport_size({'width':w,'height':h})
            no_overflow(p)
        p.set_viewport_size({'width':1440,'height':900})
        screenshot(p,'07-summary')
        click_button(p,'重新开始');photo_ready(p);map_ready(p);assert ep(p)==100
        click_button(p,'帮助');photo_ready(p);click_button(p,'跳过指导');photo_ready(p);assert ep(p)==100
        # Responsive screenshots and no horizontal body overflow.
        for w,h,name in [(768,1024,'08-tablet'),(375,812,'09-mobile')]:
            p.set_viewport_size({'width':w,'height':h});p.wait_for_timeout(700);no_overflow(p);screenshot(p,name)
            nav=p.get_by_role('navigation',name='工作区快捷导航')
            nav.get_by_role('button',name='线索').click()
            assert p.locator('.evidence-heading').get_attribute('aria-expanded')=='true'
            nav.get_by_role('button',name='地图',exact=True).click()
            p.wait_for_function("document.activeElement.matches('.map-root')")
            click_button(p,'地图全屏')
            nav.wait_for(state='hidden')
            p.keyboard.press('Escape')
            nav.get_by_role('button',name='照片',exact=True).click()
            p.wait_for_function("document.activeElement.matches('.photo-viewport')")
            no_overflow(p)
        print(json.dumps({'checks':'tutorial, hover, image zoom, inspect, match and toggle, real 3D controls, 3 scales, 3 lazy map modes, 5 rounds, EP refresh/duplicate protection, review layers, summary, reenter guide, restart, 768/375 no overflow','page_errors':errors,'console_errors':console_errors[:15],'http_errors':bad[:15],'screenshots':sorted(x.name for x in SCREEN.glob('*.jpg'))},ensure_ascii=False))
        assert not errors,errors
        assert not console_errors,console_errors
        context.close();b.close()
if __name__=='__main__':run()
