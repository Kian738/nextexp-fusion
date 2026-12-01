"""Free-form pulse CMA (12 power knots + t_end, pauses allowed), warm-started from the best logged design.
python scripts/free.py --wl 351 [--recipe Al+C] [--evals 600] [--sigma 0.15] [--n-jobs 2]
"""
import argparse, glob, json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nextexp.fusion import campaign as C, param  # noqa: E402


def best_design(wl, recipe):
    best = (0, None)
    for f in glob.glob(str(C.OUT / "*.jsonl")):
        for line in open(f):
            r = json.loads(line)
            if r.get("wl") == wl and r.get("recipe") in (recipe, "f" + recipe) and r.get("design") and (r.get("rhoR") or 0) > best[0]:
                best = (r["rhoR"], r["design"])
    return best


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--wl", type=int, required=True)
    ap.add_argument("--recipe", default="Al+C")
    ap.add_argument("--evals", type=int, default=600)
    ap.add_argument("--sigma", type=float, default=0.05)
    ap.add_argument("--popsize", type=int, default=10)
    ap.add_argument("--seed", type=int, default=5)
    ap.add_argument("--n-jobs", type=int, default=2)
    a = ap.parse_args()
    fr = "f" + a.recipe
    r0, d0 = best_design(a.wl, a.recipe)
    x0 = param.free_x_from(d0, fr)
    r_x0 = C.evaluate([x0], a.wl, fr, 1)
    print("warm start", r0, "free-form refit", r_x0[0][0], flush=True)
    log = C.Log(C.OUT / f"free_{a.wl}_{a.recipe.replace('+', '')}_{time.strftime('%m%d_%H%M%S')}.jsonl")
    camp = C.Campaign(a.wl, fr, a.popsize, a.seed, a.n_jobs, x0, log)
    log.write(a.wl, fr, [x0], r_x0, 0, "free0")
    camp.cma.sigma = a.sigma
    camp.best, camp.best_x = r_x0[0][0], x0
    while camp.n < a.evals:
        camp.run(a.popsize)
        print(f"[{a.wl}] n={camp.n} best={camp.best:.4f} sigma={camp.cma.sigma:.3f}", flush=True)
