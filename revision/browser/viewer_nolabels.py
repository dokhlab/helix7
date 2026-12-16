"""Capture the structure viewer canvas in its default view (extracellular side up, no spin)
without the two side labels the viewer draws inside the canvas, for the graphical abstract.
The labels are suppressed by replacing addLabel on the viewer the page creates; the
orientation code of the page is untouched. Also prints which 3Dmol.js file the page loaded.
Usage: python viewer_nolabels.py <base url> <out png>
"""
import sys
from playwright.sync_api import sync_playwright
BASE, OUT = sys.argv[1], sys.argv[2]
HOOK = """
(() => { let v, proxy; Object.defineProperty(window, '$3Dmol', { configurable: true,
  set(x) { v = x; proxy = new Proxy(x, { get(t, k) {
      if (k === 'createViewer') return (...a) => { const w = t.createViewer(...a); w.addLabel = () => null; return w; };
      if (k === '__nolabels') return true;
      return t[k]; } }); },
  get() { return proxy; } }); })();
"""
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
    ctx = b.new_context(viewport={"width": 1440, "height": 1100}, device_scale_factor=4, reduced_motion="reduce")
    pg = ctx.new_page(); pg.add_init_script(HOOK)
    scripts, errors = [], []
    pg.on("request", lambda r: scripts.append(r.url) if "3Dmol" in r.url or "3dmol" in r.url else None)
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(BASE + "/receptor/drd2_human?theme=light&structure=6CM4", wait_until="networkidle")
    pg.get_by_role("tab", name="Structure").first.click()
    pg.wait_for_timeout(9000)
    print("hook:", pg.evaluate("(() => { const d = Object.getOwnPropertyDescriptor(window, '$3Dmol'); return [typeof d.get, !!window.$3Dmol.__nolabels, String(window.$3Dmol.createViewer).slice(0, 60)]; })()"))
    print("3Dmol requests:", scripts)
    print("page errors:", errors)
    print("orientation text:", pg.evaluate("document.body.innerText.match(/default view: extracellular side up|orientation not determined/)?.[0]"))
    cv = pg.locator("canvas").first
    print("canvas", cv.bounding_box())
    pg.evaluate("""() => { const c=document.querySelectorAll('canvas')[0]; let box=c.parentElement.parentElement; box.querySelectorAll('*').forEach(e=>{ if(!e.contains(c) && e!==c) e.style.visibility='hidden'; }); }""")
    pg.wait_for_timeout(500)
    cv.screenshot(path=OUT)
    b.close()
