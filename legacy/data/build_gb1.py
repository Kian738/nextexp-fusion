"""Build data/gb1/oracle.csv from FLIP four_mutations_full_data.csv (stdlib only).
Usage: python -I data/build_gb1.py <path/to/four_mutations_full_data.csv>
"""
import csv, json, os, sys

src = sys.argv[1]
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gb1")
pos = ["pos39", "pos40", "pos41", "pos54"]
rows, dropped, total = [], 0, 0
with open(src, newline="", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        total += 1
        v = r["Variants"]
        try:
            y = float(r["Fitness"])
        except (TypeError, ValueError):
            dropped += 1
            continue
        if len(v) != 4:
            dropped += 1
            continue
        rows.append({p: v[i] for i, p in enumerate(pos)} | {"y": y})
with open(os.path.join(out, "oracle.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=pos + ["y"])
    w.writeheader()
    w.writerows(rows)
meta = {"name": "gb1", "features": pos, "categorical": pos, "objective": "y",
        "noise_sd": 0.0, "synthetic": False,
        "source": "https://github.com/J-SNACKKB/FLIP (splits/gb1/four_mutations_full_data.csv); Wu et al., eLife 5:e16965 (2016)",
        "license": "Academic Free License 3.0 (FLIP repo LICENSE)",
        "notes": "Four-site GB1 (positions 39,40,41,54). y = Fitness (higher is better). Rows without numeric Fitness dropped: %d of %d. noise_sd not estimated (0.0)." % (dropped, total)}
json.dump(meta, open(os.path.join(out, "meta.json"), "w"), indent=2)
print(len(rows), "rows written")
