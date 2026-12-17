"""Screenshots of every tab of one receptor page (light theme, 2x).
Usage: python tab_shots.py <base url> <out dir> <receptor id>"""
import sys
from playwright.sync_api import sync_playwright
BASE, OUT, RID = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3]
short = RID.split("_")[0]
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
    pg = b.new_page(viewport={"width": 1440, "height": 1100}, device_scale_factor=2)
    pg.goto(f"{BASE}/receptor/{RID}?theme=light", wait_until="networkidle", timeout=120000)
    for tab, name in (("Overview", "overview"), ("Structure", "structure"), ("Expression", "expression"),
                      ("Pharmacology", "pharmacology"), ("Disease", "disease-variants"), ("References", "references")):
        pg.get_by_role("tab", name=tab).first.click()
        pg.wait_for_timeout(9000 if tab == "Structure" else 2500)
        pg.screenshot(path=f"{OUT}/{short}-{name}.png", full_page=True)
        print(name, pg.evaluate("document.body.scrollHeight"))
    b.close()
