| Data class | Total | Referenced | Unreferenced | Withheld | Basis of the reference |
|---|---:|---:|---:|---:|---|
| Receptors (GPCRdb entry + UniProt accession) | 810 | 810 | 0 | 0 | GPCRdb entry name; UniProt accession |
| Classification (class, family) | 810 | 810 | 0 | 0 | GPCRdb family slug |
| Orphan flag | 88 | 88 | 0 | 0 | GPCRdb family node named 'Orphan receptors' in the receptor's lineage |
| Experimental structures (GPCRdb list) | 2,287 | 2,252 | 35 | 0 | PDB id; referenced = the id resolves at RCSB and RCSB maps it to the receptor's UniProt accession |
| Further PDB entries mapped by RCSB, not in GPCRdb | 584 | 584 | 0 | 0 | PDB id; listed, not counted as structures |
| Tissue RNA expression values | 37,965 | 37,965 | 0 | 0 | HPA file + Ensembl gene id |
| Single-cell-type RNA expression values | 59,228 | 59,228 | 0 | 0 | HPA file + Ensembl gene id |
| G-protein coupling assignments (GtoPdb, read from the GproteinDb coupling table) | 382 | 382 | 0 | 0 | GtoPdb target page of the receptor (sourceUrl); referenced = the assignment carries that link or a paper |
| Laboratory coupling datasets (GproteinDb coupling table) | 398 | 368 | 30 | 0 | the paper GproteinDb names for the dataset (DOI) |
| Disease associations shown | 12,584 | 12,584 | 0 | 0 | Open Targets disease id + target Ensembl id |
| Literature counts | 810 | 810 | 0 | 0 | stored PubMed query per receptor |
| ClinVar variants | 79,245 | 79,245 | 0 | 0 | ClinVar VariationID |
| gnomAD allele frequencies | 58,658 | 58,658 | 0 | 0 | GRCh38 chrom-pos-ref-alt in gnomAD v4.1 |
| Quantitative pharmacology records | 291,141 | 291,141 | 0 | 0 | by reference kind: {'PubMed': 178372, 'DOI': 4528, 'source record': 67550, 'patent': 40691}; 223591 carry a publication or patent |
| Qualitative records (action or mechanism, no value) | 2,092 | 2,092 | 0 | 0 | PMID or source record id |
| Source measurements withheld as assay constants | 25,369 | 0 | 0 | 25,369 | identical value shared across molecules of one assay (rule in etl/s07_chembl.py, s08_pubchem.py) |
| Compounds | 190,705 | 190,705 | 0 | 0 | GtoPdb ligand id, ChEMBL id or PubChem CID |
| Action labels | 39,542 | 39,542 | 0 | 0 | GtoPdb, ChEMBL mechanism or ChEMBL activity action_type |
| PubMed references | 8,575 | 8,575 | 0 | 0 | every PMID resolved by NCBI esummary; unresolved ids removed and listed |
