"""Real browser acceptance for the reworked shared-map flow (no mocked APIs)."""
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from browser_env import browser_options

BASE = sys.argv[1] if len(sys.argv)>1 else "http://127.0.0.1:5173"
SCREEN = Path(__file__).resolve().parents[2]/".work"/"screens"
SCREEN.mkdir(parents=True,exist_ok=True)

def run():
    with sync_playwright() as pw:
        browser=pw.chromium.launch(**browser_options())
        p=browser.new_page(viewport={"width":1440,"height":900},reduced_motion=os.getenv("GEOLENS_TEST_REDUCED_MOTION","no-preference"))
        p.set_default_timeout(35000)
        errors=[];paid=[];http=[];console_errors=[];failed_requests=[];all_urls=[]
        p.on("pageerror", lambda e:errors.append(str(e)))
        p.on("console", lambda m:console_errors.append({"text":m.text,"location":m.location}) if m.type=="error" else None)
        p.on("requestfailed", lambda r:failed_requests.append({"url":r.url,"failure":r.failure}))
        p.on("request",lambda req:paid.append(req.url) if req.method=="POST" and req.url.split("/")[-1] in ("inspect","match","terrain","submit") else None)
        p.on("request",lambda req:all_urls.append(req.url))
        p.on("response",lambda res:http.append((res.status,res.url)) if res.status>=400 and "/api/v1/" in res.url else None)
        def button(name): return p.get_by_role("button",name=name,exact=True).first
        def click(name): button(name).click()
        def photo():
            img=p.locator(".original-photo .photo-plane img").first
            img.wait_for(state="visible");img.evaluate("img=>img.decode()")
        def shot(name): p.screenshot(path=SCREEN/(name+".jpg"),quality=85)
        def ep(n): expect(p.locator(".ep-status")).to_have_text(f"{n} EP")
        def state(tutorial=False):
            js="""async (tutorial)=>{
              const stored=JSON.parse(localStorage.getItem('geolens-session-v1')||'null');
              if(tutorial){let r=await fetch('/api/v1/tutorial');return (await r.json()).question}
              const path='/api/v1/sessions/'+stored.id;const headers={Authorization:'Bearer '+stored.token};
              const [s,q,u]=await Promise.all([fetch(path,{headers}),fetch(path+'/question',{headers}),fetch(path+'/unlocked',{headers})]);
              return {session:await s.json(),question:await q.json(),unlocked:await u.json()}
            }"""
            return p.evaluate(js,tutorial)
        def select_target(tutorial=False,hover_check=False):
            photo()
            q=state(True) if tutorial else state()["question"]
            t=next(x for x in q["interactive_targets"] if x["inspect_available"] and x["match_available"])
            bb=t["bbox"];x=(bb[0]+bb[2])/2;y=(bb[1]+bb[3])/2
            if t.get("polygon"):
                x=sum(v[0] for v in t["polygon"])/len(t["polygon"])
                y=sum(v[1] for v in t["polygon"])/len(t["polygon"])
            box=p.locator(".original-photo .photo-plane img").first.bounding_box()
            X=box["x"]+x/q["image"]["width"]*box["width"];Y=box["y"]+y/q["image"]["height"]*box["height"]
            if hover_check:
                p.mouse.move(X,Y);expect(p.locator(".original-photo .target-shape")).to_have_count(0)
                expect(p.locator(".hover-tip")).to_have_count(0)
            p.mouse.click(X,Y);expect(p.locator(".original-photo .target-shape")).to_have_count(1)
        def dlg_ok():
            p.locator("dialog[open] .primary").click()
        def guide_next():
            next=p.locator(".guide-next");expect(next).to_be_enabled();next.click()
        def pin_point():
            p.locator(".pin-tip").wait_for(state="attached")
            r=p.locator(".pin-tip").evaluate("e=>({x:e.getBoundingClientRect().x,y:e.getBoundingClientRect().y,w:innerWidth,h:innerHeight})")
            assert abs(r["x"]-r["w"]/2)<1 and abs(r["y"]-r["h"]/2)<1,r
            return r
        def submit():
            click('确认当前位置')
            # Exact payload check when submitting a real game (tutorial is local).
            if "/tutorial" not in p.url:
                camera=p.locator(".earth").evaluate("e=>({latitude:Number(e.dataset.latitude),longitude:Number(e.dataset.longitude)})")
                with p.expect_request(lambda q:q.method=="POST" and q.url.endswith("/submit")) as recorded:
                    dlg_ok()
                sent=recorded.value.post_data_json
                assert abs(sent["latitude"]-camera["latitude"])<1e-8 and abs(sent["longitude"]-camera["longitude"])<1e-8,(sent,camera)
            else:dlg_ok()
            p.locator(".score-panel").wait_for()
        p.goto(BASE+"/#/")
        canvas=p.locator(".maplibregl-canvas");canvas.wait_for()
        canvas.evaluate("el=>window.firstCanvas=el")
        # Wheel and keyboard only choose focus; Enter opens.
        home=p.locator(".home .curved-dial")
        home.hover();p.mouse.wheel(0,120);expect(home.locator('.dial-option.focused .dial-label')).to_have_text("新手教程")
        expect(p.locator(".home")).to_be_visible()
        home.locator('.dial-option.focused').focus();p.keyboard.press("ArrowUp")
        expect(home.locator('.dial-option.focused .dial-label')).to_have_text("开始游戏")
        shot("home")
        p.keyboard.press("Enter");photo();ep(100)
        assert canvas.evaluate("el=>el===window.firstCanvas")
        shot("game")
        # Selecting the location card by wheel previews immediately, but does not submit.
        expect(p.locator(".focus-backdrop")).to_have_css("opacity","1")
        tool=p.locator(".tool-wheel .curved-dial");tool.hover()
        n=len(paid);p.mouse.wheel(0,-120)
        expect(tool.locator(".dial-option.focused .dial-label")).to_have_text("确认定位")
        pin_point();expect(p.locator(".location-prompt")).to_be_visible()
        expect(p.locator(".focus-backdrop")).to_have_css("opacity","0")
        expect(p.locator(".confirm-dialog[open]")).to_have_count(0);assert len(paid)==n
        shot("auto-location")
        p.wait_for_timeout(250);p.mouse.wheel(0,120);photo();expect(p.locator(".location-prompt")).to_have_count(0)
        expect(p.locator(".focus-backdrop")).to_have_css("opacity","1");assert len(paid)==n
        click("确认定位");pin_point();expect(p.locator(".location-prompt")).to_be_visible();expect(p.locator(".confirm-dialog[open]")).to_have_count(0)
        click("确认当前位置");expect(p.locator(".confirm-dialog[open]")).to_be_visible();click("取消");assert len(paid)==n;click("返回照片");photo()
        # First paid analysis, then protect a real existing save through tutorial.
        select_target(hover_check=True)
        n=len(paid);click("点击推理");click("取消");ep(100);assert len(paid)==n
        click("点击推理");dlg_ok();p.locator(".insight-view .clue-card").wait_for();ep(90)
        n=len(paid);p.keyboard.press("Escape");photo();click("点击推理");p.locator(".insight-view .clue-card").wait_for();ep(90);assert len(paid)==n
        if os.getenv("GEOLENS_TEST_GAME_ONLY")!="1":
            before=state()
            expect(p.locator(".help-link")).to_have_count(0);p.get_by_role("link",name="返回主页",exact=True).click();click("新手教程");photo()
            expect(p.locator(".stage")).not_to_contain_text("EP")
            expect(p.locator(".guide-next")).to_be_enabled()
            guide_next()
            expect(p.locator(".guide-next")).to_be_disabled()
            select_target(True,True);guide_next()
            prior=len(paid);click("点击推理");p.locator(".insight-view").wait_for();guide_next()
            click("特征比较");p.locator(".match-pane").wait_for();guide_next()
            click("立体地形");p.locator(".three-canvas").wait_for();guide_next()
            click("点击推理");p.locator(".insight-view").wait_for();guide_next()
            click("收起照片");pin_point();guide_next()
            expect(p.locator(".guide-next")).to_be_disabled()
            p.mouse.move(190,250);p.mouse.down();p.mouse.move(460,330,steps=8);p.mouse.up();guide_next()
            click("恢复照片");photo();click("收起照片");pin_point()
            submit();guide_next();expect(p.locator(".guide-next")).to_have_text("完成教程");shot("tutorial-result")
            guide_next();expect(p.locator(".home")).to_be_visible()
            assert len(paid)==prior,(paid,prior)
            assert state()["session"]==before["session"] and state()["unlocked"]==before["unlocked"]
            assert canvas.evaluate("el=>el===window.firstCanvas")
            click("开始游戏");photo();ep(90)
        else:
            p.keyboard.press("Escape");photo();ep(90)
        # Dial scroll changes focus but no backend action; compare and terrain paid once.
        select_target()
        tool=p.locator(".tool-wheel .curved-dial")
        before_requests=len(paid)
        tool.hover();p.mouse.wheel(0,120);expect(tool.locator(".dial-option.focused .dial-label")).to_have_text("特征比较")
        assert len(paid)==before_requests
        click("特征比较");dlg_ok();p.locator(".match-pane .compare-grid").wait_for();ep(65)
        shot("match")
        p.keyboard.press("Escape");photo();click("立体地形");dlg_ok();p.locator(".three-canvas").wait_for();ep(25)
        shot("terrain")
        p.keyboard.press("Escape");photo();p.reload();photo();ep(25)
        expect(p.locator(".overview")).to_have_count(0)
        click("特征比较");p.locator(".match-pane").wait_for();ep(25)
        click("返回原图");photo()
        click("收起工具栏");expect(p.locator(".tool-wheel .curved-dial")).to_have_count(0);photo();shot("folded");click("展开工具栏");expect(p.locator(".tool-wheel .curved-dial")).to_be_visible();prior=len(paid);click("特征比较");p.locator(".match-pane").wait_for();ep(25);assert len(paid)==prior;click("返回原图");photo()
        # Five rounds; initial pin restore never submits, toolbar confirmation and exact pixel center.
        for i in range(5):
            photo()
            if i:ep(100)
            click("收起照片");pin_point()
            if i==0:
                for w,h in [(1920,1080),(1440,900),(1366,768),(768,1024),(375,812)]:
                    p.set_viewport_size({"width":w,"height":h});pin_point()
                    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    if w==375:shot("mobile-pin")
                p.set_viewport_size({"width":1440,"height":900})
                prior=len(paid);click("恢复照片");photo();assert len(paid)==prior
                click("收起照片");expect(p.locator(".location-prompt")).to_be_visible();expect(button("确认定位")).to_be_visible()
                toggle=button("行政区划叠加");toggle.click();expect(toggle).to_have_attribute("aria-pressed","true");toggle.click();expect(toggle).to_have_attribute("aria-pressed","false")
                prior=len(paid)
                click("收起工具栏");p.mouse.move(190,260);p.mouse.down();p.mouse.move(400,320,steps=7);p.mouse.up();click("展开工具栏")
                click("确认当前位置");expect(p.locator(".confirm-dialog[open]")).to_be_visible();click("取消");assert len(paid)==prior
                shot("pin")
            submit()
            if i==0:
                click("算法标注");expect(p.locator(".review-layers")).to_be_visible();click("结果")
            click("下一题" if i<4 else "查看整局结果")
        expect(p.locator("tbody tr")).to_have_count(5);shot("summary")
        click("重新开始");photo();ep(100)
        assert not errors,errors
        assert not http,http
        assert not any("/roads.geojson" in url for url in all_urls)
        print("PASS shared canvas, radial selector/EP, toolbar fold, five rounds, exact pin, direct review, five viewports; no page or internal API errors" + (" (game-only)" if os.getenv("GEOLENS_TEST_GAME_ONLY")=="1" else "; tutorial save isolation and ten steps"))
        print("Console error events:",console_errors)
        print("Failed requests:",failed_requests)
        browser.close()
if __name__=="__main__":run()
