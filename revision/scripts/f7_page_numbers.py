"""F7: every number on every data page, and whether a source is stated beside it.

Usage (Playwright image, on the staging network):
  python f7_page_numbers.py <base url> <out dir>
A "number" is a visible text token that is a quantity: digits not glued to
letters (so ADRB2, 5-HT2A, 6CM4 and D2 are names, not numbers). Tokens inside a
source note itself are not counted. A number is "sourced" when one of these holds:
  note   its nearest enclosing block (section, .panel, [data-block], [role=tabpanel],
         table, li) or a following sibling of that block within the same parent
         holds a [data-source-note] paragraph;
  link   it sits inside a link (the link is its source record), or its table row /
         list item holds a link to a source record;
  record it is on a release or download page ([data-provenance]): those pages are the
         provenance record itself - release id, build time, source versions, file sizes and
         the per-rule counts, all read from that release's manifest;
  tab    it is the count badge of the open tab and that tab's panel holds a source note;
  ui     it is page furniture, not data: pagination, the release id in the footer,
         table sort/filter controls ([data-ui], nav, footer, button, input, select, svg axis text).
Everything else is listed as UNSOURCED. The receptor page is opened tab by tab.
Had no note been added, every data number outside a link would be listed here.
"""
import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

base, out = sys.argv[1].rstrip("/"), Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
PAGES = ["/", "/browse", "/browse?class=A", "/classes", "/tree", "/download", "/releases",
         "/receptor/drd2_human", "/receptor/adrb2_human", "/receptor/o51g2_human", "/receptor/o6c76_human", "/receptor/gpr3_human",
         "/receptor/glp1r_human"]
JS = r"""
() => {
  const root = document.querySelector('main') || document.body;
  const NUM = /(?<![A-Za-z0-9‐-―-])[+−-]?\d[\d,]*(?:\.\d+)?(?:\s?%|(?=[\s).,;:×x/]|$))(?![A-Za-z0-9])/g;
  const BLOCK = 'section, .panel, [data-block], [role=tabpanel], table, li, article';
  const UI = 'nav, footer, button, input, select, textarea, [data-ui], svg, [aria-hidden=true], code, pre';
  const rows = [];
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = walker.nextNode())) {
    const el = n.parentElement; if (!el) continue;
    const text = n.textContent; if (!/\d/.test(text)) continue;
    const st = getComputedStyle(el); const r = el.getBoundingClientRect();
    if (st.display === 'none' || st.visibility === 'hidden' || (r.width === 0 && r.height === 0)) continue;
    if (el.closest('[data-source-note]')) continue;
    const tokens = text.match(NUM); if (!tokens) continue;
    let how = null;
    const SRCLINK = 'a[href^="http"], a[href^="/api"], a[href^="/releases"], a[href^="/download"]';
    const tab = el.closest('[role=tab]');
    if (tab) {
      if (tab.getAttribute('aria-selected') !== 'true') continue;   // judged when its own tab is open
      const panel = document.querySelector('[role=tabpanel]');
      how = panel && panel.querySelector('[data-source-note]') ? 'tab' : null;
    }
    else if (el.closest('[data-provenance]')) how = 'record';
    else if (el.closest(SRCLINK)) how = 'link';
    else {
      const line = el.closest('tr, li, [data-row]');
      if (line && line.querySelector(SRCLINK)) how = 'link';
    }
    if (!how && !tab) {
      for (let b = el; b && b !== root && !how; b = b.parentElement) {
        const nx = b.nextElementSibling;
        if (nx && nx.matches('[data-source-note]')) how = 'note';
        else if (b.matches(BLOCK) && b.querySelector('[data-source-note]')) how = 'note';
      }
    }
    if (!how && el.closest(UI)) how = 'ui';
    const where = (() => { const h = el.closest('section, .panel, [role=tabpanel]'); const t = h && h.querySelector('h1,h2,h3,.mono-label'); return t ? t.textContent.trim().slice(0, 60) : ''; })();
    rows.push({ tokens, text: text.trim().slice(0, 90), how: how || 'UNSOURCED', where, tag: el.tagName.toLowerCase() + '.' + (el.className || '').toString().split(' ').slice(0, 3).join('.') });
  }
  return rows;
}
"""
summary, unsourced, furniture = [], [], []
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1440, "height": 1000})
    for path in PAGES:
        pg.goto(base + path, wait_until="networkidle", timeout=120000)
        views = [("", None)]
        if path.startswith("/receptor/"):
            views = [(t.inner_text().strip(), i) for i, t in enumerate(pg.locator('[role=tab]').all())] or views
        for name, idx in views:
            if idx is not None:
                pg.locator('[role=tab]').nth(idx).click(); pg.wait_for_timeout(900)
            rows = pg.evaluate(JS)
            c = {}
            for r in rows:
                c[r["how"]] = c.get(r["how"], 0) + len(r["tokens"])
            view = path + (f" [{name.splitlines()[0]}]" if name else "")
            summary.append({"view": view, **c})
            unsourced += [dict(r, view=view) for r in rows if r["how"] == "UNSOURCED"]
            furniture += [dict(r, view=view) for r in rows if r["how"] == "ui"]
            print(view, c, flush=True)
    b.close()
(out / "f7_summary.json").write_text(json.dumps(summary, indent=1))
with (out / "f7_unsourced.tsv").open("w") as fh:
    fh.write("view\tblock\telement\tnumbers\ttext\n")
    for r in unsourced:
        fh.write("\t".join([r["view"], r["where"], r["tag"], " ".join(r["tokens"]), r["text"].replace("\t", " ").replace("\n", " ")]) + "\n")
with (out / "f7_ui.tsv").open("w") as fh:
    fh.write("view\tblock\telement\tnumbers\ttext\n")
    for r in furniture:
        fh.write("\t".join([r["view"], r["where"], r["tag"], " ".join(r["tokens"]), r["text"].replace("\t", " ").replace("\n", " ")]) + "\n")
print("UNSOURCED numbers:", sum(len(r["tokens"]) for r in unsourced), "in", len(unsourced), "text nodes")
