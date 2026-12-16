"""Run the full Helix7 pipeline, in order.

Every stage is cached on disk, so re-running is cheap and network failures are
recoverable — fix the problem and run again; completed work is not repeated.

  python run_all.py                 run every stage
  python run_all.py --from s04      resume from a stage
  python run_all.py --only s03 s90  run specific stages
"""

from __future__ import annotations

import argparse
import importlib
import sys
import time

STAGES = [
    ("s01_gpcrdb", "GPCRdb receptors, classification, structures"),
    ("s01b_uniprot", "UniProtKB names and identifier cross-references"),
    ("s11_structures", "RCSB PDB cross-check of every structure"),
    ("s12_numbering", "GPCRdb generic residue numbering"),
    ("s02_hpa", "Human Protein Atlas tissue expression"),
    ("s02b_hpa_singlecell", "Human Protein Atlas single-cell expression"),
    ("s03_gtopdb", "Guide to PHARMACOLOGY ligands and interactions"),
    ("s07_chembl", "ChEMBL measurements (pinned local release)"),
    ("s08_pubchem", "PubChem measurements from other depositors"),
    ("s20_merge", "Merge ligand sources: identity, records, actions"),
    ("s21_references", "Validate PubMed ids; per-receptor reference lists"),
    ("s04_opentargets", "Open Targets disease associations"),
    ("s13_variants", "ClinVar variants with gnomAD allele frequencies"),
    ("s05_score", "Development-interest score"),
    ("s09_coupling", "G-protein coupling from GproteinDb, with sources"),
    ("s10_synonyms", "Search synonyms"),
    ("s06_derive", "Classification tree and global stats"),
    ("s80_release", "Release manifest and bulk download files"),
    ("s90_load", "Load into MariaDB"),
]


def run(names: list[str]) -> int:
    started = time.time()
    for name in names:
        desc = dict(STAGES).get(name, "")
        print(f"\n{'=' * 70}\n{name} — {desc}\n{'=' * 70}")
        stage_start = time.time()
        try:
            module = importlib.import_module(name)
            module.main()
        except SystemExit as exc:
            if exc.code:
                print(f"\n! {name} stopped: {exc}")
                return exc.code if isinstance(exc.code, int) else 1
        except Exception as exc:  # noqa: BLE001
            print(f"\n! {name} failed: {type(exc).__name__}: {exc}")
            return 1
        print(f"[{name} took {time.time() - stage_start:.1f}s]")

    print(f"\n{'=' * 70}")
    print(f"pipeline complete in {time.time() - started:.1f}s")
    return 0


def main() -> int:
    order = [s for s, _ in STAGES]
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--from", dest="start", choices=order, help="resume from a stage")
    ap.add_argument("--only", nargs="+", choices=order, help="run only these stages")
    args = ap.parse_args()

    if args.only:
        names = [s for s in order if s in set(args.only)]
    elif args.start:
        names = order[order.index(args.start) :]
    else:
        names = order
        # A full build starts a new manifest, so nothing from an earlier run
        # can be mistaken for this one.
        from common import MANIFEST, OUT_DIR
        (OUT_DIR / MANIFEST).unlink(missing_ok=True)

    return run(names)


if __name__ == "__main__":
    sys.exit(main())
