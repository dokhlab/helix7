#!/bin/bash
# Every analysis number of the manuscript, recomputed from one build.
# usage: revision/run_analyses.sh <release dir> <etl/out dir> <August export dir> <results dir>
# Writes one sub-directory of <results dir> named after the release id. No network except f8 (link check).
set -euo pipefail
REL=$1; OUT=$2; OLD=$3; RES=$4/$(basename "$REL"); S=$(dirname "$0")/scripts
mkdir -p "$RES"
py() { python3 -I "$@"; }
py "$S/a_reports.py" "$OLD" "$OUT" "$RES/a"                 > "$RES/a_reports.stdout.txt"
py "$S/g3_residual_same_name.py" "$REL" "$RES/a"            > "$RES/g3_residual_same_name.stdout.txt"
py "$S/g1_pubchem_chembl_pairs.py" "$OUT" "$RES/a"          > "$RES/g1_pubchem_chembl_pairs.stdout.txt"
for sub in all non-olfactory olfactory; do
  py "$S/c1_c2_score.py" "$OUT/receptors.json" "$RES/c1_c2_$sub" $sub > "$RES/c1_c2_$sub.stdout.txt"
done
py "$S/c3_variability.py" "$OUT/measurements.jsonl.gz" "$RES/c3" > "$RES/c3_variability.stdout.txt"
py "$S/e_audit.py" "$OUT" "$RES/e"                          > "$RES/e_audit.stdout.txt"
py "$S/f8_source_links.py" "$OUT" "$RES/f"                  > "$RES/f8_source_links.stdout.txt"
cp "$REL/manifest.json" "$RES/manifest.json"
( cd "$RES" && find . -type f ! -name SHA256SUMS | sort | xargs sha256sum > SHA256SUMS )
echo "results in $RES"
