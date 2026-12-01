"""Build data/shields_arylation/oracle.csv from the raw EDBO experiment_index.csv (stdlib only).
Usage: python -I data/build_shields.py <path/to/experiment_index.csv>
"""
import csv, json, os, sys

src = sys.argv[1]
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shields_arylation")
cols = ["base", "ligand", "solvent", "concentration", "temperature", "y"]
rows, dropped, total = [], 0, 0
with open(src, newline="", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        total += 1
        try:
            y = float(r["yield"])
        except (TypeError, ValueError):
            dropped += 1
            continue
        rows.append({"base": r["Base_SMILES"], "ligand": r["Ligand_SMILES"], "solvent": r["Solvent_SMILES"],
                     "concentration": float(r["Concentration"]), "temperature": float(r["Temp_C"]), "y": y})
with open(os.path.join(out, "oracle.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=cols)
    w.writeheader()
    w.writerows(rows)
meta = {"name": "shields_arylation", "features": cols[:5], "categorical": ["base", "ligand", "solvent"],
        "objective": "y", "noise_sd": 0.0, "synthetic": False,
        "source": "https://github.com/b-shields/edbo (experiments/data/direct_arylation/experiment_index.csv); Shields et al., Nature 590, 89-96 (2021)",
        "license": "MIT (repo LICENSE)",
        "notes": "Categoricals are SMILES strings (source has no name column). y = yield (percent). noise_sd not estimated (0.0). Rows with non-numeric yield dropped: %d of %d." % (dropped, total)}
json.dump(meta, open(os.path.join(out, "meta.json"), "w"), indent=2)
print(len(rows), "rows written")
