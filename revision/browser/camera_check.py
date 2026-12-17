"""Is the extracellular side up in the default view of the structure viewer?

Usage: python camera_check.py <base url> <receptors.json> <out tsv> [n per class, default 6]
Sample: for every GPCR class, a simple random sample (random.Random(20261216), receptors sorted
by id) of up to n receptors with an experimental structure and up to 3 without one (those show
the AlphaFold model). For each, the receptor page is opened, the Structure tab clicked, and the
viewer the page created is read (the page code is not changed; the viewer object is captured as
the page creates it). Test, independent of the page's own orientation code:
  1. take the C-alpha atoms of the chain GPCRdb names as the preferred chain of the PDB entry
     shown (the chain the page orients on; a crystal can hold a second copy pointing the other
     way, as chain A of 7YXA does), else of the chain whose residues best match the receptor
     sequence; a residue matches when its number and amino acid both equal the GPCRdb residue
     table served by the API;
  2. project them to the screen with the viewer's own modelToScreen;
  3. PASS when the mean screen height of the extracellular loops (ECL1-3) is above that of the
     intracellular loops (ICL1-3). The margin is given in screen pixels (positive = correct).
"not checkable" = fewer than 30 matched residues, or no residue in one of the two loop sets.
Had the camera been upside down, the margin would be negative and the row would read FAIL.
"""
import csv
import json
import random
import sys
from collections import defaultdict
from playwright.sync_api import sync_playwright

BASE, RJSON, OUT = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3]
N = int(sys.argv[4]) if len(sys.argv) > 4 else 6
receptors = sorted(json.load(open(RJSON)), key=lambda r: r["_id"])
by = defaultdict(lambda: {"exp": [], "model": []})
for r in receptors:
    by[r["classification"]["classCode"]]["exp" if r.get("structureCount") else "model"].append(r)
rng = random.Random(20261216)
sample = []
for code in sorted(by):
    sample += [(r, "experimental") for r in rng.sample(by[code]["exp"], min(N, len(by[code]["exp"])))]
    sample += [(r, "AlphaFold model") for r in rng.sample(by[code]["model"], min(3, len(by[code]["model"])))]
HOOK = """
(() => { let v, proxy; window.__h7v = []; Object.defineProperty(window, '$3Dmol', { configurable: true,
  set(x) { v = x; proxy = new Proxy(x, { get(t, k) {
      if (k === 'createViewer') return (...a) => { const w = t.createViewer(...a); window.__h7v.push(w); return w; };
      return t[k]; } }); },
  get() { return proxy; } }); })();
"""
TEST = """
async ([id, pref]) => {
  const all = []; let total = 1;
  for (let off = 0; off < total; off += 500) {
    const page = await (await fetch(`/api/v1/receptors/${id}/residues?limit=500&offset=${off}`)).json();
    if (!page.data) return { status: 'error', error: 'residue API: ' + JSON.stringify(page).slice(0, 100) };
    total = page.total; all.push(...page.data);
  }
  const res = { data: all, total };
  const seq = new Map(res.data.map(r => [r.sequenceNumber, r]));
  const three = {A:'ALA',R:'ARG',N:'ASN',D:'ASP',C:'CYS',Q:'GLN',E:'GLU',G:'GLY',H:'HIS',I:'ILE',L:'LEU',K:'LYS',M:'MET',F:'PHE',P:'PRO',S:'SER',T:'THR',W:'TRP',Y:'TYR',V:'VAL'};
  const v = window.__h7v[window.__h7v.length - 1];
  if (!v) return { status: 'no viewer' };
  const atoms = v.getModel().selectedAtoms({ atom: 'CA' });
  const chains = {};
  for (const a of atoms) { const r = seq.get(a.resi); if (r && three[r.aminoAcid] === a.resn) (chains[a.chain] ??= []).push([a, r.segment]); }
  const shownPdb = (document.body.innerText.match(/PDB ([0-9][A-Z0-9]{3})/) || [])[1];
  const want = shownPdb && pref[shownPdb];
  const best = (want && chains[want]) ? [want, chains[want]] : Object.entries(chains).sort((x, y) => y[1].length - x[1].length)[0];
  if (!best || best[1].length < 30) return { status: 'not checkable', matched: best ? best[1].length : 0, residues: res.total };
  const ys = { EC: [], IC: [] };
  for (const [a, seg] of best[1]) {
    const k = /^ECL[123]$/.test(seg) ? 'EC' : /^ICL[123]$/.test(seg) ? 'IC' : null;
    if (k) ys[k].push(v.modelToScreen({ x: a.x, y: a.y, z: a.z }).y);
  }
  if (!ys.EC.length || !ys.IC.length) return { status: 'not checkable', matched: best[1].length, ec: ys.EC.length, ic: ys.IC.length };
  const mean = x => x.reduce((s, y) => s + y, 0) / x.length;
  const margin = mean(ys.IC) - mean(ys.EC);     // screen y grows downward
  return { status: margin > 0 ? 'PASS' : 'FAIL', margin: Math.round(margin), chain: best[0], matched: best[1].length, ec: ys.EC.length, ic: ys.IC.length,
           label: (document.body.innerText.match(/default view: extracellular side up|orientation not determined/) || [''])[0],
           shown: (document.body.innerText.match(/PDB [0-9][A-Z0-9]{3}|AlphaFold[^\\n]{0,40}/) || [''])[0] };
}
"""
rows = []
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
    ctx = b.new_context(viewport={"width": 1440, "height": 1100}, reduced_motion="reduce")
    for r, kind in sample:
        pg = ctx.new_page(); pg.add_init_script(HOOK)
        try:
            pg.goto(f"{BASE}/receptor/{r['_id']}", wait_until="networkidle", timeout=120000)
            pg.get_by_role("tab", name="Structure").first.click()
            pg.wait_for_function("window.__h7v && window.__h7v.length && window.__h7v[window.__h7v.length-1].getModel() && window.__h7v[window.__h7v.length-1].getModel().selectedAtoms({atom:'CA'}).length > 0", timeout=240000)
            pg.wait_for_timeout(1500)
            res = pg.evaluate(TEST, [r["_id"], {x.get("pdbId"): x.get("preferredChain") for x in r.get("structures") or [] if x.get("preferredChain")}])
        except Exception as e:  # noqa: BLE001
            res = {"status": "error", "error": str(e).splitlines()[0][:120]}
        rows.append([r["classification"]["classCode"], r["_id"], r["gene"], kind, res.get("status"), res.get("margin"), res.get("shown"),
                     res.get("chain"), res.get("matched"), res.get("ec"), res.get("ic"), res.get("label"), res.get("error")])
        print(*rows[-1], flush=True)
        pg.close()
    b.close()
with open(OUT, "w", newline="") as fh:
    w = csv.writer(fh, delimiter="\t")
    w.writerow(["class", "receptor", "gene", "kind", "result", "margin_px", "shown", "chain", "matched_residues", "ecl_residues", "icl_residues", "page_label", "error"])
    w.writerows(rows)
from collections import Counter
print(Counter((r[3], r[4]) for r in rows))
