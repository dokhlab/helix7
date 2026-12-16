"""Stage 12 — GPCRdb generic residue numbers for every receptor.

One row per residue: sequence number, amino acid, protein segment (N-term, TM1,
ICL1, …) and the GPCRdb generic number in the receptor's own class scheme
(e.g. 3.50x50). Kept in its own table so receptor documents stay small.

Output: out/residues.json   {receptorId: {scheme, residues: [[n, aa, segment, gn]]}}

Source: https://gpcrdb.org/services/residues/extended/<entry_name>/
"""

from __future__ import annotations

from common import fetch_json, read_out, record_report, write_out

BASE = "https://gpcrdb.org/services"


def main() -> None:
    print("=== Helix7 ETL stage 12: GPCRdb generic residue numbering ===")
    receptors = read_out("receptors.json")
    out: dict[str, dict] = {}
    missing: list[str] = []
    for i, r in enumerate(receptors, 1):
        data = fetch_json(f"{BASE}/residues/extended/{r['entryName']}/", timeout=60)
        if not data:
            missing.append(r["gene"])
            continue
        rows = [
            [d["sequence_number"], d["amino_acid"], d.get("protein_segment"), d.get("display_generic_number")]
            for d in data
        ]
        out[r["_id"]] = {"scheme": r.get("numberingScheme"), "residues": rows}
        r["numberedResidues"] = sum(1 for row in rows if row[3])
        if i % 100 == 0 or i == len(receptors):
            print(f"  [{i}/{len(receptors)}]")
    record_report(
        "numbering",
        {
            "receptorsWithResidueTable": len(out),
            "receptorsWithGenericNumbers": sum(1 for v in out.values() if any(x[3] for x in v["residues"])),
            "missing": missing,
        },
    )
    print(f"\n{len(out)}/{len(receptors)} receptors have a residue table; missing: {missing[:10]}")
    write_out("receptors.json", receptors)
    write_out("residues.json", out)


if __name__ == "__main__":
    main()
