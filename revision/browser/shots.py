import sys
from playwright.sync_api import sync_playwright
BASE, OUT, scale = sys.argv[1], sys.argv[2], float(sys.argv[3])
pages = [a.split("=", 1) for a in sys.argv[4:]]
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=scale)
    for name, url in pages:
        pg.goto(BASE + url + ("&" if "?" in url else "?") + "theme=light", wait_until="networkidle")
        pg.wait_for_timeout(2500)
        pg.screenshot(path=f"{OUT}/{name}.png", full_page=True)
        print(name, pg.evaluate("document.documentElement.dataset.theme"), pg.evaluate("document.body.scrollHeight"))
    b.close()
