"""Pick, verify and export the submission design per wavelength.
1. top-N distinct designs from all logs (coarse score) -> re-run at scoring zoning (400 DT cells, ablator <=0.15 um, 0.05 ns dumps)
2. calibrate: scale pulse power so the MULTI-reported energy is just under budget (<= -0.05%); re-run
3. checks: run reached 100 ns, peak P <= 330 TW, rules.validate ok; robustness: R_DT +-1%
4. export submission/<wl>_fort.12 and submission/<wl>.json
python scripts/finalize.py --wl 351 [--top 4] [--n-jobs 3]
"""
import argparse, glob, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nextexp.fusion import campaign as C, deck, rules, runner  # noqa: E402

SUB = ROOT / "submission_w"


def top_designs(wl, n, pattern="*.jsonl"):
    seen, rows = set(), []
    for f in glob.glob(str(C.OUT / pattern)):
        for line in open(f):
            r = json.loads(line)
            if r.get("wl") == wl and r.get("design") and r.get("rhoR"):
                rows.append((r["rhoR"], r["design"]))
    rows.sort(key=lambda t: -t[0])
    out = []
    for v, d in rows:
        k = (round(d["dt_radius_um"], 0), tuple(round(L["thickness_um"], 0) for L in d["layers"]))
        if k not in seen:
            seen.add(k)
            out.append((v, d))
        if len(out) == n:
            break
    return out


def calibrate(d, res, target=0.9995):
    B = rules.WAVELENGTHS[d["wavelength_nm"]]
    k = target * B / res["laser_MJ_reported"]
    p = d["pulse"]
    d = dict(d, pulse={"t_ns": p["t_ns"], "P_TW": [min(rules.P_MAX_TW, x * k) for x in p["P_TW"]]})
    return d


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--wl", type=int, required=True)
    ap.add_argument("--top", type=int, default=4)
    ap.add_argument("--n-jobs", type=int, default=3)
    ap.add_argument("--src", default="*.jsonl", help="log glob, e.g. 'polish_351_*' for scoring-fidelity candidates")
    a = ap.parse_args()
    B = rules.WAVELENGTHS[a.wl]
    cands = top_designs(a.wl, a.top, a.src)
    res = runner.run_many([d for _, d in cands], n_jobs=a.n_jobs, scoring=True)
    for (v, d), r in zip(cands, res):
        print(f"coarse {v:.4f} -> scoring {r.get('rhoR_gcm2')}  E_rep {r.get('laser_MJ_reported')}", flush=True)
    i = max(range(len(res)), key=lambda i: res[i].get("rhoR_gcm2") or 0)
    d, r = cands[i][1], res[i]
    for _ in range(3):  # energy calibration against MULTI's own integral
        if B * 0.999 <= r["laser_MJ_reported"] <= B:
            break
        d2 = calibrate(d, r)
        r2 = runner.run(d2, scoring=True)
        if r2.get("status") != "done" or r2.get("laser_MJ_reported") is None:
            r2 = runner.run(d2, scoring=True, use_cache=False)  # one retry, then fall back
        print(f"calibrated -> {r2.get('rhoR_gcm2')}  E_rep {r2.get('laser_MJ_reported')}", flush=True)
        if r2.get("laser_MJ_reported") is None:
            break
        d, r = d2, r2
    if not (r.get("laser_MJ_reported") or 9e9) <= B:  # calibration failed: best candidate already inside the budget
        ok = [j for j in range(len(res)) if (res[j].get("laser_MJ_reported") or 9e9) <= B]
        if not ok:
            sys.exit("no candidate inside the energy budget")
        i = max(ok, key=lambda j: res[j].get("rhoR_gcm2") or 0)
        d, r = cands[i][1], res[i]
        print(f"fallback to in-budget candidate {r.get('rhoR_gcm2')} E_rep {r.get('laser_MJ_reported')}", flush=True)
    if r.get("t_last_ns") is None:  # cached before t_last_ns existed
        r = runner.run(d, scoring=True, use_cache=False)
    rob = []
    for f in (0.99, 1.01):
        dd = dict(d, dt_radius_um=d["dt_radius_um"] * f)
        rr = runner.run(dd, scoring=True)
        rob.append(rr.get("rhoR_gcm2"))
    checks = dict(valid=rules.validate(d)["ok"], reached_100ns=(r.get("t_last_ns") or 0) >= 99.0,
                  energy_ok=r["laser_MJ_reported"] <= B, peak_TW=max(d["pulse"]["P_TW"]), robustness_R_pm1pct=rob)
    SUB.mkdir(exist_ok=True)
    old = SUB / f"{a.wl}.json"
    if old.exists() and json.loads(old.read_text())["rhoR_gcm2"] >= r["rhoR_gcm2"]:
        print(f"keep existing submission ({json.loads(old.read_text())['rhoR_gcm2']:.4f} >= {r['rhoR_gcm2']:.4f})", flush=True)
        sys.exit(0)
    if not all([checks["valid"], checks["reached_100ns"], checks["energy_ok"], checks["peak_TW"] <= rules.P_MAX_TW]):
        print("checks failed, keep existing", checks, flush=True)
        sys.exit(0)
    (SUB / f"{a.wl}_fort.12").write_text(deck.write_deck(d, scoring=True, dt_bout_ns=0.05))
    out = dict(wavelength_nm=a.wl, rhoR_gcm2=r["rhoR_gcm2"], t_peak_ns=r.get("t_peak_ns"), R_peak_um=r.get("R_peak_um"),
               laser_MJ_reported=r["laser_MJ_reported"], absorbed_frac=r.get("absorbed_frac"), t_last_ns=r.get("t_last_ns"),
               checks=checks, design=d)
    (SUB / f"{a.wl}.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: v for k, v in out.items() if k != "design"}), flush=True)
