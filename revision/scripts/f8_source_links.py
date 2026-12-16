"""F8: records that carry a source-record id and no publication - is the id a working link?

Usage: python3 -I f8_source_links.py <etl/out dir> <out dir>
Counts the records with no PMID, DOI or patent, checks that each has a sourceUrl, groups the
URLs by kind, and requests a simple random sample of 10 per kind (random.Random(20261216)).
A link "works" when the final HTTP status is 200. Had sourceUrl been missing the first
count would be non-zero; had a URL pattern been wrong its sample would return 404.
"""
import json
import random
import re
import sys
import time
import urllib.request
from collections import defaultdict
from pathlib import Path

src, out = Path(sys.argv[1]), Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
acts = json.load(open(src / "bioactivities.json"))
only = [a for a in acts if not (a.get("referencePmids") or a.get("referenceDoi") or a.get("referencePatent"))]
missing = [a["_id"] for a in only if not a.get("sourceUrl") or not a.get("sourceRecordId")]
kinds = defaultdict(list)
for a in only:
    if a.get("sourceUrl"):
        kinds[re.sub(r"[0-9]+", "N", re.sub(r"CHEMBL[0-9]+", "CHEMBLN", a["sourceUrl"]))].append(a)
print(f"records {len(acts)}; with a source-record id only {len(only)}; of these without id or URL {len(missing)}")
rng = random.Random(20261216)
lines = []
for kind, rows in sorted(kinds.items(), key=lambda kv: -len(kv[1])):
    sample = rng.sample(sorted(rows, key=lambda a: a["_id"]), min(10, len(rows)))
    ok = 0
    for a in sample:
        req = urllib.request.Request(a["sourceUrl"], headers={"User-Agent": "link-check/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                status = r.status
        except Exception as e:  # noqa: BLE001
            status = getattr(e, "code", None) or type(e).__name__
        ok += status == 200
        lines.append([kind, a["_id"], a["sourceRecordId"], a["sourceUrl"], str(status)])
        time.sleep(0.4)
    print(f"{len(rows):>7}  {kind}  sample {len(sample)}: {ok} returned 200")
with (out / "f8_source_links.tsv").open("w") as fh:
    fh.write("kind\trecord\tsource_record\turl\thttp_status\n")
    fh.writelines("\t".join(x) + "\n" for x in lines)
