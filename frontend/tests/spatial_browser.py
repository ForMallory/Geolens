"""Actual Chromium map/camera/UI QA for the redesign.
Run against a local, imported demo server with GEOLENS_LOCAL_MAP_PREVIEW=1
for the alternative preview, or use default bundled public-domain admin1; no mocks.
"""
import os, sys, time, json
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from browser_env import browser_options
BASE=sys.argv[1] if len(sys.argv)>1 else "http://127.0.0.1:8000"
SCREEN=Path(__file__).resolve().parents[2]/".work"/"spatial-screens"
SCREEN.mkdir(parents=True,exist_ok=True)

def run():
    with sync_playwright() as pw:
        browser=pw.chromium.launch(**browser_options())
        errors=[];console=[];local_failed=[];requests=[]
        def monitor(p):
            p.on("pageerror",lambda e:errors.append(str(e)))
            p.on("console",lambda msg:console.append(msg.text) if msg.type=="error" else None)
            p.on("response",lambda r:local_failed.append((r.status,r.url)) if r.status>=400 and r.url.startswith(BASE) else None)
            p.on("request",lambda req:requests.append((req.method,req.url)))
        def camera(p):
            return p.locator(".earth").evaluate("(e)=>['latitude','longitude','zoom','bearing','pitch'].map(k=>Number(e.dataset[k]))")
        def settled(p):
            old=camera(p);stable=0
            for _ in range(25):
                p.wait_for_timeout(500);new=camera(p)
                if max(abs(a-b) for a,b in zip(new,old))<1e-10:stable+=1
                else:stable=0
                if stable>=3:return new
                old=new
            raise AssertionError("Map camera did not settle")
        def shot(p,name):
            p.screenshot(path=SCREEN/(name+".jpg"),quality=86, animations="disabled")
        p=browser.new_page(viewport={"width":1440,"height":900},reduced_motion="reduce");monitor(p);p.set_default_timeout(25000)
        p.goto(BASE+"/#/")
        p.locator(".earth[data-latitude]").wait_for()
        if os.getenv("GEOLENS_TEST_REQUIRE_ONLINE")=="1":expect(p.locator(".earth")).to_have_attribute("data-satellite-online","true",timeout=30000)
        expect(p.get_by_role("button",name="行政区划叠加")).to_be_enabled()
        p.wait_for_timeout(3000)
        shot(p,"home-default")
        c0=settled(p)
        p.locator(".maplibregl-canvas").evaluate("el=>window.oldCanvas=el")
        # Mouse wheel over mode selector cannot zoom the underlying map.
        p.locator(".home .curved-dial").hover();p.mouse.wheel(0,110);p.wait_for_timeout(300)
        assert camera(p)==c0,(camera(p),c0)
        assert p.locator(".dial-option.focused .dial-label").inner_text()=="新手教程"
        # Free globe background drag (not dial) changes view.
        p.mouse.move(730,420);p.mouse.down();p.mouse.move(830,460,steps=8);p.mouse.up()
        p.wait_for_timeout(1000);assert camera(p)!=c0
        p.mouse.move(710,430)
        for _ in range(7):
            if camera(p)[2]>=4.5:break
            p.mouse.wheel(0,-850);p.wait_for_timeout(1000)
        p.wait_for_timeout(900)
        initial=settled(p)
        assert initial[2]>=4.0,initial
        assert initial[2]>c0[2],(initial,c0)
        toggle=p.get_by_role("button",name="行政区划叠加")
        toggle.click();expect(toggle).to_have_attribute("aria-pressed","true")
        expect(p.locator(".earth")).to_have_attribute("data-overlay-ready","true",timeout=90000)
        p.wait_for_timeout(1800)
        assert camera(p)==initial,(camera(p),initial)
        assert p.locator(".maplibregl-canvas").evaluate("el=>window.oldCanvas===el")
        shot(p,"overlay-open-data")
        toggle.click();expect(toggle).to_have_attribute("aria-pressed","false");assert camera(p)==initial
        # Verify full photo and visible dial at each device size, not just pin.
        p.get_by_role("button",name="开始游戏",exact=True).click()
        photo=p.locator(".original-photo .photo-plane img").first
        photo.wait_for();photo.evaluate("el=>el.decode()")
        for w,h in [(1920,1080),(1440,900),(1366,768),(768,1024),(375,812)]:
            p.set_viewport_size({"width":w,"height":h})
            p.wait_for_function("""() => {
              const img=document.querySelector('.original-photo .photo-plane img');if(!img)return false;
              const r=img.getBoundingClientRect();return Math.abs(r.x+r.width/2-innerWidth/2)<1.5&&Math.abs(r.y+r.height/2-innerHeight/2)<1.5
            }""",timeout=30000)
            assert p.evaluate("document.documentElement.scrollWidth<=innerWidth"),(w,h)
            rb=photo.bounding_box();assert rb and rb["x"]>=0 and rb["y"]>=0 and rb["x"]+rb["width"]<=w+1 and rb["y"]+rb["height"]<=h+1,(w,h,rb)
            db=p.locator(".tool-wheel .dial-option.focused").bounding_box();assert db and (db["x"]>=rb["x"]+rb["width"]-1 or db["y"]>=rb["y"]+rb["height"]-1),(w,h,rb,db)
            assert abs(rb["x"]+rb["width"]/2-w/2)<1.5 and abs(rb["y"]+rb["height"]/2-h/2)<1.5,(w,h,rb)
            shot(p,f"workspace-{w}x{h}")
        p.set_viewport_size({"width":1440,"height":900})
        p.locator(".tool-wheel .curved-dial").hover();p.mouse.wheel(0,-120)
        expect(p.locator(".location-prompt")).to_be_visible()
        expect(p.locator(".focus-backdrop")).to_have_css("opacity","0")
        expect(p.locator(".confirm-dialog[open]")).to_have_count(0)
        shot(p,"pin-confirm")
        p.get_by_role("button",name="确认当前位置",exact=True).click()
        text=p.locator(".confirm-dialog[open] p").first.inner_text()
        c=camera(p)
        assert f"{c[0]:.4f}°" in text and f"{c[1]:.4f}°" in text,(text,c)
        p.get_by_role("button",name="取消",exact=True).click()
        assert not any(method=="POST" and url.endswith("/submit") for method,url in requests)
        # Browser touch emulation, not the user's physical iPad/phone.
        t=browser.new_page(viewport={"width":393,"height":852},has_touch=True,is_mobile=True,reduced_motion="reduce");monitor(t);t.set_default_timeout(25000)
        t.goto(BASE+"/#/")
        t.locator(".earth[data-latitude]").wait_for()
        t.wait_for_timeout(300);shot(t,"mobile-home")
        session=t.context.new_cdp_session(t)
        b=t.locator(".home .curved-dial").bounding_box();x=int(b["x"]+b["width"]/2);y=int(b["y"]+b["height"]/2+50)
        session.send("Input.dispatchTouchEvent",{"type":"touchStart","touchPoints":[{"x":x,"y":y}]})
        session.send("Input.dispatchTouchEvent",{"type":"touchMove","touchPoints":[{"x":x,"y":y-75}]})
        session.send("Input.dispatchTouchEvent",{"type":"touchEnd","touchPoints":[]})
        t.wait_for_timeout(1200)
        expect(t.locator(".home .dial-option.focused .dial-label")).to_have_text("新手教程")
        t.get_by_role("button",name="开始游戏",exact=True).tap()
        t.locator(".original-photo .photo-plane img").first.wait_for()
        shot(t,"mobile-touch-photo")
        # Swipe toward the preceding (location) card; no tap or POST needed.
        b=t.locator(".tool-wheel .dial-option.focused").bounding_box();x=int(b["x"]+b["width"]/2);y=int(b["y"]+b["height"]/2)
        session.send("Input.dispatchTouchEvent",{"type":"touchStart","touchPoints":[{"x":x,"y":y}]})
        session.send("Input.dispatchTouchEvent",{"type":"touchMove","touchPoints":[{"x":x,"y":y+70}]})
        session.send("Input.dispatchTouchEvent",{"type":"touchEnd","touchPoints":[]})
        expect(t.locator(".pin-tip")).to_be_attached()
        expect(t.locator(".location-prompt")).to_be_visible()
        expect(t.locator(".confirm-dialog[open]")).to_have_count(0)
        t.get_by_role("button",name="收起工具栏",exact=True).tap()
        expect(t.locator(".tool-wheel .curved-dial")).to_have_count(0)
        t.get_by_role("button",name="展开工具栏",exact=True).tap()
        expect(t.get_by_role("button",name="确认定位",exact=True)).to_be_visible()
        shot(t,"mobile-touch-pin")
        # Actual touch confirmation, then cancel; pin must not auto-submit.
        t.get_by_role("button",name="确认当前位置",exact=True).tap();expect(t.locator(".confirm-dialog[open]")).to_be_visible()
        t.get_by_role("button",name="取消",exact=True).tap()
        assert not any(method=="POST" and url.endswith("/submit") for method,url in requests)
        assert not errors,errors
        assert not local_failed,local_failed
        assert not any("/roads.geojson" in url for method,url in requests)
        print(json.dumps({"camera_position_and_zoom_invariant":True,"shared_map_canvas":True,"dial_scroll_does_not_zoom_map":True,"responsive_5_sizes":True,"touch_swipe_and_toolbar":True,"pin_confirmation_coordinates":True,"no_road_requests":True,"page_errors":errors,"local_http_failures":local_failed,"console_errors":console},ensure_ascii=False,indent=2))
        browser.close()
if __name__=="__main__":run()
