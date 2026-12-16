"""Resolve each GPCRdb structure that RCSB does not map to the receptor's UniProt accession.

Usage: python3 -I f3_structures_unmapped.py <etl/out/receptors.json> <out.tsv>

For each such entry, asks the RCSB data API for every polymer entity: description,
source organism(s), UniProt accessions RCSB assigns, and sequence length. The verdict is
mechanical and stated per row:
  human receptor entity, no accession assigned at RCSB   an entity's description or gene names the
        receptor, its organism is Homo sapiens, and RCSB lists no UniProt accession for it
  receptor entity mapped to another accession: <acc> (<organism>)
  chimera or fusion: the entity carries several accessions or organisms
  unresolved   none of the above
"""
import json, sys, urllib.request, time
src, out = sys.argv[1:3]
Q = """query($id:String!){entry(entry_id:$id){rcsb_id struct{title} rcsb_accession_info{initial_release_date}
 polymer_entities{rcsb_polymer_entity{pdbx_description} entity_poly{rcsb_sample_sequence_length}
 rcsb_entity_source_organism{scientific_name rcsb_gene_name{value}}
 rcsb_polymer_entity_container_identifiers{entity_id uniprot_ids reference_sequence_identifiers{database_name database_accession}}}}}"""
def ask(pid):
    req = urllib.request.Request("https://data.rcsb.org/graphql", data=json.dumps({"query": Q, "variables": {"id": pid}}).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "structure-check/1.0"})
    for a in range(4):
        try:
            return json.load(urllib.request.urlopen(req, timeout=60))["data"]["entry"]
        except Exception:
            time.sleep(3 * (a + 1))
    raise SystemExit(f"RCSB gave no answer for {pid}")
rows = []
for r in json.load(open(src)):
    for s in r["structures"]:
        if "not mapped" not in (s.get("rcsbStatus") or "") and "not found" not in (s.get("rcsbStatus") or ""):
            continue
        e = ask(s["pdbId"])
        if e is None:
            rows.append((r["gene"], r["uniprot"], s["pdbId"], "", "", "not found at RCSB", "")); continue
        ents = []
        verdict = "unresolved"
        for pe in e["polymer_entities"]:
            desc = (pe["rcsb_polymer_entity"] or {}).get("pdbx_description") or ""
            orgs = sorted({o["scientific_name"] for o in pe.get("rcsb_entity_source_organism") or [] if o.get("scientific_name")})
            genes = sorted({g["value"] for o in pe.get("rcsb_entity_source_organism") or [] for g in (o.get("rcsb_gene_name") or [])})
            accs = (pe["rcsb_polymer_entity_container_identifiers"] or {}).get("uniprot_ids") or []
            ents.append(f"[{desc} | {','.join(orgs) or 'organism not given'} | genes {','.join(genes) or '-'} | UniProt {','.join(accs) or 'none'} | {pe['entity_poly']['rcsb_sample_sequence_length']} aa]")
            is_receptor = r["gene"].upper() in [g.upper() for g in genes]
            if is_receptor:
                if r["uniprot"] in accs:
                    verdict = "mapped now (RCSB lists the accession for this entity)"
                elif len(orgs) > 1 or len(accs) > 1:
                    verdict = f"chimera or fusion: gene {r['gene']} entity with organisms {','.join(orgs)} and accessions {','.join(accs) or 'none'}"
                elif not accs and orgs == ["Homo sapiens"]:
                    verdict = "human receptor entity, no accession assigned at RCSB"
                elif accs:
                    verdict = f"receptor entity mapped to another accession: {','.join(accs)} ({','.join(orgs)})"
                elif orgs:
                    verdict = f"receptor gene named, organism {','.join(orgs)}, no accession assigned at RCSB"
        rows.append((r["gene"], r["uniprot"], s["pdbId"], (e["rcsb_accession_info"]["initial_release_date"] or "")[:10], e["struct"]["title"], verdict, " ".join(ents)))
        time.sleep(0.3)
with open(out, "w") as fh:
    fh.write("gene\taccession\tpdb\treleased\ttitle\tverdict\tentities\n")
    for row in rows: fh.write("\t".join(row) + "\n")
from collections import Counter
print(len(rows), "entries"); [print(n, v) for v, n in Counter(x[5].split(":")[0] for x in rows).most_common()]
