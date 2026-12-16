"""Browser checks of the staging site. Prints what it reads; saves screenshots."""
import json, sys
from playwright.sync_api import sync_playwright
BASE, OUT = sys.argv[1], sys.argv[2]
res = {}
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=2)
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
    pg.goto(BASE + "/receptor/drd2_human?theme=light", wait_until="networkidle")
    res["theme"] = pg.evaluate("document.documentElement.dataset.theme")
    res["bodyBg"] = pg.evaluate("getComputedStyle(document.body).backgroundColor")
    tabs = pg.eval_on_selector_all("[role=tab], nav button, button", "els => els.map(e => e.textContent.trim()).filter(t => t.length < 40)")
    res["buttons"] = tabs[:60]
    pg.screenshot(path=OUT + "/drd2-overview-light.png")
    res["attribution"] = pg.evaluate("""() => { const t=[...document.querySelectorAll('*')].find(e => /Data sources|Sources:/i.test(e.textContent) && e.children.length < 40 && e.textContent.length < 600); return t ? t.textContent.trim().slice(0,400) : null }""")
    res["errors"] = errs
    b.close()
print(json.dumps(res, indent=1))
