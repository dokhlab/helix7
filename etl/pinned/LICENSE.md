# License of the pinned Guide to PHARMACOLOGY extract

`gtopdb-snapshot-20260813.json.gz` holds data from the IUPHAR/BPS Guide to
PHARMACOLOGY (GtoPdb, https://www.guidetopharmacology.org).

## What the file is

The file is an extract, not the GtoPdb download files as distributed. It holds
the interactions of human G protein-coupled receptors (7,995 interactions on
295 receptor genes) and their ligands (4,117), as `etl/s03_gtopdb.py` parsed
them from the GtoPdb files `interactions.csv` and `ligands.csv` downloaded for
the Helix7 build of August 13, 2026. Field names and the normalized action
labels are those of the Helix7 parser. The GtoPdb release banner of the
downloaded files was not recorded. The field `_about` inside the file gives
the same account; it names only CC BY-SA 4.0, and this notice governs.

SHA-256 of the file: `0bab19d4b910f99ce748105f8d6110d2a75a4e86e5cd301efaf25f56c8d98dda`

## License

This file is distributed under both GtoPdb licenses, as GtoPdb states them at
https://www.guidetopharmacology.org/about.jsp:

- the database: Open Data Commons Open Database License (ODbL),
  https://opendatacommons.org/licenses/odbl/
- its contents: Creative Commons Attribution-ShareAlike 4.0 International
  (CC BY-SA 4.0), https://creativecommons.org/licenses/by-sa/4.0/

This applies to this file only. Helix7 itself, the site and the integrated
dataset, is released under CC BY-SA 4.0.

## Citation

As GtoPdb asks at https://www.guidetopharmacology.org/citing.jsp:

Harding SD, Armstrong JF, Faccenda E, Southan C, Alexander SPH, Davenport AP,
Spedding M, Davies JA. The IUPHAR/BPS Guide to PHARMACOLOGY in 2026. Nucleic
Acids Res. 2026;54(D1):D1446-D1456. https://doi.org/10.1093/nar/gkaf1067
(PMID 41160876)
