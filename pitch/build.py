"""Write pitch/data.js from submission/*.json + runs/efficiency.jsonl (run after finalize)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
out = {}
for wl in (351, 527, 1053):
    p = ROOT / "submission" / f"{wl}.json"
    if p.exists():
        d = json.loads(p.read_text())
        des = d.get("design", {})
        out[wl] = {"rhoR": round(d["rhoR_gcm2"], 3), "E": d["laser_MJ_reported"], "abs": round(d["absorbed_frac"], 2),
                   "rob": [round(x, 3) for x in d["checks"]["robustness_R_pm1pct"]], "R": round(des.get("dt_radius_um", 0)),
                   "layers": [[L["material"], round(L["thickness_um"], 1)] for L in des.get("layers", [])],
                   "pulse": [des["pulse"]["t_ns"], [round(x, 1) for x in des["pulse"]["P_TW"]]] if "pulse" in des else None}
hist = {351: [], 527: [], 1053: []}  # chronological rhoR of every run, per wavelength
files = sorted((ROOT / "runs" / "campaigns").glob("*.jsonl"), key=lambda f: f.stat().st_mtime)
n_runs = 0
for f in files:
    for line in f.open():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        n_runs += 1
        w = r.get("wl") or (r.get("design") or {}).get("wavelength_nm")
        if w in hist and r.get("status") == "done":
            hist[w].append(round(float(r.get("rhoR") or 0), 3))
(Path(__file__).parent / "data.js").write_text("window.SUB=" + json.dumps(out) + f";window.NRUNS={n_runs};window.HIST="
                                               + json.dumps(hist, separators=(",", ":")) + ";\n")
print("wrote pitch/data.js", {k: v["rhoR"] for k, v in out.items()}, n_runs)
