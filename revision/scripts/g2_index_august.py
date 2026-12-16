"""G2: write index.json for the August export so the archive lists it.

Usage: python3 -I g2_index_august.py <release dir of 2026.08.15>
Everything is read from the directory's own files: the file list and digests from
SHA256SUMS (each digest is recomputed and must match), row counts by counting lines,
the build time from stats.json's computedAt, the counts from stats.json. Fields the
export does not record (pipeline commit, license, source versions) are left empty,
so the page prints "not recorded". Refuses to run if index.json already exists.
"""
import gzip
import hashlib
import json
import sys
from pathlib import Path

d = Path(sys.argv[1])
if (d / "index.json").exists():
    raise SystemExit("index.json exists: a published release is never rewritten")
stats = json.load(open(d / "stats.json"))
files = []
for line in open(d / "SHA256SUMS"):
    digest, name = line.split()
    p = d / name
    assert hashlib.sha256(p.read_bytes()).hexdigest() == digest, f"{name}: digest differs from SHA256SUMS"
    if name in ("README.txt",):
        continue
    rows = sum(1 for _ in gzip.open(p, "rt")) if name.endswith(".jsonl.gz") else None
    files.append({"file": name, "rows": rows, "bytes": p.stat().st_size, "sha256": digest})
index = {"release": {"id": d.name, "builtAt": stats.get("computedAt"), "gitCommit": None, "license": None},
         "sources": {}, "counts": {k: v for k, v in stats.items() if k != "_id"}, "files": files,
         "note": "Export of the database that served the site from 2026-08-15; see README.txt."}
(d / "index.json").write_text(json.dumps(index, indent=1))
print(json.dumps({"id": d.name, "builtAt": index["release"]["builtAt"], "files": [(f["file"], f["rows"]) for f in files]}))
