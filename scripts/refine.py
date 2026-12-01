"""Local CMA in the standard pulse family, warm-started from a given x (e.g. the efficiency-study best).
python scripts/refine.py --wl 351 --from-efficiency [--sigma 0.04] [--n-jobs 2]
"""
import argparse, json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nextexp.fusion import campaign as C  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--wl", type=int, required=True)
    ap.add_argument("--recipe", default="Al+C")
    ap.add_argument("--evals", type=int, default=400)
    ap.add_argument("--sigma", type=float, default=0.04)
    ap.add_argument("--popsize", type=int, default=8)
    ap.add_argument("--n-jobs", type=int, default=2)
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(ROOT / "runs" / "efficiency.jsonl")]
    x0 = max((r for r in rows if r["wl"] == a.wl and r.get("official")), key=lambda r: r["best"])["x"]
    log = C.Log(C.OUT / f"refine_{a.wl}_{time.strftime('%m%d_%H%M%S')}.jsonl")
    camp = C.Campaign(a.wl, a.recipe, a.popsize, 11, a.n_jobs, x0, log)
    camp.cma.sigma = a.sigma
    while camp.n < a.evals:
        camp.run(a.popsize)
        print(f"[{a.wl}] n={camp.n} best={camp.best:.4f} sigma={camp.cma.sigma:.3f}", flush=True)
