"""Capture the structure viewer canvas (default view, no spin) for the graphical abstract."""
import sys
from playwright.sync_api import sync_playwright
BASE, OUT = sys.argv[1], sys.argv[2]
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
    ctx = b.new_context(viewport={"width": 1440, "height": 1100}, device_scale_factor=4, reduced_motion="reduce")
    pg = ctx.new_page()
    pg.goto(BASE + "/receptor/drd2_human?theme=light&structure=6CM4", wait_until="networkidle")
    pg.get_by_role("button", name="Structure").first.click()
    pg.wait_for_timeout(9000)
    cv = pg.locator("canvas").first
    print("canvas", cv.bounding_box())
    print("labels", pg.evaluate("[...document.querySelectorAll('canvas')][0].parentElement.parentElement.innerText.replace(/\\s+/g,' ').slice(0,200)"))
    cv.screenshot(path=OUT + "/viewer-drd2-6CM4-canvas.png")
    pg.evaluate("""() => { const c=document.querySelectorAll('canvas')[0]; let box=c.parentElement.parentElement; box.querySelectorAll('*').forEach(e=>{ if(!e.contains(c) && e!==c) e.style.visibility='hidden'; }); }""")
    pg.wait_for_timeout(500)
    cv.screenshot(path=OUT + "/viewer-drd2-6CM4-clean.png")
    b.close()
