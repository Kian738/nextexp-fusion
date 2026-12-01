"""Scoring-fidelity CMA polish: warm-start from the best logged x for (wl, recipe), small sigma.
python scripts/polish.py --wl 351 [--recipe Al+C] [--evals 120] [--sigma 0.08] [--n-jobs 2]
"""
import argparse, glob, json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nextexp.fusion import campaign as C  # noqa: E402


def best_x(wl, recipe, pattern="*.jsonl"):
    best = (0, None)
    for f in glob.glob(str(C.OUT / pattern)):
        for line in open(f):
            r = json.loads(line)
            if r.get("wl") == wl and r.get("recipe") == recipe and (r.get("rhoR") or 0) > best[0]:
                best = (r["rhoR"], r["x"])
    return best


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--wl", type=int, required=True)
    ap.add_argument("--recipe", default="Al+C")
    ap.add_argument("--evals", type=int, default=120)
    ap.add_argument("--sigma", type=float, default=0.08)
    ap.add_argument("--popsize", type=int, default=6)
    ap.add_argument("--n-jobs", type=int, default=2)
    ap.add_argument("--src", default="*.jsonl", help="glob of logs to warm-start from, e.g. 'polish_351_*' (scoring-fidelity only)")
    a = ap.parse_args()
    C.RUN_KW = dict(scoring=True)  # 400 DT cells, ablator <=0.15 um, dt_bout 0.05 ns
    r0, x0 = best_x(a.wl, a.recipe, a.src)
    print("warm start", r0, x0, flush=True)
    log = C.Log(C.OUT / f"polish_{a.wl}_{a.recipe.replace('+', '')}_{time.strftime('%m%d_%H%M%S')}.jsonl")
    log.write(a.wl, a.recipe, [x0], C.evaluate([x0], a.wl, a.recipe, 1), 0, "polish0")
    camp = C.Campaign(a.wl, a.recipe, a.popsize, 11, a.n_jobs, x0, log)
    camp.cma.sigma = a.sigma
    while camp.n < a.evals:
        camp.run(a.popsize)
        print(f"[{a.wl}] n={camp.n} best={camp.best:.4f} sigma={camp.cma.sigma:.3f}", flush=True)
