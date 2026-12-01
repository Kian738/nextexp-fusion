"""Local CMA in the standard pulse family, warm-started from a given x (e.g. the efficiency-study best).
python scripts/refine.py --wl 351 --from-efficiency [--sigma 0.04] [--n-jobs 2]
"""
import argparse, json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nextexp.fusion import campaign as C, param  # noqa: E402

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
    cand = [(r["best"], r["x"]) for r in rows if r["wl"] == a.wl and r.get("official")]
    for f in C.OUT.glob("*.jsonl"):  # also any logged run of this recipe in the standard family
        for l in open(f):
            r = json.loads(l)
            if r.get("wl") == a.wl and r.get("recipe") == a.recipe and r.get("rhoR"):
                cand.append((r["rhoR"], r["x"]))
    if a.recipe.startswith("p"):  # warm-start the picket family from the best plain design + a weak picket
        base = a.recipe[1:]
        for f in C.OUT.glob("*.jsonl"):
            for l in open(f):
                r = json.loads(l)
                if r.get("wl") == a.wl and r.get("recipe") == base and r.get("rhoR"):
                    cand.append((r["rhoR"], r["x"]))
        cand = [(v, list(x) + [0.15, 0.2, 0.3]) for v, x in cand if len(x) == param.dim(base)] +                [(v, x) for v, x in cand if len(x) == param.dim(a.recipe)]
    r0, x0 = max(cand, key=lambda c: c[0])
    print("warm start", r0, flush=True)
    log = C.Log(C.OUT / f"refine_{a.wl}_{time.strftime('%m%d_%H%M%S')}.jsonl")
    camp = C.Campaign(a.wl, a.recipe, a.popsize, 11, a.n_jobs, x0, log)
    camp.cma.sigma = a.sigma
    while camp.n < a.evals:
        camp.run(a.popsize)
        print(f"[{a.wl}] n={camp.n} best={camp.best:.4f} sigma={camp.cma.sigma:.3f}", flush=True)
