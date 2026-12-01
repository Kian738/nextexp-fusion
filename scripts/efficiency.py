"""Efficiency study: which wavelength is most efficient, and does more energy pay off?
For every (wavelength, energy) cell on {351,527,1053} x {1.0,1.5,2.0} MJ: evaluate the three per-wavelength winners
(transfer), then a short warm-started CMA (coarse zoning) from the best transfer. Energy budgets are overridden in-process
only (what-if study; submissions keep the official budgets). Output: runs/efficiency.jsonl
python scripts/efficiency.py [--evals 36] [--n-jobs 2]
"""
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nextexp.fusion import campaign as C, rules  # noqa: E402
sys.path.insert(0, str(ROOT / "scripts"))
from polish import best_x  # noqa: E402

OFFICIAL = dict(rules.WAVELENGTHS)
OUT = ROOT / "runs" / "efficiency.jsonl"

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--evals", type=int, default=36)
    ap.add_argument("--n-jobs", type=int, default=2)
    a = ap.parse_args()
    seeds = {wl: best_x(wl, "Al+C")[1] for wl in OFFICIAL}
    for E in (1.0, 1.5, 2.0):
        for wl in OFFICIAL:
            rules.WAVELENGTHS[wl] = E  # what-if budget (in-process only)
            res = C.evaluate(list(seeds.values()), wl, "Al+C", a.n_jobs)
            k = max(range(3), key=lambda i: res[i][0])
            camp = C.Campaign(wl, "Al+C", 6, 3, a.n_jobs, seeds[list(seeds)[k]])
            camp.cma.sigma = 0.1
            camp.best = res[k][0]
            camp.run(a.evals)
            row = dict(wl=wl, E_MJ=E, transfer={str(s): r[0] for s, r in zip(seeds, res)}, best=camp.best,
                       official=(OFFICIAL[wl] == E), x=[float(v) for v in camp.best_x])
            print(json.dumps(row), flush=True)
            with open(OUT, "a") as f:
                f.write(json.dumps(row) + "\n")
            rules.WAVELENGTHS[wl] = OFFICIAL[wl]
