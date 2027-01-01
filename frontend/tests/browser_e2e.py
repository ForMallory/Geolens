"""Run against the bundled demo using a fresh browser context."""
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5173"
SCREEN = Path(__file__).resolve().parents[2] / ".work" / "screens"
SCREEN.mkdir(parents=True, exist_ok=True)


def run():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("CHROMIUM") or None,
            args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
        )
        p = browser.new_page(viewport={"width": 1440, "height": 900})
        errors = []
        p.on("pageerror", lambda exc: errors.append(str(exc)))
        p.on("console", lambda msg: errors.append(msg.text)
             if msg.type == "error" and "Failed to load resource" not in msg.text else None)

        def click(name):
            p.get_by_role("button", name=name, exact=True).first.click()

        def tool(name):
            p.locator(".dock .pop button").filter(has_text=name).click()

        def photo():
            p.locator(".scene .photo-plane img").first.evaluate("img=>img.decode()")

        def shot(name):
            p.screenshot(path=SCREEN / (name + ".jpg"), quality=85)

        def ep(value):
            expect(p.locator(".hud strong")).to_have_text(f"{value} EP")

        p.goto(BASE + "/#/")
        canvas = p.locator(".maplibregl-canvas")
        canvas.wait_for()
        canvas.evaluate("el=>window.firstCanvas=el")
        p.wait_for_timeout(1400)
        shot("home")
        p.get_by_text("新手教程", exact=True).click()
        photo()
        expect(p.locator(".stage")).not_to_contain_text("EP")
        click("放大图像")
        expect(p.locator(".zoom-readout")).to_have_text("125%")
        click("重置图像")
        p.get_by_label("键盘选择目标").select_option(index=1)
        tool("点击推理")
        p.locator(".clue-card").wait_for()
        click("关闭证据")
        click("跳过教程")
        photo()
        ep(100)
        assert canvas.evaluate("el=>el===window.firstCanvas")
        shot("game")
        p.get_by_label("键盘选择目标").select_option(index=1)
        tool("点击推理")
        p.locator(".confirm-dialog input").check()
        click("确认")
        p.locator(".clue-card").wait_for()
        ep(90)
        click("关闭证据")
        click("分析")
        tool("特征比较")
        p.locator(".compare-grid .photo-plane img").last.wait_for()
        expect(p.locator(".compare-grid .photo-view")).to_have_count(2)
        ep(65)
        p.get_by_label("对应连线").uncheck()
        expect(p.locator(".matching-lines")).to_have_count(0)
        click("返回原图")
        click("分析")
        tool("立体地形")
        p.locator(".three-canvas").wait_for()
        ep(25)
        p.get_by_label("增强起伏").check()
        click("二维")
        p.locator(".raster-canvas").wait_for()
        click("区域 50 km")
        click("宏观 200 km")
        click("三维")
        p.locator(".three-canvas").wait_for()
        click("返回原图")
        p.reload()
        photo()
        ep(25)
        p.mouse.click(70, 240, button="right")
        expect(p.locator(".overview .evidence-chip")).to_have_count(1)
        p.locator(".clue-actions button").first.click()
        p.locator(".match-pane").wait_for()
        ep(25)
        click("返回原图")
        for i in range(5):
            photo()
            if i:
                ep(100)
            click("收起照片")
            p.wait_for_timeout(500)
            if not i:
                for w, h in [(1920,1080),(1366,768),(768,1024),(375,812),(1440,900)]:
                    p.set_viewport_size({"width":w, "height":h})
                    box = p.locator(".pin").bounding_box()
                    assert abs(box["x"] + box["width"]/2 - w/2) < 1
                    assert abs(box["y"] + box["height"] - h/2) < 1
                    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
                click("地图图层")
                click("地形")
                click("地图图层")
                p.wait_for_timeout(1500)
                before = p.locator("output").inner_text()
                p.mouse.move(170, 220)
                p.mouse.down()
                p.mouse.move(390, 290, steps=8)
                p.mouse.up()
                expect(p.locator("output")).not_to_have_text(before)
                shot("pin")
            click("确认定位")
            p.locator(".confirm-dialog .primary").click()
            p.locator(".score-panel").wait_for()
            if not i:
                click("证据")
                p.get_by_text("实例分割", exact=False).first.click()
                p.get_by_text("语义分割", exact=False).first.click()
                click("关闭证据")
            click("下一题" if i < 4 else "查看整局结果")
        expect(p.locator("tbody tr")).to_have_count(5)
        shot("summary")
        click("重新开始")
        photo()
        ep(100)
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    run()
