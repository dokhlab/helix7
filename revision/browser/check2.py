import json, sys
from playwright.sync_api import sync_playwright
BASE, OUT = sys.argv[1], sys.argv[2]
res = {}
def rows(pg, name):
    return pg.evaluate("""(n) => [...document.querySelectorAll('tbody tr')].filter(r => r.textContent.toLowerCase().includes(n)).map(r => r.innerText.replace(/\\s+/g,' ').slice(0,260))""", name)
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1440, "height": 1100}, device_scale_factor=2)
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
    pg.goto(BASE + "/receptor/drd2_human?theme=light", wait_until="networkidle")
    pg.get_by_role("button", name="Pharmacology").first.click()
    pg.wait_for_timeout(1500)
    pg.screenshot(path=OUT + "/drd2-pharmacology-light.png")
    res["tableHead"] = pg.evaluate("[...document.querySelectorAll('thead th')].map(e=>e.innerText.trim())")
    res["controls"] = pg.evaluate("[...document.querySelectorAll('button,label')].map(e=>e.innerText.trim()).filter(t=>t && t.length<70)")
    # show all in default view
    for label in ("Show all",):
        btn = pg.get_by_role("button", name=label)
        if btn.count(): btn.first.click(); pg.wait_for_timeout(1500)
    res["defaultRows"] = pg.evaluate("document.querySelectorAll('tbody tr').length")
    for n in ("benperidol", "rotigotine", "blonanserin", "pramipexole", "lisuride", "cannabidiol"):
        res["default:" + n] = rows(pg, n)
    load = pg.get_by_role("button", name="Load all")
    res["loadAllButtons"] = load.count()
    if load.count():
        load.first.click(); pg.wait_for_timeout(8000)
        sa = pg.get_by_role("button", name="Show all")
        if sa.count(): sa.first.click(); pg.wait_for_timeout(4000)
        res["allRows"] = pg.evaluate("document.querySelectorAll('tbody tr').length")
        res["all:cannabidiol"] = rows(pg, "cannabidiol")
    res["text0.0149"] = pg.evaluate("document.body.innerText.includes('0.0149')")
    for tab, shot in (("Structure", "structure"), ("Disease", "disease"), ("References", "references")):
        pg.get_by_role("button", name=tab).first.click(); pg.wait_for_timeout(5000 if tab == "Structure" else 1500)
        pg.screenshot(path=f"{OUT}/drd2-{shot}-light.png", full_page=True)
        res[tab] = pg.evaluate("document.querySelector('main').innerText.replace(/\\s+/g,' ').slice(300,1300)")
    res["errors"] = errs
    b.close()
print(json.dumps(res, indent=1))
